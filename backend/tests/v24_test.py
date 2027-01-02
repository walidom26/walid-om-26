import os,tempfile
fd,path=tempfile.mkstemp(suffix='.db'); os.close(fd)
os.environ['DATABASE_URL']='sqlite:///'+path; os.environ['JWT_SECRET']='v24-test-secret'
from fastapi.testclient import TestClient
from app.main import app,SessionLocal,Account,Profile
import app.main as main_module
from sqlalchemy import text

def _qualify_gang_user(account_id, name):
 with SessionLocal() as db:
  profile=db.get(Profile,int(account_id)); profile.level=max(8,int(profile.level or 1))
  civic=main_module._v100_civic
  card=civic["CivicIdentityCard"]; lic=civic["CivicLicense"]
  if db.get(card,int(account_id)) is None:
   db.add(card(account_id=int(account_id),card_number=f"WC-TEST-{int(account_id):08d}",
     display_name=name[:48],signature=name[:48],issued_at=1800000000))
  for kind in ("driving","weapon"):
   if db.query(lic).filter_by(account_id=int(account_id),license_type=kind).first() is None:
    db.add(lic(account_id=int(account_id),license_type=kind,issued_at=1800000000,training_session_id=0))
  db.commit()
c=TestClient(app)
def reg(email,name):
 r=c.post('/auth/register',json={'email':email,'password':'StrongPass123!','display_name':name}); assert r.status_code==200,r.text
 _qualify_gang_user(r.json()['account_id'],name)
 return r.json()
def h(t): return {'Authorization':'Bearer '+t}
a=reg('gang-v24@example.com','GangLeader'); b=reg('gang-member-v24@example.com','GangMember'); target=reg('target-v24@example.com','Target'); judge=reg('judge-v24@example.com','Judge'); admin=reg('admin-v24@example.com','Admin')
with SessionLocal() as db: db.get(Account,admin['account_id']).role='owner'; db.commit()
leader=h(a['access_token']); member=h(b['access_token']); jh=h(judge['access_token']); ah=h(admin['access_token'])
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
assert c.put('/v24/combat/loadout',headers=member,json={'weapon_id':'sidearm','ammo':2,'reserve_ammo':10}).status_code==200
fire=c.post('/v24/combat/fire',headers=member,json={'target_id':target['account_id'],'weapon_id':'sidearm','amount':100}); assert fire.status_code==200 and fire.json()['damage']==50 and fire.json()['clamped'] is True
assert c.post('/v24/combat/reload',headers=member).status_code==200
assert c.post('/v24/court/roles',headers=ah,json={'account_id':judge['account_id'],'role':'judge','license_no':'J-V24-1'}).status_code==200
case=c.post('/v24/court/cases',headers=leader,json={'defendant_id':target['account_id'],'charge':'V24 RP charge','details':'قضية اختبار'}); assert case.status_code==200,case.text
cid=case.json()['case_id']
assert c.post(f'/v24/court/cases/{cid}/hearing',headers=jh,json={'judge_id':judge['account_id'],'scheduled_at':2000000000,'notes':'جلسة'}).status_code==200
sent=c.post(f'/v24/court/cases/{cid}/sentence',headers=jh,json={'verdict':'guilty','fine':100,'jail_seconds':60}); assert sent.status_code==200,sent.text
assert c.get('/v24/audit',headers=member).status_code==200
assert c.get('/v24/court/records',headers=jh).status_code==200
print('PASS V24: gang lifecycle, ranks/invites/treasury/missions/territory, balanced crime/wanted/evidence/reports, server-clamped combat/loadout/reload, court roles/hearing/sentence/records and account-scoped audit')
os.unlink(path)
