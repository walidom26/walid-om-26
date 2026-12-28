import os,tempfile
fd,path=tempfile.mkstemp(suffix='.db'); os.close(fd)
os.environ['DATABASE_URL']='sqlite:///'+path; os.environ['JWT_SECRET']='v24-test-secret'
from fastapi.testclient import TestClient
from app.main import app,SessionLocal,Account,Profile,_v68_armory
from sqlalchemy import text
c=TestClient(app)
def reg(email,name):
 r=c.post('/auth/register',json={'email':email,'password':'StrongPass123!','display_name':name}); assert r.status_code==200,r.text; return r.json()
def h(t): return {'Authorization':'Bearer '+t}
a=reg('gang-v24@example.com','GangLeader'); b=reg('gang-member-v24@example.com','GangMember'); target=reg('target-v24@example.com','Target'); judge=reg('judge-v24@example.com','Judge'); admin=reg('admin-v24@example.com','Admin')
with SessionLocal() as db: db.get(Account,admin['account_id']).role='owner'; db.commit()
leader=h(a['access_token']); member=h(b['access_token']); target_headers=h(target['access_token']); jh=h(judge['access_token']); ah=h(admin['access_token'])
with SessionLocal() as db:
    for account_id, px in ((b['account_id'], 0.0), (target['account_id'], 5.0)):
        db.execute(text("""INSERT INTO player_states(account_id,x,y,z,heading,updated_at)
            VALUES(:a,:x,0.0,0.0,0.0,CURRENT_TIMESTAMP)
            ON CONFLICT(account_id) DO UPDATE SET x=:x,y=0.0,z=0.0,updated_at=CURRENT_TIMESTAMP"""), {"a":account_id,"x":px})
    db.commit()
assert c.get('/v24/catalog').status_code==200
r=c.post('/v24/gangs',headers=leader,json={'name':'Night Watch','tag':'NW','headquarters_key':'safehouse_1'}); assert r.status_code==200,r.text
inv=c.post('/v80/gangs/invites',headers=leader,json={'account_id':b['account_id']}); assert inv.status_code==200,inv.text
invite=c.get('/v80/gangs/invites',headers=member).json()['invites'][0]; assert c.post('/v80/gangs/invites/accept',headers=member,json={'invite_id':invite['id']}).status_code==200
# Legacy V24 instant-reward and direct-treasury mutations must fail closed,
# and a 410 response must not hide any partial wallet, ledger, mission or war write.
def legacy_gang_snapshot():
    with SessionLocal() as db:
        cash={aid:db.get(Profile,aid).cash for aid in (a['account_id'],b['account_id'])}
        counts={table:db.execute(text(f'SELECT COUNT(*) FROM {table}')).scalar_one()
                for table in ('v24_gang_missions','v24_gang_wars','v24_gang_ledger','v24_audit')}
        return cash,counts
legacy_before=legacy_gang_snapshot()
assert c.post('/v24/gangs/missions',headers=member,json={'mission_key':'controlled_delivery','risk':2}).status_code==410
assert c.post('/v24/gangs/territory',headers=leader,json={'territory_key':'market_district','action':'attack'}).status_code==410
assert c.post('/v24/gangs/treasury/deposit',headers=member,json={'amount':100,'reference':'legacy-deposit-test-001'}).status_code==410
assert legacy_gang_snapshot()==legacy_before, 'Retired V24 routes changed wallet or legacy gang accounting'
crime=c.post('/v24/crime/activities',headers=member,json={'activity_key':'vehicle_heist_rp','risk':2}); assert crime.status_code==200 and crime.json()['reward']>0
assert c.get('/v24/crime/wanted',headers=member).json()['wanted']>0
assert c.post('/v24/crime/evidence',headers=member,json={'evidence_type':'report','description':'دليل RP مختوم'}).status_code==200
assert c.post('/v24/crime/reports',headers=member,json={'target_id':target['account_id'],'description':'بلاغ RP متوازن'}).status_code==200
starter_loadout=c.put('/v24/combat/loadout',headers=member,json={'weapon_id':'sidearm','ammo':200,'reserve_ammo':1000}); assert starter_loadout.status_code==200 and starter_loadout.json()['ammo']==12 and starter_loadout.json()['reserve_ammo']==48,starter_loadout.text
refill_attempt=c.put('/v24/combat/loadout',headers=member,json={'weapon_id':'sidearm','ammo':200,'reserve_ammo':1000}); assert refill_attempt.status_code==200 and refill_attempt.json()['ammo']==12 and refill_attempt.json()['reserve_ammo']==48,refill_attempt.text
assert c.post('/v24/combat/fire',headers=member,json={'target_id':target['account_id'],'weapon_id':'sidearm','amount':100}).status_code==409
with SessionLocal() as db:
    db.execute(text("UPDATE player_states SET x=100.0,updated_at=CURRENT_TIMESTAMP WHERE account_id=:a"), {"a":target['account_id']})
    db.commit()
assert c.post('/v24/combat/aim',headers=member,json={'target_id':target['account_id'],'action':'aim','weapon_id':'sidearm'}).status_code==403
with SessionLocal() as db:
    db.execute(text("UPDATE player_states SET x=5.0,updated_at=CURRENT_TIMESTAMP WHERE account_id=:a"), {"a":target['account_id']})
    db.commit()
assert c.post('/v24/combat/aim',headers=member,json={'target_id':target['account_id'],'action':'aim','weapon_id':'sidearm'}).status_code==200
fire=c.post('/v24/combat/fire',headers=member,json={'target_id':target['account_id'],'weapon_id':'sidearm','amount':100}); assert fire.status_code==200 and fire.json()['damage']==20 and fire.json()['clamped'] is True
assert fire.json()['target_health']==80 and fire.json()['target_is_down'] is False,fire.json()
assert c.post('/v24/combat/reload',headers=member).status_code==200
with SessionLocal() as db:
    db.execute(text("INSERT INTO player_inventory(account_id,item_id,quantity) VALUES(:a,'armor_light',1)"), {"a":target['account_id']})
    db.commit()
personal_armor=c.post('/v24/combat/armor/equip',headers=target_headers,json={'item_id':'armor_light'})
assert personal_armor.status_code==200 and personal_armor.json()['protection_percent']==50,personal_armor.text
unequip=c.delete('/v24/combat/armor',headers=target_headers)
assert unequip.status_code==200 and unequip.json()['returned_to_inventory'] is True,unequip.text
with SessionLocal() as db:
    restored=db.execute(text("SELECT quantity FROM player_inventory WHERE account_id=:a AND item_id='armor_light'"), {"a":target['account_id']}).scalar_one()
    assert restored==1
personal_armor=c.post('/v24/combat/armor/equip',headers=target_headers,json={'item_id':'armor_light'})
assert personal_armor.status_code==200

# Faction combat uses only issued weapon ownership and server-held faction ammunition.
with SessionLocal() as db:
    db.execute(text("""INSERT INTO faction_memberships(account_id,faction_id,rank,on_duty,last_salary)
        VALUES(:a,'police',5,1,0)
        ON CONFLICT(account_id) DO UPDATE SET faction_id='police',rank=5,on_duty=1"""), {"a":b['account_id']})
    db.execute(text("""INSERT INTO faction_armory_assets
        (account_id,faction_id,item_id,asset_kind,quantity,armor_percent,issued_at)
        VALUES(:a,'police','m4','weapon',1,0,1)"""), {"a":b['account_id']})
    db.execute(text("""INSERT INTO faction_armory_assets
        (account_id,faction_id,item_id,asset_kind,quantity,armor_percent,issued_at)
        VALUES(:a,'police','m4_ammo','ammunition',75,0,1)"""), {"a":b['account_id']})
    db.execute(text("""INSERT INTO faction_armory_assets
        (account_id,faction_id,item_id,asset_kind,quantity,armor_percent,issued_at)
        VALUES(:a,'police','armor_light_20','armor',1,20,1)"""), {"a":b['account_id']})
    db.commit()
faction_loadout=c.put('/v24/combat/loadout',headers=member,json={'weapon_id':'m4','ammo':200,'reserve_ammo':1000})
assert faction_loadout.status_code==200,faction_loadout.text
assert faction_loadout.json()['ammo']==30 and faction_loadout.json()['reserve_ammo']==45
with SessionLocal() as db:
    pool=db.execute(text("SELECT quantity FROM faction_armory_assets WHERE account_id=:a AND faction_id='police' AND item_id='m4_ammo'"), {"a":b['account_id']}).scalar_one()
    assert pool==45, pool
    personal=db.execute(text("SELECT weapon_id,ammo,reserve_ammo FROM v24_loadouts WHERE account_id=:a"), {"a":b['account_id']}).mappings().one()
    assert personal["weapon_id"]=="sidearm" and personal["ammo"]==11 and personal["reserve_ammo"]==0
assert c.post('/v24/combat/armor/equip',headers=member,json={'item_id':'armor_light_20'}).status_code==200
assert c.post('/v24/combat/aim',headers=member,json={'target_id':target['account_id'],'action':'aim','weapon_id':'m4'}).status_code==200
faction_fire=c.post('/v24/combat/fire',headers=member,json={'target_id':target['account_id'],'weapon_id':'m4','amount':200})
assert faction_fire.status_code==200 and faction_fire.json()['damage']==18 and faction_fire.json()['ammo']==29,faction_fire.text
assert faction_fire.json()['target_health']==71 and faction_fire.json()['target_is_down'] is False,faction_fire.json()
assert faction_fire.json()['armor_absorbed']==9 and faction_fire.json()['health_damage']==9,faction_fire.json()
with SessionLocal() as db:
    target_armor=db.execute(text("SELECT durability FROM v24_armor_state WHERE account_id=:a"), {"a":target['account_id']}).scalar_one()
    assert target_armor==91
faction_reload=c.post('/v24/combat/reload',headers=member)
assert faction_reload.status_code==200 and faction_reload.json()['ammo']==30 and faction_reload.json()['reserve_ammo']==44,faction_reload.text
with SessionLocal() as db:
    db.execute(text("UPDATE faction_memberships SET on_duty=0 WHERE account_id=:a"), {"a":b['account_id']})
    db.commit()
assert c.post('/v24/combat/aim',headers=member,json={'target_id':target['account_id'],'action':'aim','weapon_id':'m4'}).status_code==200
assert c.post('/v24/combat/fire',headers=member,json={'target_id':target['account_id'],'weapon_id':'m4','amount':1}).status_code==403
with SessionLocal() as db:
    db.execute(text("UPDATE faction_memberships SET on_duty=1 WHERE account_id=:a"), {"a":b['account_id']})
    _v68_armory["revoke_faction_assets"](db,b['account_id'],"police")
    db.commit()
    faction_armor_count=db.execute(text("SELECT COUNT(*) FROM v24_armor_state WHERE account_id=:a AND source_kind='faction'"), {"a":b['account_id']}).scalar_one()
    assert faction_armor_count==0
    faction_loadout_count=db.execute(text("SELECT COUNT(*) FROM v24_faction_loadouts WHERE account_id=:a AND faction_id='police'"), {"a":b['account_id']}).scalar_one()
    assert faction_loadout_count==0
    personal=db.execute(text("SELECT weapon_id,ammo,reserve_ammo FROM v24_loadouts WHERE account_id=:a"), {"a":b['account_id']}).mappings().one()
    assert personal["weapon_id"]=="sidearm" and personal["ammo"]==11 and personal["reserve_ammo"]==0
    remaining=db.execute(text("SELECT COUNT(*) FROM faction_armory_assets WHERE account_id=:a AND faction_id='police'"), {"a":b['account_id']}).scalar_one()
    assert remaining==0
assert c.post('/v24/court/roles',headers=ah,json={'account_id':judge['account_id'],'role':'judge','license_no':'J-V24-1'}).status_code==200
case=c.post('/v24/court/cases',headers=leader,json={'defendant_id':target['account_id'],'charge':'V24 RP charge','details':'قضية اختبار'}); assert case.status_code==200,case.text
cid=case.json()['case_id']
assert c.post(f'/v24/court/cases/{cid}/hearing',headers=jh,json={'judge_id':judge['account_id'],'scheduled_at':2000000000,'notes':'جلسة'}).status_code==200
sent=c.post(f'/v24/court/cases/{cid}/sentence',headers=jh,json={'verdict':'guilty','fine':100,'jail_seconds':60}); assert sent.status_code==200,sent.text
assert c.get('/v24/audit',headers=member).status_code==200
assert c.get('/v24/court/records',headers=jh).status_code==200
print('PASS V24: gang lifecycle, ranks/invites/treasury/missions/territory, balanced crime/wanted/evidence/reports, server-clamped combat/loadout/reload, court roles/hearing/sentence/records and account-scoped audit')
os.unlink(path)
