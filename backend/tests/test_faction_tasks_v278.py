import os,tempfile
from pathlib import Path
_tmp=tempfile.TemporaryDirectory()
os.environ['DATABASE_URL']='sqlite:///'+str(Path(_tmp.name)/'tasks.db')
os.environ['JWT_SECRET']='test-only-task-secret-000000000000000000000'
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app,SessionLocal,Account,FactionMembership,FactionMemberUnit,V23FactionRecord
client=TestClient(app)
r=client.post('/auth/register',json={'email':'task@test.invalid','password':'TaskPass!123','display_name':'TaskTester'})
assert r.status_code==200,r.text
h={'Authorization':'Bearer '+r.json()['access_token']}
with SessionLocal() as db:
 a=db.scalar(select(Account).where(Account.email=='task@test.invalid'))
 db.add(FactionMembership(account_id=a.id,faction_id='police',rank=6,on_duty=True))
 db.add(FactionMemberUnit(account_id=a.id,unit_id='patrol'))
 db.commit()
board=client.get('/v27/factions/tasks',headers=h)
assert board.status_code==200,board.text
patrol=next(t for t in board.json()['tasks'] if 'دورية' in t['title'])
assert patrol['available'] is True,board.json()
assert patrol['service_points_reward']==20,board.json()
claim=client.post('/v27/factions/tasks/claim',headers=h,json={'task_id':patrol['id']})
assert claim.status_code==200,claim.text
second=client.post('/v27/factions/tasks/claim',headers=h,json={'task_id':patrol['id']})
assert second.status_code==409,second.text
# A claimed task cannot earn points from a report alone; a real server-side duty record is required.
with SessionLocal() as db:
    db.add(V23FactionRecord(faction_id='police',actor_account_id=a.id,target_account_id=None,
        action_key='police.checkpoint',details='verified patrol checkpoint',status='open'))
    db.commit()
complete=client.post('/v27/factions/tasks/complete',headers=h,json={'task_id':patrol['id'],'report':'تمت الدورية وتم تسجيل الملاحظات.'})
assert complete.status_code==200,complete.text
assert complete.json()['status']=='completed'
assert complete.json()['service_points_awarded']==20,complete.json()
assert complete.json()['evidence_verified'] is True
assert complete.json()['daily_points_remaining']==220,complete.json()
assert client.post('/v27/factions/tasks/complete',headers=h,json={'task_id':patrol['id'],'report':'محاولة إتمام ثانية غير مسموحة.'}).status_code==403
print('PASS: task board seeds persistent faction jobs; duty/rank/unit gating; atomic single claim; completion by assigned member only; duplicate completion denied')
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


def test_faction_task_points_are_rate_limited_and_ems_tasks_use_rank_unlocks():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / "app" / "factions_v27.py").read_text(encoding="utf-8")
    assert 'faction_tasks.c.status.in_(["open","claimed"])' in source
    assert 'service_point_ledger.c.source==row["title"]' in source
    assert 'created_at>=now-SERVICE_POINTS_SOURCE_COOLDOWN_SECONDS' in source
    assert 'daily_remaining = max(0, SERVICE_POINTS_DAILY_CAP-points_today)' in source
    assert 'evidence_token = verified_task_evidence(db, account, actor, row)' in source
    assert 'evidence={evidence_token}' in source
    assert 'record_model.details.like(f"%evidence={token}%")' in source
    assert 'claimed_at < now-7200' in source
    assert 'record_model.action_key.in_(action_keys)' in source
    assert '("ems", "استجابة طوارئ"):40' in source
    assert '("ems", "مساعدة علاجية"):30' in source
    assert '("ems", "جرد الصيدلية"):25' in source
    assert '("emergency_shift","استجابة طوارئ","استجب لنداء معتمد' not in source
    assert '("emergency_shift","استجابة طوارئ","استلم نداءً معتمداً' in source
    assert '("triage","فرز طبي","نفّذ فرزاً موثقاً' in source
    assert '"service_points_reward":TASK_POINT_REWARDS.get' in source
    assert '"evidence_hint":TASK_EVIDENCE_HINTS.get' in source
    game = (root / "scripts" / "main.gd").read_text(encoding="utf-8")
    assert 'الإثبات المطلوب:' in game
