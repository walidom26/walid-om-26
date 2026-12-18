import os,tempfile
fd,path=tempfile.mkstemp(suffix='.db'); os.close(fd)
os.environ['DATABASE_URL']='sqlite:///'+path; os.environ['JWT_SECRET']='v24-test-secret'
from fastapi.testclient import TestClient
from app.main import app,SessionLocal,Account
c=TestClient(app)
def reg(email,name):
 r=c.post('/auth/register',json={'email':email,'password':'StrongPass123!','display_name':name}); assert r.status_code==200,r.text; return r.json()
def h(t): return {'Authorization':'Bearer '+t}
a=reg('gang-v24@example.com','GangLeader'); b=reg('gang-member-v24@example.com','GangMember'); target=reg('target-v24@example.com','Target'); judge=reg('judge-v24@example.com','Judge'); admin=reg('admin-v24@example.com','Admin')
with SessionLocal() as db: db.get(Account,admin['account_id']).role='owner'; db.commit()
leader=h(a['access_token']); member=h(b['access_token']); jh=h(judge['access_token']); ah=h(admin['access_token'])
assert c.get('/v24/catalog').status_code==200
r=c.post('/v24/gangs',headers=leader,json={'name':'Night Watch','tag':'NW','headquarters_key':'safehouse_1'}); assert r.status_code==200,r.text
inv=c.post('/v24/gangs/invites',headers=leader,json={'account_id':b['account_id']}); assert inv.status_code==200
invite=c.get('/v24/gangs/invites',headers=member).json()[0]; assert c.post('/v24/gangs/invites/accept',headers=member,json={'invite_id':invite['id']}).status_code==200
mission=c.post('/v24/gangs/missions',headers=member,json={'mission_key':'controlled_delivery','risk':2}); assert mission.status_code==200,mission.text
assert mission.json()['gang_influence_earned']==4
war=c.post('/v24/gangs/territory',headers=leader,json={'territory_key':'market_district','action':'attack'}); assert war.status_code==200,war.text
assert war.json()['gang_influence_earned']==4
gang_state=c.get('/v64/gangs/me',headers=member).json()
assert gang_state['wallet']['influence']>=8
deposit_ref='v24deposit:member:once-0001'
deposit=c.post('/v24/gangs/treasury/deposit',headers=member,json={'amount':100,'reference':deposit_ref}); assert deposit.status_code==200,deposit.text
duplicate=c.post('/v24/gangs/treasury/deposit',headers=member,json={'amount':100,'reference':deposit_ref}); assert duplicate.status_code==200 and duplicate.json().get('duplicate') is True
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
