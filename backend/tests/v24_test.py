import os,tempfile,time
fd,path=tempfile.mkstemp(suffix='.db'); os.close(fd)
os.environ['DATABASE_URL']='sqlite:///'+path; os.environ['JWT_SECRET']='v24-test-secret'
from fastapi.testclient import TestClient
from app.main import app,SessionLocal,Account,Profile,FactionMembership,live_world
from sqlalchemy import text
c=TestClient(app)
def reg(email,name):
 r=c.post('/auth/register',json={'email':email,'password':'StrongPass123!','display_name':name}); assert r.status_code==200,r.text; return r.json()
def h(t): return {'Authorization':'Bearer '+t}
a=reg('gang-v24@example.com','GangLeader'); b=reg('gang-member-v24@example.com','GangMember'); target=reg('target-v24@example.com','Target'); judge=reg('judge-v24@example.com','Judge'); admin=reg('admin-v24@example.com','Admin')
with SessionLocal() as db: db.get(Account,admin['account_id']).role='owner'; db.commit()
leader=h(a['access_token']); member=h(b['access_token']); jh=h(judge['access_token']); ah=h(admin['access_token'])
# Combat authority comes from the live world gateway, never from caller-supplied coordinates.
combat_room = 'main:combat-test'
for account_id, x in ((b['account_id'], 0.0), (target['account_id'], 10.0)):
    ws = object()
    live_world.by_account[account_id] = (combat_room, ws)
    live_world.rooms.setdefault(combat_room, {})[account_id] = {
        'ws': ws, 'state': {'x': x, 'y': 0.15, 'z': 0.0}
    }
    live_world.last_pose[account_id] = (x, 0.15, 0.0, time.monotonic(), 1)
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
# A civilian must complete the V104 range before equipping a lethal weapon.
denied=c.put('/v24/combat/loadout',headers=h(target['access_token']),json={'weapon_id':'sidearm','ammo':2,'reserve_ammo':10})
assert denied.status_code==403,denied.text
assert c.put('/v24/combat/loadout',headers=member,json={'weapon_id':'rocket_launcher','ammo':2,'reserve_ammo':10}).status_code==422
# Simulate a genuinely completed V104 course and its server-issued, unexpired permit.
with SessionLocal() as db:
    now=int(time.time())
    server_id=db.execute(text('SELECT server_id FROM accounts WHERE id=:a'),{'a':b['account_id']}).scalar_one()
    session_id=db.execute(text("""INSERT INTO v104_weapon_range_sessions
        (account_id,server_id,session_token,target_order,stage,score,hits,misses,status,
         started_at,last_shot_at,expires_at,completed_at)
        VALUES(:a,:s,:token,'[1,2,3,1,2,3,1,2]',8,40,8,0,'passed',
               :started,:last_shot,:expires,:now) RETURNING id"""),
        {'a':b['account_id'],'s':server_id,'token':'v104-v24-completed-session-token-000000000000',
         'started':now-60,'last_shot':now-30,'expires':now+900,'now':now}).scalar_one()
    db.execute(text("""INSERT INTO v104_weapon_permits
        (account_id,server_id,session_id,status,issued_at,expires_at)
        VALUES(:a,:s,:session,'active',:now,:expires)"""),
        {'a':b['account_id'],'s':server_id,'session':session_id,'now':now,'expires':now+365*86400})
    db.commit()
# A valid permit must exist before this test reaches the magazine-capacity validation.
oversized_loadout = c.put('/v24/combat/loadout',headers=member,json={'weapon_id':'sidearm','ammo':13,'reserve_ammo':10})
assert oversized_loadout.status_code == 422, oversized_loadout.text
with SessionLocal() as db:
    assert db.execute(text('SELECT COUNT(*) FROM v24_loadouts WHERE account_id=:a'), {'a':b['account_id']}).scalar_one() == 0
wallet=c.get('/v29/documents/me',headers=member)
assert wallet.status_code==200 and wallet.json()['documents']['weapon_permit']['active'] is True,wallet.text
present=c.post('/v29/documents/present',headers=member,json={'document_type':'weapon_permit'})
assert present.status_code==200 and present.json()['document']['weapon_permit']['active'] is True,present.text
loadout_response = c.put('/v24/combat/loadout',headers=member,json={'weapon_id':'sidearm','ammo':2,'reserve_ammo':10})
assert loadout_response.status_code==200 and loadout_response.json()['ammo']==12 and loadout_response.json()['reserve_ammo']==48,loadout_response.text
# Aim and firing both require an actual authorized loadout and fresh same-room positions.
assert c.post('/v24/combat/aim',headers=h(target['access_token']),
    json={'target_id':b['account_id'],'action':'fire'}).status_code==409
target_state = live_world.rooms[combat_room][target['account_id']]['state']
target_state['x'] = 100.0
live_world.last_pose[target['account_id']] = (100.0,0.15,0.0,time.monotonic(),2)
too_far = c.post('/v24/combat/fire',headers=member,json={'target_id':target['account_id'],'weapon_id':'sidearm','amount':100})
assert too_far.status_code==409,too_far.text
target_state['x'] = 10.0
live_world.last_pose[target['account_id']] = (10.0,0.15,0.0,time.monotonic(),3)
fire=c.post('/v24/combat/fire',headers=member,json={'target_id':target['account_id'],'weapon_id':'sidearm','amount':100})
assert fire.status_code==200 and fire.json()['damage']==20 and fire.json()['ammo']==11 and fire.json()['target_health']==80 and fire.json()['target_is_down'] is False and fire.json()['clamped'] is True,fire.text
medical_status = c.get('/medical/status',headers=h(target['access_token'])).json()
assert medical_status['health'] == 80 and medical_status['is_down'] is False, medical_status
# A repeated loadout request cannot overwrite the server-owned remaining ammunition.
refill_attempt = c.put('/v24/combat/loadout',headers=member,json={'weapon_id':'sidearm','ammo':12,'reserve_ammo':48})
assert refill_attempt.status_code==200 and refill_attempt.json()['ammo']==11 and refill_attempt.json()['reserve_ammo']==48
assert c.post('/v24/combat/reload',headers=member).status_code==200
# The server stops reloads after the permit expires; non-lethal tools remain available.
with SessionLocal() as db:
    db.execute(text('UPDATE v104_weapon_permits SET expires_at=:expired WHERE account_id=:a'),
        {'expired':int(time.time())-1,'a':b['account_id']})
    db.commit()
assert c.post('/v24/combat/reload',headers=member).status_code==403
expired_wallet=c.get('/v29/documents/me',headers=member)
assert expired_wallet.status_code==200 and expired_wallet.json()['documents']['weapon_permit']['active'] is False
assert expired_wallet.json()['documents']['weapon_permit']['status']=='expired'
assert c.put('/v24/combat/loadout',headers=h(target['access_token']),json={'weapon_id':'nonlethal','ammo':6,'reserve_ammo':24}).status_code==200
# V68 faction armory, not membership alone, is the authority for armed service loadouts.
faction_officer = reg('v24-armory-officer@example.com','ArmoryOfficer')
faction_junior = reg('v24-armory-junior@example.com','ArmoryJunior')
with SessionLocal() as db:
    db.add(FactionMembership(account_id=faction_officer['account_id'],faction_id='police',rank=5,on_duty=True))
    db.add(FactionMembership(account_id=faction_junior['account_id'],faction_id='police',rank=1,on_duty=True))
    db.commit()
assert c.put('/v24/combat/loadout',headers=h(faction_junior['access_token']),
    json={'weapon_id':'sidearm'}).status_code==403
junior_armory=c.post('/factions/armory/collect-all',headers=h(faction_junior['access_token']))
assert junior_armory.status_code==200,junior_armory.text
junior_taser=c.put('/v24/combat/loadout',headers=h(faction_junior['access_token']),json={'weapon_id':'nonlethal'})
assert junior_taser.status_code==200 and junior_taser.json()['ammo']==6 and junior_taser.json()['reserve_ammo']==0,junior_taser.text
junior_pistol=c.put('/v24/combat/loadout',headers=h(faction_junior['access_token']),json={'weapon_id':'sidearm'})
assert junior_pistol.status_code==403,junior_pistol.text
officer_armory=c.post('/factions/armory/collect-all',headers=h(faction_officer['access_token']))
assert officer_armory.status_code==200,officer_armory.text
officer_m4=c.put('/v24/combat/loadout',headers=h(faction_officer['access_token']),json={'weapon_id':'m4'})
assert officer_m4.status_code==200 and officer_m4.json()['ammo']==30 and officer_m4.json()['reserve_ammo']==60 and officer_m4.json()['ammunition_source']=='faction_armory',officer_m4.text
after_issue=c.get('/factions/armory',headers=h(faction_officer['access_token']))
m4_stock=next(item for item in after_issue.json()['assets'] if item['item_id']=='m4_ammo')
assert m4_stock['quantity']==0
repeat_m4=c.put('/v24/combat/loadout',headers=h(faction_officer['access_token']),json={'weapon_id':'m4','ammo':30,'reserve_ammo':120})
assert repeat_m4.status_code==200 and repeat_m4.json()['ammo']==30 and repeat_m4.json()['reserve_ammo']==60
assert c.put('/v24/combat/loadout',headers=h(faction_officer['access_token']),json={'weapon_id':'akm'}).status_code==403
with SessionLocal() as db:
    db.get(FactionMembership,faction_officer['account_id']).on_duty=False
    db.commit()
assert c.post('/v24/combat/reload',headers=h(faction_officer['access_token'])).status_code==403
nonlethal=c.post('/v24/combat/fire',headers=h(target['access_token']),json={'target_id':b['account_id'],'weapon_id':'nonlethal','amount':100})
assert nonlethal.status_code==200 and nonlethal.json()['damage']==5 and nonlethal.json()['target_health']==95 and nonlethal.json()['clamped'] is True,nonlethal.text
# A non-lethal weapon still uses the same medical state, but a downed actor
# cannot continue fighting and a downed target cannot be damaged again.
with SessionLocal() as db:
    db.execute(text('UPDATE v104_weapon_permits SET expires_at=:future WHERE account_id=:a'),
        {'future':int(time.time())+365*86400,'a':b['account_id']})
    db.commit()
downing_results=[]
for index in range(4):
    hit=c.post('/v24/combat/fire',headers=member,json={'target_id':target['account_id'],'weapon_id':'sidearm','amount':100})
    assert hit.status_code==200,hit.text
    downing_results.append(hit.json())
assert downing_results[-1]['target_health']==0 and downing_results[-1]['target_is_down'] is True
downed_status = c.get('/medical/status',headers=h(target['access_token'])).json()
assert downed_status['health'] == 0 and downed_status['is_down'] is True and downed_status['is_dead'] is False, downed_status
assert c.post('/v24/combat/aim',headers=h(target['access_token']),
    json={'target_id':b['account_id'],'action':'aim'}).status_code==409
downed_target_fire=c.post('/v24/combat/fire',headers=h(target['access_token']),
    json={'target_id':b['account_id'],'weapon_id':'nonlethal','amount':5})
assert downed_target_fire.status_code==409,downed_target_fire.text
assert c.post('/v24/court/roles',headers=ah,json={'account_id':judge['account_id'],'role':'judge','license_no':'J-V24-1'}).status_code==200
case=c.post('/v24/court/cases',headers=leader,json={'defendant_id':target['account_id'],'charge':'V24 RP charge','details':'قضية اختبار'}); assert case.status_code==200,case.text
cid=case.json()['case_id']
assert c.post(f'/v24/court/cases/{cid}/hearing',headers=jh,json={'judge_id':judge['account_id'],'scheduled_at':2000000000,'notes':'جلسة'}).status_code==200
sent=c.post(f'/v24/court/cases/{cid}/sentence',headers=jh,json={'verdict':'guilty','fine':100,'jail_seconds':60}); assert sent.status_code==200,sent.text
assert c.get('/v24/audit',headers=member).status_code==200
assert c.get('/v24/court/records',headers=jh).status_code==200
print('PASS V24: gang lifecycle, ranks/invites/treasury/missions/territory, balanced crime/wanted/evidence/reports, server-clamped combat/loadout/reload, court roles/hearing/sentence/records and account-scoped audit')
os.unlink(path)
