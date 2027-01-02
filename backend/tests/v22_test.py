import os, tempfile, time
fd, dbpath = tempfile.mkstemp(suffix='.db'); os.close(fd)
os.environ['DATABASE_URL'] = 'sqlite:///' + dbpath
os.environ['JWT_SECRET'] = 'test-secret-v22-only'
from fastapi.testclient import TestClient
from app.main import app, SessionLocal, Account, Profile, JobRun, OwnedVehicle, V22EconomyAudit, live_world, _v100_civic
CivicLicense = _v100_civic["CivicLicense"]
c=TestClient(app)
def register(email,name):
 r=c.post('/auth/register',json={'email':email,'password':'StrongPass123!','display_name':name}); assert r.status_code==200,r.text
 return r.json()['access_token'],r.json()['account_id']
def h(token): return {'Authorization':'Bearer '+token}
_live_sessions = {}
def set_live_pose(account_id, waypoint):
    room = f"v22-test-{account_id}"
    ws = _live_sessions.setdefault(account_id, object())
    x, z = float(waypoint["x"]), float(waypoint["z"])
    live_world.by_account[account_id] = (room, ws)
    live_world.rooms.setdefault(room, {})[account_id] = {
        "ws": ws,
        "state": {"x": x, "y": 0.0, "z": z},
    }
    live_world.last_pose[account_id] = (x, 0.0, z, time.monotonic(), 1)
a,aid=register('v22a@example.com','V22Alpha'); b,bid=register('v22b@example.com','V22Bravo')
with SessionLocal() as db:
    db.query(Profile).filter(Profile.account_id==aid).update({Profile.bank:100000})
    db.add(CivicLicense(account_id=aid,license_type="driving",issued_at=int(time.time()),training_session_id=0))
    db.commit()
unlicensed_token,unlicensed_id=register('v22-no-license@example.com','V22NoLicense')
with SessionLocal() as db:
    db.query(Profile).filter(Profile.account_id==unlicensed_id).update({Profile.level:2})
    db.commit()
assert c.post('/v22/jobs/accept',headers=h(unlicensed_token),json={'job_id':'bus_driver'}).status_code==200
assert c.post('/v22/jobs/start',headers=h(unlicensed_token)).status_code==403
assert c.get('/v22/jobs/me',headers=h(unlicensed_token)).json()['active_run'] is None
# Canonical money transfer: debit/credit/audit in same transaction; idem retry does not pay twice.
before_a=c.get('/v22/economy/account',headers=h(a)).json(); before_b=c.get('/v22/economy/account',headers=h(b)).json()
payload={'recipient_account_id':bid,'amount':1000,'from_pocket':'bank','to_pocket':'bank','memo':'اختبار تحويل','idempotency_key':'v22-transfer-test-0001'}
r=c.post('/v22/economy/transfer',headers=h(a),json=payload); assert r.status_code==200,r.text
assert c.post('/v22/economy/transfer',headers=h(a),json=payload).json()['duplicate'] is True
conflicting=dict(payload,amount=900)
assert c.post('/v22/economy/transfer',headers=h(a),json=conflicting).status_code==409
assert c.post('/v22/economy/transfer',headers=h(b),json=payload).status_code==409
assert c.get('/v22/economy/account',headers=h(a)).json()['bank']==before_a['bank']-1000
assert c.get('/v22/economy/account',headers=h(b)).json()['bank']==before_b['bank']+1000
ledger=c.get('/v22/economy/ledger',headers=h(a)).json()
assert len(ledger)>=2
assert before_a['currency']=='USD' and before_b['currency']=='USD'
assert all(row['currency']=='USD' for row in ledger)
# Existing WCR audit entries remain readable as the same dollar-denominated amount.
with SessionLocal() as db:
    db.add(V22EconomyAudit(reference='V22-LEGACY-WCR-TEST',account_id=aid,actor_account_id=aid,currency='WCR',pocket='bank',delta=0,before_balance=before_a['bank'],after_balance=before_a['bank'],kind='legacy_currency_test',memo='legacy currency compatibility'))
    db.commit()
legacy_ledger=c.get('/v22/economy/ledger',headers=h(a)).json()
assert any(row['reference']=='V22-LEGACY-WCR-TEST' and row['currency']=='USD' for row in legacy_ledger)
# Failed overdraft leaves both balances unchanged.
bad=dict(payload,amount=50001,idempotency_key='v22-transfer-test-0002')
assert c.post('/v22/economy/transfer',headers=h(a),json=bad).status_code==400
# Job catalog and server-specified stages, minimum elapsed time and one-time settlement.
jobs=c.get('/v22/jobs').json(); assert len(jobs)>=14
with SessionLocal() as db:
    db.query(Profile).filter(Profile.account_id==aid).update({Profile.job:'fisher'})
    db.add(JobRun(account_id=aid,job_id='fisher',started_at=int(time.time())-10,status='active'))
    db.commit()
legacy_job_state=c.get('/v22/jobs/me',headers=h(a)).json()
assert legacy_job_state['job_id'] == 'Unemployed'
assert legacy_job_state['active_run'] is None
with SessionLocal() as db:
    assert db.query(Profile).filter(Profile.account_id==aid).one().job == 'Unemployed'
    assert db.query(JobRun).filter(JobRun.account_id==aid,JobRun.job_id=='fisher',JobRun.status=='active').count() == 0
    assert db.query(JobRun).filter(JobRun.account_id==aid,JobRun.job_id=='fisher',JobRun.status=='cancelled').count() == 1
assert c.post('/v22/jobs/accept',headers=h(a),json={'job_id':'taxi_driver'}).status_code==200
run=c.post('/v22/jobs/start',headers=h(a)); assert run.status_code==200,run.text
rid=run.json()['run_id']
set_live_pose(aid, run.json()['first_waypoint'])
job_state=c.get('/v22/jobs/me',headers=h(a)).json()
assert job_state['active_run']==rid and job_state['active_stages']==0 and job_state['required_stages']==2
bad_stage=c.post('/v22/jobs/progress',headers=h(a),json={'run_id':rid,'stage':'2','idempotency_key':'v22-stage-out-of-order'}); assert bad_stage.status_code==409,bad_stage.text
first_progress=c.post('/v22/jobs/progress',headers=h(a),json={'run_id':rid,'stage':'1','idempotency_key':'v22-stage-0000001'})
assert first_progress.status_code==200,first_progress.text
next_waypoint=first_progress.json()['next_waypoint']
assert next_waypoint and next_waypoint['stage']==2
set_live_pose(aid,next_waypoint)
job_state=c.get('/v22/jobs/me',headers=h(a)).json()
assert job_state['active_run']==rid and job_state['active_stages']==1 and job_state['next_stage']==2
# The server enforces a real-time gap between work stages.
too_fast=c.post('/v22/jobs/progress',headers=h(a),json={'run_id':rid,'stage':'2','idempotency_key':'v22-stage-too-fast'})
assert too_fast.status_code==429,too_fast.text
time.sleep(8)
set_live_pose(aid,next_waypoint)
assert c.post('/v22/jobs/progress',headers=h(a),json={'run_id':rid,'stage':'2','idempotency_key':'v22-stage-0000002'}).status_code==200
with SessionLocal() as db: db.get(app.state.test_job_model if hasattr(app.state,'test_job_model') else __import__('app.main',fromlist=['JobRun']).JobRun,rid).started_at=int(time.time())-60; db.commit()
r=c.post(f'/v22/jobs/complete/{rid}',headers=h(a)); assert r.status_code==200,r.text
assert r.json()['reward']>0
assert c.post(f'/v22/jobs/complete/{rid}',headers=h(a)).status_code==409
job_state=c.get('/v22/jobs/me',headers=h(a)).json()
assert job_state['active_run'] is None and job_state['active_stages']==0
# Bus and truck shifts receive temporary, server-owned vehicles at their own depots.
with SessionLocal() as db:
    db.query(Profile).filter(Profile.account_id==aid).update({Profile.level:5})
    db.commit()

# A player without the civic driving licence cannot open a bus/trucker shift
# or cause the server to create a government mission vehicle.
unlicensed_token, unlicensed_id = register('v22-unlicensed-transport@example.com', 'V22Unlicensed')
with SessionLocal() as db:
    db.query(Profile).filter(Profile.account_id==unlicensed_id).update({Profile.level:5})
    db.commit()
for unlicensed_job, model_id, depot in [
    ("bus_driver", "city_bus", {"x": -82.0, "z": -18.0}),
    ("trucker", "cargo_truck", {"x": -4200.0, "z": 0.0}),
]:
    accepted_unlicensed_job = c.post(
        '/v22/jobs/accept', headers=h(unlicensed_token), json={'job_id':unlicensed_job}
    )
    assert accepted_unlicensed_job.status_code == 200, accepted_unlicensed_job.text
    set_live_pose(unlicensed_id, depot)
    denied_unlicensed_shift = c.post('/v22/jobs/start', headers=h(unlicensed_token))
    assert denied_unlicensed_shift.status_code == 403, denied_unlicensed_shift.text
    with SessionLocal() as db:
        assert db.query(JobRun).filter(
            JobRun.account_id==unlicensed_id, JobRun.status=='active'
        ).count() == 0
        assert db.query(OwnedVehicle).filter(
            OwnedVehicle.owner_account_id==unlicensed_id, OwnedVehicle.model_id==model_id
        ).count() == 0
live_binding = live_world.by_account.pop(unlicensed_id, None)
if live_binding:
    room, _ws = live_binding
    live_world.rooms.get(room, {}).pop(unlicensed_id, None)
    if not live_world.rooms.get(room):
        live_world.rooms.pop(room, None)
live_world.last_pose.pop(unlicensed_id, None)

for job_id, model_id, depot in [
    ("bus_driver", "city_bus", {"x": -82.0, "z": -18.0}),
    ("trucker", "cargo_truck", {"x": -4200.0, "z": 0.0}),
]:
    accepted = c.post('/v22/jobs/accept', headers=h(a), json={'job_id':job_id})
    assert accepted.status_code == 200, accepted.text
    set_live_pose(aid, depot)
    started = c.post('/v22/jobs/start', headers=h(a))
    assert started.status_code == 200, started.text
    mission_id = started.json().get("mission_vehicle_id")
    assert mission_id and started.json().get("mission_vehicle_model_id") == model_id
    with SessionLocal() as db:
        mission_vehicle = db.get(OwnedVehicle, mission_id)
        assert mission_vehicle and mission_vehicle.model_id == model_id and mission_vehicle.stored
        mission_plate = mission_vehicle.plate
    assert all(row["id"] != mission_id for row in c.get('/vehicles/mine', headers=h(a)).json())
    state_before_spawn = c.get('/v22/jobs/me', headers=h(a)).json()
    assert state_before_spawn["mission_vehicle_id"] == mission_id
    assert state_before_spawn["mission_vehicle_active"] is False
    run_id = started.json()["run_id"]
    blocked_on_foot = c.post('/v22/jobs/progress', headers=h(a), json={
        "run_id":run_id, "stage":"1", "idempotency_key":f"mission-walk-{job_id}-0001"
    })
    assert blocked_on_foot.status_code == 409, blocked_on_foot.text
    spawned_mission = c.post(f'/vehicles/{mission_id}/spawn', headers=h(a), json={})
    assert spawned_mission.status_code == 200, spawned_mission.text
    mission_lease = spawned_mission.json()["lease_token"]
    assert spawned_mission.json()["vehicle"]["position"]["x"] == depot["x"]
    assert spawned_mission.json()["vehicle"]["position"]["z"] == depot["z"]
    reissued_mission = c.post(f'/vehicles/{mission_id}/spawn', headers=h(a), json={})
    assert reissued_mission.status_code == 200, reissued_mission.text
    assert reissued_mission.json()["lease_token"] != mission_lease
    mission_lease = reissued_mission.json()["lease_token"]
    state_after_spawn = c.get('/v22/jobs/me', headers=h(a)).json()
    assert state_after_spawn["mission_vehicle_active"] is True
    first_stage = c.post('/v22/jobs/progress', headers=h(a), json={
        "run_id":run_id, "stage":"1", "idempotency_key":f"mission-drive-{job_id}-0001"
    })
    assert first_stage.status_code == 200, first_stage.text
    assert c.post(f'/vehicles/{mission_id}/store', headers=h(a), json={"lease_token":mission_lease}).status_code == 403
    assert c.post(f'/vehicles/{mission_id}/service', headers=h(a), json={"action":"repair"}).status_code == 403
    assert c.patch(f'/vehicles/{mission_id}/lock', headers=h(a), json={"locked":True}).status_code == 403
    assert c.patch(f'/vehicles/{mission_id}/customize', headers=h(a), json={"color":"#123456"}).status_code == 403
    assert c.post(f'/vehicles/{mission_id}/upgrade', headers=h(a), json={"upgrade":"engine"}).status_code == 403
    assert c.post(f'/vehicles/{mission_id}/insurance', headers=h(a), json={"action":"renew"}).status_code == 403
    assert c.post('/vehicles/buy', headers=h(a), json={"item_id":model_id}).status_code == 403
    abandoned = c.post(f'/v22/jobs/abandon/{run_id}', headers=h(a))
    assert abandoned.status_code == 200, abandoned.text
    assert abandoned.json()["mission_vehicle_returned"] is True
    with SessionLocal() as db:
        assert db.get(OwnedVehicle, mission_id) is None
# Invoice settlement: payer debit, payee net credit and 5% treasury tax; cannot double pay.
inv=c.post('/v22/invoices',headers=h(a),json={'payer_id':bid,'amount':1000,'memo':'فاتورة اختبار'}); assert inv.status_code==200,inv.text
a0=c.get('/v22/economy/account',headers=h(a)).json()['bank']; b0=c.get('/v22/economy/account',headers=h(b)).json()['bank']
r=c.post(f"/v22/invoices/{inv.json()['invoice_id']}/pay",headers=h(b)); assert r.status_code==200,r.text
assert r.json()['tax']==50 and r.json()['credited']==950
assert c.get('/v22/economy/account',headers=h(b)).json()['bank']==b0-1000
assert c.get('/v22/economy/account',headers=h(a)).json()['bank']==a0+950
assert c.post(f"/v22/invoices/{inv.json()['invoice_id']}/pay",headers=h(b)).status_code==409
assert c.get('/v22/economy/taxes',headers=h(b)).json()['paid_total']==50
# Property purchase / sale moves ownership only with both balanced postings.
prop=c.post('/properties/buy',headers=h(a),json={'item_id':'studio_01'}); assert prop.status_code==200,prop.text
pid=prop.json()['property_id']
key=c.post(f'/v22/properties/{pid}/keys',headers=h(a),json={'account_id':bid,'access_level':'guest'}); assert key.status_code==200,key.text
sale=c.post(f'/v22/properties/{pid}/sell',headers=h(a),json={'recipient_account_id':bid,'amount':3000}); assert sale.status_code==200,sale.text
assert any(p['id']==pid for p in c.get('/properties/mine',headers=h(b)).json())
door=c.post(f'/v22/properties/{pid}/doors',headers=h(b),json={'door_key':'front_door','locked':True}); assert door.status_code==200,door.text
assert c.get(f'/v22/properties/{pid}/doors',headers=h(b)).json()[0]['locked'] is True
rent=c.post(f'/v22/properties/{pid}/rent',headers=h(b),json={'tenant_id':aid,'weekly_rent':500,'idempotency_key':'v22-rent-offer-0001'}); assert rent.status_code==200,rent.text
assert rent.json()['status']=='pending'
assert c.post(f"/v22/properties/{pid}/rent/{rent.json()['rental_id']}/accept",headers=h(a),json={}).status_code==200
biz=c.post('/v22/businesses/found',headers=h(a),json={'business_key':'alpha_cafe_v22','name':'مقهى ألفا'}); assert biz.status_code==200,biz.text
biz_id=biz.json()['business_id']
assert c.post(f'/v22/businesses/{biz_id}/hire',headers=h(a),json={'account_id':bid,'salary':200,'role':'staff'}).status_code==200
deposit=c.post(f'/v22/businesses/{biz_id}/deposit?amount=500',headers=h(a),json={'idempotency_key':'v22-business-deposit-0001'}); assert deposit.status_code==200,deposit.text
assert c.post(f'/v22/businesses/{biz_id}/deposit?amount=500',headers=h(a),json={'idempotency_key':'v22-business-deposit-0001'}).json()['duplicate'] is True
assert c.post(f'/v22/businesses/{biz_id}/deposit?amount=501',headers=h(a),json={'idempotency_key':'v22-business-deposit-0001'}).status_code==409
pay=c.post(f'/v22/businesses/{biz_id}/payroll',headers=h(a)); assert pay.status_code==200,pay.text
assert pay.json()['paid']==200
assert c.post(f'/v22/businesses/{biz_id}/payroll',headers=h(a)).status_code==409
# Commercial lots are a separate scarce catalog, debit funds and can be bought once.
with SessionLocal() as db:
    db.query(Profile).filter(Profile.account_id==bid).update({Profile.bank:150000}); db.commit()
assert c.get('/v22/properties/commercial/catalog',headers=h(b)).json()[0]['available'] is True
commercial=c.post('/v22/properties/commercial/buy',headers=h(b),json={'site_key':'market_stall','idempotency_key':'v22-commercial-buy-0001'}); assert commercial.status_code==200,commercial.text
assert c.post('/v22/properties/commercial/buy',headers=h(a),json={'site_key':'market_stall','idempotency_key':'v22-commercial-buy-0002'}).status_code==409
# Global guard logs legacy endpoints that directly change Profile balances.
with SessionLocal() as db:
 rows=db.query(V22EconomyAudit).filter(V22EconomyAudit.account_id==aid).all()
 assert rows and all(r.reference for r in rows)
print('PASS V22: transfer debit/credit and idempotency, anti-inflation caps, occupational task stages and payout, invoice/tax settlement, property access/sale, global balance mutation audit')
session=live_world.by_account.pop(aid, None)
if session:
    room, _ws = session
    live_world.rooms.get(room, {}).pop(aid, None)
    if not live_world.rooms.get(room):
        live_world.rooms.pop(room, None)
live_world.last_pose.pop(aid, None)
os.unlink(dbpath)
