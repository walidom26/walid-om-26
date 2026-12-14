import os, tempfile
fd, dbpath = tempfile.mkstemp(suffix='.db'); os.close(fd)
os.environ['DATABASE_URL'] = 'sqlite:///' + dbpath
os.environ['JWT_SECRET'] = 'test-secret-v16-only'
from fastapi.testclient import TestClient
from app.main import app, SessionLocal, Account, FactionMembership
c=TestClient(app)
def register(email,name):
 r=c.post('/auth/register',json={'email':email,'password':'StrongPass123!','display_name':name}); assert r.status_code==200,r.text
 return r.json()['access_token'],r.json()['account_id']
def h(t): return {'Authorization':'Bearer '+t}
player,pid=register('v16player@example.com','Player16')
admin,admin_id=register('v16admin@example.com','Admin16')
other,oid=register('v16other@example.com','Other16')
with SessionLocal() as db:
 db.get(Account,admin_id).role='owner'
 db.add(FactionMembership(account_id=pid,faction_id='republican_guard',rank=14,on_duty=True))
 db.commit()
# Ticket is created with a first immutable conversation message.
r=c.post('/support/tickets',headers=h(player),json={'subject':'مشكلة في المركبة','message':'المركبة لا تتحرك بعد تسجيل الدخول.'}); assert r.status_code==200,r.text
tid=r.json()['id']
msgs=c.get(f'/support/tickets/{tid}/messages',headers=h(player)); assert msgs.status_code==200 and len(msgs.json())==1
assert c.get(f'/support/tickets/{tid}/messages',headers=h(other)).status_code==404
# Admin replies, assignment is automatic, and player sees the same thread.
r=c.post(f'/support/tickets/{tid}/messages',headers=h(admin),json={'message':'تم استلام البلاغ، نتابع المشكلة.'}); assert r.status_code==200,r.text
assert c.get(f'/support/tickets/{tid}/messages',headers=h(player)).json()[-1]['author_role']=='admin'
# Player follow-up and status close behavior.
r=c.post(f'/support/tickets/{tid}/messages',headers=h(player),json={'message':'شكراً، ما زالت المشكلة موجودة.'}); assert r.status_code==200,r.text
assert c.patch(f'/admin/tickets/{tid}',headers=h(admin),json={'status':'closed'}).status_code==200
assert c.post(f'/support/tickets/{tid}/messages',headers=h(player),json={'message':'رسالة بعد الإغلاق'}).status_code==409
# Faction catalog and per-account membership display.
cat=c.get('/factions/catalog'); assert cat.status_code==200
factions=cat.json()['factions']; assert 'republican_guard' in factions and 'swat' in factions['police']['units']
assert len(factions['republican_guard']['rank_permissions']) == 14
assert factions['republican_guard']['rank_permissions'][-1]['rank_name'] == 'قائد الحرس الجمهوري'
access=c.get('/factions/my-access',headers=h(player)); assert access.status_code==200 and access.json()['faction_id']=='republican_guard' and access.json()['rank_name']=='قائد الحرس الجمهوري'
assert 'guard.command' in access.json()['capabilities_preview']
assert c.get('/factions/my-access',headers=h(other)).json()['member'] is False
print('PASS: V16 ticket conversations, ownership privacy, admin assignment/replies, closed-ticket lock, faction catalog and membership display')
os.unlink(dbpath)
