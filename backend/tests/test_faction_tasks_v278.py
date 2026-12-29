import os,tempfile
from pathlib import Path
_tmp=tempfile.TemporaryDirectory()
os.environ['DATABASE_URL']='sqlite:///'+str(Path(_tmp.name)/'tasks.db')
os.environ['JWT_SECRET']='test-only-task-secret-000000000000000000000'
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app,SessionLocal,Account,FactionMembership,FactionMemberUnit
client=TestClient(app)
r=client.post('/auth/register',json={'email':'task@test.invalid','password':'TaskPass!123','display_name':'TaskTester'})
assert r.status_code==200,r.text
h={'Authorization':'Bearer '+r.json()['access_token']}
with SessionLocal() as db:
 a=db.scalar(select(Account).where(Account.email=='task@test.invalid'))
 db.add(FactionMembership(account_id=a.id,faction_id='police',rank=1,on_duty=True))
 db.add(FactionMemberUnit(account_id=a.id,unit_id='patrol'))
 db.commit()
board=client.get('/v27/factions/tasks',headers=h)
assert board.status_code==200,board.text
patrol=next(t for t in board.json()['tasks'] if 'دورية' in t['title'])
assert patrol['available'] is True,board.json()
claim=client.post('/v27/factions/tasks/claim',headers=h,json={'task_id':patrol['id']})
assert claim.status_code==200,claim.text
second=client.post('/v27/factions/tasks/claim',headers=h,json={'task_id':patrol['id']})
assert second.status_code==409,second.text
complete=client.post('/v27/factions/tasks/complete',headers=h,json={'task_id':patrol['id'],'report':'تمت الدورية وتم تسجيل الملاحظات.'})
assert complete.status_code==200,complete.text
assert complete.json()['status']=='completed'
assert client.post('/v27/factions/tasks/complete',headers=h,json={'task_id':patrol['id'],'report':'محاولة إتمام ثانية غير مسموحة.'}).status_code==403
# Core-faction progression is ordered per account and per rank stage, not a raw task counter.
next_board=client.get('/v27/factions/tasks',headers=h)
sequence=next_board.json()['task_sequence']
assert sequence['ordered'] is True and sequence['completed']==1 and sequence['next_task']=='تنظيم المرور',sequence
traffic=next(t for t in next_board.json()['tasks'] if t['title']=='تنظيم المرور')
investigation=next(t for t in next_board.json()['tasks'] if t['title']=='متابعة بلاغ')
assert traffic['available'] is True and traffic['sequence_required'] is True
assert investigation['available'] is False and investigation['sequence_required'] is False
assert client.post('/v27/factions/tasks/claim',headers=h,json={'task_id':investigation['id']}).status_code==409
assert client.post('/v27/factions/tasks/claim',headers=h,json={'task_id':traffic['id']}).status_code==200
traffic_done=client.post('/v27/factions/tasks/complete',headers=h,json={'task_id':traffic['id'],'report':'تم تنظيم المرور وتوثيق المخالفات.'})
assert traffic_done.status_code==200,traffic_done.text
third_board=client.get('/v27/factions/tasks',headers=h)
third_sequence=third_board.json()['task_sequence']
investigation_next=next(t for t in third_board.json()['tasks'] if t['title']=='متابعة بلاغ')
assert third_sequence['completed']==2 and third_sequence['next_task']=='متابعة بلاغ',third_sequence
assert investigation_next['available'] is True and investigation_next['sequence_number']==3
print('PASS: rank-0 member follows the exact three-step police sequence; each completion unlocks only the next verified task')
# Gang missions use the existing V24 gang-membership authority, not a fabricated faction row.
r2=client.post('/auth/register',json={'email':'gangtask@test.invalid','password':'GangTaskPass!123','display_name':'GangTask'})
assert r2.status_code==200,r2.text
gh={'Authorization':'Bearer '+r2.json()['access_token']}
with SessionLocal() as db:
 ga=db.scalar(select(Account).where(Account.email=='gangtask@test.invalid'))
 gid=db.execute(__import__('sqlalchemy').text("INSERT INTO v24_gangs(name,tag,owner_account_id,headquarters_key,created_at) VALUES('Task Crew','TQ1',:aid,'safehouse_task',100) RETURNING id"),{'aid':ga.id}).scalar_one()
 db.execute(__import__('sqlalchemy').text("INSERT INTO v24_gang_members(gang_id,account_id,rank,joined_at,active) VALUES(:g,:a,'leader',100,1)"),{'g':gid,'a':ga.id})
 db.commit()
gboard=client.get('/v27/factions/tasks',headers=gh)
assert gboard.status_code==200 and gboard.json()['faction_id']=='gang',gboard.text
gtask=gboard.json()['tasks'][0]
assert gtask['available'] is True,gboard.json()
assert client.post('/v27/factions/tasks/claim',headers=gh,json={'task_id':gtask['id']}).status_code==200
print('PASS: gang task board and claims resolve real active V24 gang membership and leader rank')
