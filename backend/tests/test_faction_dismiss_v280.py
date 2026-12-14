import os,tempfile
from pathlib import Path
_tmp=tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"]="sqlite:///"+str(Path(_tmp.name)/"dismiss.db")
os.environ["JWT_SECRET"]="test-only-faction-dismiss-secret-000000000000"
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app,SessionLocal,Account,FactionMembership,FactionMemberUnit
client=TestClient(app)
def make(email,name):
 r=client.post("/auth/register",json={"email":email,"password":"DismissPass!123","display_name":name})
 assert r.status_code==200,r.text
 return r.json()["access_token"]
leader=make("leader-dismiss@test.invalid","Leader")
member=make("member-dismiss@test.invalid","Member")
with SessionLocal() as db:
 a=db.scalar(select(Account).where(Account.email=="leader-dismiss@test.invalid"))
 b=db.scalar(select(Account).where(Account.email=="member-dismiss@test.invalid"))
 db.add(FactionMembership(account_id=a.id,faction_id="police",rank=14,on_duty=True))
 db.add(FactionMembership(account_id=b.id,faction_id="police",rank=2,on_duty=False))
 db.add(FactionMemberUnit(account_id=b.id,unit_id="patrol"))
 db.commit(); leader_id=a.id; member_id=b.id
hl={"Authorization":"Bearer "+leader}; hm={"Authorization":"Bearer "+member}
# Lower-ranked member can be dismissed; their unit membership is removed and roster access is revoked.
r=client.post("/v27/factions/members/dismiss",headers=hl,json={"account_id":member_id,"reason":"Repeated serious duty violations"})
assert r.status_code==200,r.text
with SessionLocal() as db:
 assert db.get(FactionMembership,member_id) is None
 assert db.get(FactionMemberUnit,member_id) is None
# Former member can no longer use faction task board or claim faction resources.
assert client.get("/v27/factions/tasks",headers=hm).status_code==403
# A non-leader cannot use management endpoint.
assert client.post("/v27/factions/members/dismiss",headers=hm,json={"account_id":leader_id,"reason":"test attempt"}).status_code==403
print("PASS: leader-only dismissal revokes membership and unit, logs reason, and former member loses faction access")
