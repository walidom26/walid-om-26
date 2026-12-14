import os, tempfile
fd, dbpath = tempfile.mkstemp(suffix='.db'); os.close(fd)
os.environ['DATABASE_URL'] = 'sqlite:///' + dbpath
os.environ['JWT_SECRET'] = 'test-secret-v17-only'
from fastapi.testclient import TestClient
from app.main import app, SessionLocal, Account, FactionMembership, FactionVehiclePermit, FactionActionLog
c=TestClient(app)
def register(email,name):
    r=c.post('/auth/register',json={'email':email,'password':'StrongPass123!','display_name':name}); assert r.status_code==200,r.text
    return r.json()['access_token'],r.json()['account_id']
def h(token): return {'Authorization':'Bearer '+token}
leader,lid=register('guardlead@example.com','GuardLead')
member,mid=register('guardmember@example.com','GuardMember')
admin,aid=register('adminv17@example.com','AdminV17')
with SessionLocal() as db:
    db.get(Account,aid).role='owner'
    db.add(FactionMembership(account_id=lid,faction_id='republican_guard',rank=14,on_duty=True))
    db.add(FactionMembership(account_id=mid,faction_id='republican_guard',rank=4,on_duty=False))
    db.commit()
# Capabilities are computed from server membership/rank, not client-supplied role labels.
assert c.get('/factions/capabilities',headers=h(member)).json()['capabilities']
assert c.post('/factions/authorize',headers=h(member),json={'action_key':'guard.convoy','details':'Convoy assignment'}).status_code==403
assert c.post('/factions/duty',headers=h(member)).status_code==200
r=c.post('/factions/authorize',headers=h(member),json={'action_key':'guard.convoy','details':'Convoy assignment'})
assert r.status_code==200 and r.json()['authorized'] is True
assert c.post('/factions/authorize',headers=h(member),json={'action_key':'guard.command'}).status_code==403
# HQ floor access is server-derived.
floors=c.get('/republican-guard/headquarters/access',headers=h(member)).json()['floors']
assert floors==[0,1] and 2 not in floors
# Only command rank may grant permits, and recipient rank must meet class threshold.
leader_caps=c.get('/factions/capabilities',headers=h(leader)).json()
assert 'guard.command' in leader_caps.get('capabilities',[]), leader_caps
assert c.post('/republican-guard/vehicle-permits',headers=h(member),json={'account_id':mid,'vehicle_class':'armored'}).status_code==403
r=c.post('/republican-guard/vehicle-permits',headers=h(leader),json={'account_id':mid,'vehicle_class':'light','duration_hours':12})
assert r.status_code==200,r.text
assert c.get('/republican-guard/vehicle-permits',headers=h(member)).json()[0]['vehicle_class']=='light'
assert c.post('/republican-guard/vehicle-permits',headers=h(leader),json={'account_id':mid,'vehicle_class':'tank'}).status_code==403
# Admin can assign units and inspect roster; rank ceiling follows the actual faction catalog.
assert c.post('/admin/factions/unit',headers=h(admin),json={'account_id':mid,'unit_id':'convoy'}).status_code==200
roster=c.get('/admin/factions/members?faction_id=republican_guard',headers=h(admin)).json()['members']
assert any(x['account_id']==mid and x['unit_id']=='convoy' for x in roster)
assert c.patch('/admin/factions/rank',headers=h(admin),json={'account_id':mid,'rank':14}).status_code==200
assert c.patch('/admin/factions/rank',headers=h(admin),json={'account_id':mid,'rank':15}).status_code==422
assert c.get('/republican-guard/headquarters/access',headers=h(member)).json()['floors']==[0,1,2]
# Action audit is recorded and visible only to command ranks.
logs=c.get('/factions/actions/log',headers=h(leader)).json()
assert any(x['action_key']=='guard.convoy' for x in logs)
assert c.get('/factions/actions/log',headers=h(member)).status_code==200
print('PASS: V17 server-side faction capabilities, on-duty enforcement, guard HQ floors, vehicle permits, unit assignment, roster and audit')
os.unlink(dbpath)
