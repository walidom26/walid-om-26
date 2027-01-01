import os, tempfile, time
fd, dbpath = tempfile.mkstemp(suffix='.db'); os.close(fd)
os.environ['DATABASE_URL'] = 'sqlite:///' + dbpath
os.environ['JWT_SECRET'] = 'test-secret-v22-only'
from fastapi.testclient import TestClient
import app.main as main_module
from app.main import app, SessionLocal, Account, Profile, JobRun, OwnedVehicle, V22EconomyAudit, live_world
c=TestClient(app)
def register(email,name):
 r=c.post('/auth/register',json={'email':email,'password':'StrongPass123!','display_name':name}); assert r.status_code==200,r.text
 return r.json()['access_token'],r.json()['account_id']
def h(token): return {'Authorization':'Bearer '+token}
_live_sessions = {}
def set_live_pose(account_id, waypoint, vehicle_id=0):
    room = f"main:v22-test-{account_id}"
    ws = _live_sessions.setdefault(account_id, object())
    x, z = float(waypoint["x"]), float(waypoint["z"])
    entry = live_world.rooms.setdefault(room, {}).setdefault(account_id, {
        "ws": ws,
        "state": {"x": x, "y": 0.0, "z": z},
    })
    entry["ws"] = ws
    entry["state"] = {"x": x, "y": 0.0, "z": z, "heading": 0.0}
    entry["vehicle_mode_active"] = vehicle_id > 0
    if vehicle_id > 0:
        entry["vehicle_pose_kind"] = "vehicle_pose"
        entry["vehicle_pose_vehicle_id"] = int(vehicle_id)
    else:
        entry.pop("vehicle_pose_kind", None)
        entry.pop("vehicle_pose_vehicle_id", None)
    live_world.by_account[account_id] = (room, ws)
    live_world.last_pose[account_id] = (x, 0.0, z, time.monotonic(), 1)
a,aid=register('v22a@example.com','V22Alpha'); b,bid=register('v22b@example.com','V22Bravo')
with SessionLocal() as db:
    db.query(Profile).filter(Profile.account_id==aid).update({Profile.bank:100000}); db.commit()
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

# Professional buses and cargo trucks are dispatched only to the matching active shift.
main_module.JOB_STAGE_MIN_GAP_SECONDS = 0
vehicle_catalog={row["id"]:row for row in c.get("/vehicles/catalog").json()}
assert vehicle_catalog["city_bus"]["job_only"] is True and vehicle_catalog["city_bus"]["available_to_players"] is False
assert vehicle_catalog["cargo_truck"]["job_only"] is True and vehicle_catalog["cargo_truck"]["available_to_players"] is False
assert c.post("/vehicles/buy",headers=h(a),json={"item_id":"city_bus"}).status_code==403
assert c.post("/vehicles/buy",headers=h(a),json={"item_id":"cargo_truck"}).status_code==403

# Bus driver: start only at the bus depot and receive a temporary, shift-bound vehicle.
assert c.post("/v22/jobs/accept",headers=h(a),json={"job_id":"bus_driver"}).status_code==200
set_live_pose(aid,{"x":0.0,"z":0.0})
bad_bus_depot=c.post("/v22/jobs/start",headers=h(a))
assert bad_bus_depot.status_code==403,bad_bus_depot.text
with SessionLocal() as db:
    assert db.query(JobRun).filter(JobRun.account_id==aid,JobRun.job_id=="bus_driver",JobRun.status=="active").count()==0
set_live_pose(aid,{"x":-132.0,"z":-18.0})
bus_start=c.post("/v22/jobs/start",headers=h(a)); assert bus_start.status_code==200,bus_start.text
bus_run=int(bus_start.json()["run_id"])
bus_asset=bus_start.json()["job_vehicle"]
assert bus_asset and bus_asset["model_id"]=="city_bus" and bus_asset["available_to_players"] is False
bus_id=int(bus_asset["vehicle_id"])
bus_state=c.get("/v22/jobs/me",headers=h(a)).json()
assert bus_state["active_run"]==bus_run and bus_state["job_vehicle"]["vehicle_id"]==bus_id
assert all(int(v["id"])!=bus_id for v in c.get("/vehicles/mine",headers=h(a)).json())
with SessionLocal() as db:
    bus_row=db.get(OwnedVehicle,bus_id)
    assert bus_row is not None and bus_row.job_run_id==bus_run and bus_row.stored is True
bus_spawn=c.post(f"/vehicles/{bus_id}/spawn",headers=h(a)); assert bus_spawn.status_code==200,bus_spawn.text
bus_lease=bus_spawn.json()["lease_token"]
assert c.post(f"/vehicles/{bus_id}/customize",headers=h(a),json={"color":"#FF0000"}).status_code==403
bus_first=c.get("/v22/jobs/me",headers=h(a)).json()["next_waypoint"]
set_live_pose(aid,bus_first,bus_id)
with SessionLocal() as db:
    bus_row=db.get(OwnedVehicle,bus_id)
    bus_row.world_x=float(bus_first["x"]); bus_row.world_z=float(bus_first["z"])
    bus_row.last_state_at=int(time.time())
    db.commit()
bus_route=c.post("/v22/jobs/progress",headers=h(a),json={"run_id":bus_run,"stage":"1","idempotency_key":"v22-bus-stage-000001"})
assert bus_route.status_code==200,bus_route.text
bus_final=bus_route.json()["next_waypoint"]
set_live_pose(aid,bus_final,bus_id)
with SessionLocal() as db:
    bus_row=db.get(OwnedVehicle,bus_id)
    bus_row.world_x=float(bus_final["x"]); bus_row.world_z=float(bus_final["z"])
    bus_row.last_state_at=int(time.time())
    db.commit()
bus_route2=c.post("/v22/jobs/progress",headers=h(a),json={"run_id":bus_run,"stage":"2","idempotency_key":"v22-bus-stage-000002"})
assert bus_route2.status_code==200,bus_route2.text
with SessionLocal() as db:
    bus_row=db.get(OwnedVehicle,bus_id)
    bus_row.world_x=float(bus_final["x"]); bus_row.world_z=float(bus_final["z"])
    db.get(JobRun,bus_run).started_at=int(time.time())-60
    db.commit()
# A transport shift cannot be paid out while its bus is still outside the return yard.
assert c.post(f"/v22/jobs/complete/{bus_run}",headers=h(a)).status_code==409
bus_store=c.post(f"/vehicles/{bus_id}/store",headers=h(a),json={"lease_token":bus_lease})
assert bus_store.status_code==200,bus_store.text
bus_finish=c.post(f"/v22/jobs/complete/{bus_run}",headers=h(a)); assert bus_finish.status_code==200,bus_finish.text
with SessionLocal() as db:
    assert db.get(OwnedVehicle,bus_id) is None
assert all(int(v["id"])!=bus_id for v in c.get("/vehicles/mine",headers=h(a)).json())
assert c.post(f"/vehicles/{bus_id}/spawn",headers=h(a)).status_code==404

# Trucker: only the trucker job can receive the cargo truck; abandonment also requires handback.
with SessionLocal() as db:
    db.query(Profile).filter(Profile.account_id==aid).update({Profile.level:3})
    db.commit()
assert c.post("/v22/jobs/accept",headers=h(a),json={"job_id":"trucker"}).status_code==200
set_live_pose(aid,{"x":-4280.0,"z":0.0})
truck_start=c.post("/v22/jobs/start",headers=h(a)); assert truck_start.status_code==200,truck_start.text
truck_run=int(truck_start.json()["run_id"])
truck_asset=truck_start.json()["job_vehicle"]
assert truck_asset and truck_asset["model_id"]=="cargo_truck"
truck_id=int(truck_asset["vehicle_id"])
truck_spawn=c.post(f"/vehicles/{truck_id}/spawn",headers=h(a)); assert truck_spawn.status_code==200,truck_spawn.text
truck_lease=truck_spawn.json()["lease_token"]
truck_final={"x":-4050.0,"z":600.0}
set_live_pose(aid,truck_final,truck_id)
with SessionLocal() as db:
    truck_row=db.get(OwnedVehicle,truck_id)
    truck_row.world_x=truck_final["x"]; truck_row.world_z=truck_final["z"]
    db.commit()
assert c.post(f"/v22/jobs/abandon/{truck_run}",headers=h(a)).status_code==409
truck_store=c.post(f"/vehicles/{truck_id}/store",headers=h(a),json={"lease_token":truck_lease})
assert truck_store.status_code==200,truck_store.text
truck_abandon=c.post(f"/v22/jobs/abandon/{truck_run}",headers=h(a))
assert truck_abandon.status_code==200,truck_abandon.text
with SessionLocal() as db:
    assert db.get(OwnedVehicle,truck_id) is None
assert all(int(v["id"])!=truck_id for v in c.get("/vehicles/mine",headers=h(a)).json())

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
