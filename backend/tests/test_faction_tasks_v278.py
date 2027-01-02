import os,tempfile,time
from pathlib import Path
_tmp=tempfile.TemporaryDirectory()
os.environ['DATABASE_URL']='sqlite:///'+str(Path(_tmp.name)/'tasks.db')
os.environ['JWT_SECRET']='test-only-task-secret-000000000000000000000'
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app,SessionLocal,Account,FactionMembership,FactionMemberUnit,FactionActionLog,live_world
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
assert board.json()['task_path_version']=='V104'
assert board.json()['evidence_policy']=='server_action_after_claim'
patrol=next(t for t in board.json()['tasks'] if 'دورية' in t['title'])
assert patrol['available'] is True,board.json()
# An old action log from before the claim must not satisfy a newly claimed task.
with SessionLocal() as db:
 member=db.scalar(select(Account).where(Account.email=='task@test.invalid'))
 db.add(FactionActionLog(account_id=member.id,faction_id='police',action_key='police.report',details='بلاغ سابق قبل حجز المهمة'))
 db.commit()
claim=client.post('/v27/factions/tasks/claim',headers=h,json={'task_id':patrol['id']})
assert claim.status_code==200,claim.text
second=client.post('/v27/factions/tasks/claim',headers=h,json={'task_id':patrol['id']})
assert second.status_code==409,second.text
claimed_board=client.get('/v27/factions/tasks',headers=h)
claimed_patrol=next(t for t in claimed_board.json()['tasks'] if t['id']==patrol['id'])
assert claimed_patrol['evidence_required'] is True and claimed_patrol['evidence_verified'] is False
missing_evidence=client.post('/v27/factions/tasks/complete',headers=h,json={'task_id':patrol['id'],'report':'تقرير بلا أي حدث موثق.'})
assert missing_evidence.status_code==409 and missing_evidence.json()['detail']['code']=='faction_task_evidence_missing',missing_evidence.text
patrol_action=client.post('/v23/police/actions',headers=h,json={'action':'report','details':'تقرير دورية ميدانية موثق بعد استلام المهمة.'})
assert patrol_action.status_code==200,patrol_action.text
verified_board=client.get('/v27/factions/tasks',headers=h)
verified_patrol=next(t for t in verified_board.json()['tasks'] if t['id']==patrol['id'])
assert verified_patrol['evidence_verified'] is True
complete=client.post('/v27/factions/tasks/complete',headers=h,json={'task_id':patrol['id'],'report':'تمت الدورية وتم تسجيل الملاحظات.'})
assert complete.status_code==200,complete.text
assert complete.json()['status']=='pending_review' and complete.json()['service_points_awarded']==0
assert client.post('/v27/factions/tasks/complete',headers=h,json={'task_id':patrol['id'],'report':'محاولة إتمام ثانية غير مسموحة.'}).status_code==403
# A report alone must not award points or unlock the next step before a leader reviews it.
pending_board=client.get('/v27/factions/tasks',headers=h)
assert pending_board.json()['task_sequence']['completed']==0
assert pending_board.json()['task_sequence']['next_task']=='دورية ميدانية'
assert any(t['id']==patrol['id'] and t['status']=='pending_review' and t['assigned_to_me'] for t in pending_board.json()['tasks'])
assert client.post('/v27/factions/tasks/claim',headers=h,json={'task_id':patrol['id']}).status_code==409
reviewer_reg=client.post('/auth/register',json={'email':'taskleader@test.invalid','password':'TaskLeaderPass!123','display_name':'TaskLeader'})
assert reviewer_reg.status_code==200,reviewer_reg.text
rh={'Authorization':'Bearer '+reviewer_reg.json()['access_token']}
with SessionLocal() as db:
 leader=db.scalar(select(Account).where(Account.email=='taskleader@test.invalid'))
 db.add(FactionMembership(account_id=leader.id,faction_id='police',rank=12,on_duty=True))
 db.commit()
leader_board=client.get('/v27/factions/tasks',headers=rh)
pending=next(t for t in leader_board.json()['tasks'] if t['id']==patrol['id'])
assert pending['status']=='pending_review' and pending['review_available'] is True
assert pending['review_report']=='تمت الدورية وتم تسجيل الملاحظات.' and pending['review_submitted_by'] is not None
# A second game server owns independent task instances and cannot read or review main-server tasks.
remote_reg=client.post('/auth/register',json={'email':'taskremote@test.invalid','password':'TaskRemotePass!123','display_name':'TaskRemote'})
assert remote_reg.status_code==200,remote_reg.text
remote_h={'Authorization':'Bearer '+remote_reg.json()['access_token']}
with SessionLocal() as db:
 remote_account=db.scalar(select(Account).where(Account.email=='taskremote@test.invalid'))
 remote_account.server_id='server-2'
 db.add(FactionMembership(account_id=remote_account.id,faction_id='police',rank=1,on_duty=True))
 db.add(FactionMemberUnit(account_id=remote_account.id,unit_id='patrol'))
 db.commit()
remote_board=client.get('/v27/factions/tasks',headers=remote_h)
assert remote_board.status_code==200,remote_board.text
main_ids={item['id'] for item in leader_board.json()['tasks']}
remote_ids={item['id'] for item in remote_board.json()['tasks']}
assert main_ids.isdisjoint(remote_ids),(main_ids,remote_ids)
assert client.post('/v27/factions/tasks/claim',headers=remote_h,json={'task_id':patrol['id']}).status_code==404

remote_leader_reg=client.post('/auth/register',json={'email':'taskremoteleader@test.invalid','password':'TaskRemoteLeaderPass!123','display_name':'TaskRemoteLeader'})
assert remote_leader_reg.status_code==200,remote_leader_reg.text
remote_leader_h={'Authorization':'Bearer '+remote_leader_reg.json()['access_token']}
with SessionLocal() as db:
 remote_leader=db.scalar(select(Account).where(Account.email=='taskremoteleader@test.invalid'))
 remote_leader.server_id='server-2'
 db.add(FactionMembership(account_id=remote_leader.id,faction_id='police',rank=12,on_duty=True))
 db.commit()
remote_leader_board=client.get('/v27/factions/tasks',headers=remote_leader_h)
assert remote_leader_board.status_code==200,remote_leader_board.text
assert all(item['status']!='pending_review' for item in remote_leader_board.json()['tasks'])
assert client.post('/v27/factions/tasks/review',headers=remote_leader_h,json={
 'task_id':patrol['id'],'decision':'approve','reason':'محاولة مراجعة مهمة في خادم آخر'
}).status_code==404
with SessionLocal() as db:
 leader=db.scalar(select(Account).where(Account.email=='taskleader@test.invalid'))
 membership=db.get(FactionMembership,leader.id)
 membership.on_duty=False
 db.commit()
off_duty_board=client.get('/v27/factions/tasks',headers=rh)
off_duty_pending=next(t for t in off_duty_board.json()['tasks'] if t['id']==patrol['id'])
assert off_duty_pending['review_available'] is False
assert client.post('/v27/factions/tasks/review',headers=rh,json={'task_id':patrol['id'],'decision':'approve','reason':'المراجع خارج الدوام'}).status_code==403
with SessionLocal() as db:
 leader=db.scalar(select(Account).where(Account.email=='taskleader@test.invalid'))
 db.get(FactionMembership,leader.id).on_duty=True
 db.commit()
with SessionLocal() as db:
 member=db.scalar(select(Account).where(Account.email=='task@test.invalid'))
 db.get(FactionMembership,member.id).rank=12
 db.commit()
assert client.post('/v27/factions/tasks/review',headers=h,json={'task_id':patrol['id'],'decision':'approve','reason':'محاولة اعتماد ذاتي'}).status_code==403
with SessionLocal() as db:
 member=db.scalar(select(Account).where(Account.email=='task@test.invalid'))
 db.get(FactionMembership,member.id).rank=1
 db.commit()
approved=client.post('/v27/factions/tasks/review',headers=rh,json={'task_id':patrol['id'],'decision':'approve','reason':'تمت مراجعة سجل المهمة والتقرير.'})
assert approved.status_code==200 and approved.json()['points_awarded']==20,approved.text
# Only approved reports count toward the ordered rank-stage sequence.
next_board=client.get('/v27/factions/tasks',headers=h)
sequence=next_board.json()['task_sequence']
assert sequence['ordered'] is True and sequence['completed']==1 and sequence['next_task']=='تنظيم المرور',sequence
traffic=next(t for t in next_board.json()['tasks'] if t['title']=='تنظيم المرور')
investigation=next(t for t in next_board.json()['tasks'] if t['title']=='متابعة بلاغ')
assert traffic['available'] is True and traffic['sequence_required'] is True
assert investigation['available'] is False and investigation['sequence_required'] is False
assert client.post('/v27/factions/tasks/claim',headers=h,json={'task_id':investigation['id']}).status_code==409
assert client.post('/v27/factions/tasks/claim',headers=h,json={'task_id':traffic['id']}).status_code==200
traffic_target_reg=client.post('/auth/register',json={'email':'traffictarget@test.invalid','password':'TrafficTargetPass!123','display_name':'TrafficTarget'})
assert traffic_target_reg.status_code==200,traffic_target_reg.text
traffic_target_id=traffic_target_reg.json()['account_id']
with SessionLocal() as db:
 member=db.scalar(select(Account).where(Account.email=='task@test.invalid'))
 live_world.by_account[member.id]=('main',object())
 live_world.by_account[traffic_target_id]=('main',object())
 now=time.monotonic()
 live_world.last_pose[member.id]=(0.0,0.0,0.0,now,1)
 live_world.last_pose[traffic_target_id]=(2.0,0.0,0.0,now,1)
traffic_action=client.post('/v23/police/actions',headers=h,json={'action':'traffic_control','target_account_id':traffic_target_id,'details':'إيقاف مروري موثق ضمن اختبار المهمة.'})
assert traffic_action.status_code==200,traffic_action.text
traffic_done=client.post('/v27/factions/tasks/complete',headers=h,json={'task_id':traffic['id'],'report':'تم تنظيم المرور وتوثيق المخالفات.'})
assert traffic_done.status_code==200 and traffic_done.json()['status']=='pending_review',traffic_done.text
rejected=client.post('/v27/factions/tasks/review',headers=rh,json={'task_id':traffic['id'],'decision':'reject','reason':'التقرير لا يحتوي على تفاصيل كافية.'})
assert rejected.status_code==200 and rejected.json()['status']=='open',rejected.text
third_board=client.get('/v27/factions/tasks',headers=h)
third_sequence=third_board.json()['task_sequence']
assert third_sequence['completed']==1 and third_sequence['next_task']=='تنظيم المرور',third_sequence
assert any(t['id']==traffic['id'] and t['available'] for t in third_board.json()['tasks'])
print('PASS: task reports await independent leadership review; only approved reports award points/unlock ordered steps; rejected reports reopen without credit')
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
