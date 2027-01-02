import os, tempfile, time
from pathlib import Path
fd, dbpath = tempfile.mkstemp(suffix='.db'); os.close(fd)
os.environ['DATABASE_URL'] = 'sqlite:///' + dbpath
os.environ['JWT_SECRET'] = 'test-secret-v14-only'
from fastapi.testclient import TestClient
from app.main import app, SessionLocal, Account, Profile, OwnedVehicle, PlayerState, FactionMembership, live_world, account_from_token
c=TestClient(app)
def register(email,name):
 r=c.post('/auth/register',json={'email':email,'password':'StrongPass123!','display_name':name}); assert r.status_code==200,r.text
 return r.json()['access_token'],r.json()['account_id']
def h(t): return {'Authorization':'Bearer '+t}
player, pid=register('player@example.com','PlayerOne')
ems, eid=register('ems@example.com','MedicOne')
admin, aid=register('admin@example.com','AdminOne')
with SessionLocal() as db:
    db.get(Account,aid).role='owner'
    db.scalar(__import__('sqlalchemy').select(Profile).where(Profile.account_id==eid)).faction='ems'
    db.add(FactionMembership(account_id=eid,faction_id='ems',rank=4,on_duty=True))
    db.commit()
assert c.get('/medical/status',headers=h(player)).json()['health']==100
r=c.post('/medical/damage?amount=100',headers=h(player)); assert r.status_code==400
r=c.post('/medical/damage?amount=50',headers=h(player)); assert r.json()['health']==50
r=c.post('/medical/damage?amount=50',headers=h(player)); assert r.json()['is_down'] is True
assert c.post('/medical/revive',headers=h(player),json={'target_account_id':pid}).status_code==403
r=c.post('/medical/revive',headers=h(ems),json={'target_account_id':pid}); assert r.status_code==200 and r.json()['health']==50,r.text
# Hospital treatment follows the authenticated live-world pose, not a stale database snapshot.
class V14MedicalSocket:
    async def send_text(self, message):
        return None
medical_room = "main:v14-medical-room"
medical_ws = V14MedicalSocket()
with SessionLocal() as db:
    db.add(PlayerState(account_id=pid, x=14.0, y=0.15, z=-14.0))
    db.commit()
live_world.by_account[pid] = (medical_room, medical_ws)
live_world.rooms.setdefault(medical_room, {})[pid] = {
    "ws": medical_ws,
    "state": {"x": 100.0, "y": 0.15, "z": 100.0}
}
r=c.post('/medical/hospital',headers=h(player)); assert r.status_code==409,r.text
with SessionLocal() as db:
    hospital_state = db.get(PlayerState, pid)
    hospital_state.x, hospital_state.y, hospital_state.z = 100.0, 0.15, 100.0
    db.commit()
live_world.rooms[medical_room][pid]["state"] = {"x": 14.0, "y": 0.15, "z": -14.0}
r=c.post('/medical/hospital',headers=h(player)); assert r.status_code==200 and r.json()['health']==100,r.text
# Fines require two live characters in the same room with fresh authoritative poses.
class V14FineSocket:
    async def send_text(self, message):
        return None
# Resolve identities from the exact bearer tokens used by the request.
actor_id = account_from_token(admin)
target_id = account_from_token(player)
assert actor_id is not None and target_id == pid and actor_id == aid
live_world.by_account[actor_id] = ("main:v14-test-room", V14FineSocket())
live_world.by_account[target_id] = ("main:v14-test-room", V14FineSocket())
fine_now = time.monotonic()
live_world.last_pose[actor_id] = (0.0, 0.0, 0.0, fine_now, 1)
live_world.last_pose[target_id] = (2.0, 0.0, 0.0, fine_now, 1)
r=c.post('/police/fines',headers=h(admin),json={'target_account_id':target_id,'reason':'Speeding in city zone','amount':150}); assert r.status_code==200,r.text
fine_id=r.json()['fine_id']
assert len(c.get('/police/fines',headers=h(player)).json())==1
assert c.post(f'/police/fines/{fine_id}/pay',headers=h(player)).status_code==200
assert c.post(f'/police/fines/{fine_id}/pay',headers=h(player)).status_code==409
with SessionLocal() as db:
 v=OwnedVehicle(owner_account_id=pid,model_id='sedan_01',display_name='Sedan',plate='V14TEST01'); db.add(v); db.commit(); vid=v.id
r=c.post('/admin/vehicles/impound',headers=h(admin),json={'vehicle_id':vid,'reason':'Illegal parking','fee':200}); assert r.status_code==200,r.text
imp_id=r.json()['impound_id']
assert len(c.get('/vehicles/impounded',headers=h(player)).json())==1
assert c.post(f'/vehicles/impounded/{imp_id}/release',headers=h(player)).status_code==200
print('PASS: V14 medical state, damage/downed state, EMS-only revive, hospital treatment, traffic fine payment anti-repeat, vehicle impound and paid release')
os.unlink(dbpath)
