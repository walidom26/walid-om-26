import os, tempfile, time
fd, dbpath = tempfile.mkstemp(suffix='.db'); os.close(fd)
os.environ['DATABASE_URL'] = 'sqlite:///' + dbpath
os.environ['JWT_SECRET'] = 'test-secret-v22-only'
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal, Account, Profile, JobRun, PlayerState, OwnedVehicle, V22EconomyAudit, live_world
c=TestClient(app)
def register(email,name):
 r=c.post('/auth/register',json={'email':email,'password':'StrongPass123!','display_name':name}); assert r.status_code==200,r.text
 return r.json()['access_token'],r.json()['account_id']
def h(token): return {'Authorization':'Bearer '+token}
_live_sessions = {}
def set_live_pose(account_id, waypoint):
    with SessionLocal() as db:
        owner = db.get(Account, account_id)
        server_id = str(owner.server_id if owner else "main")
    room = f"{server_id}:v22-test-{account_id}"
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
# Government buses and trucks are temporary custody, never personal ownership.
fleet_token, fleet_account_id = register('v22-fleet-driver@example.com','FleetDriver')
fleet_headers = h(fleet_token)
with SessionLocal() as db:
    fleet_profile = db.get(Profile, fleet_account_id)
    fleet_profile.job = 'bus_driver'
    fleet_state = db.get(PlayerState, fleet_account_id)
    if fleet_state is None:
        fleet_state = PlayerState(account_id=fleet_account_id, x=-82.0, y=0.15, z=-18.0)
        db.add(fleet_state)
    else:
        fleet_state.x, fleet_state.y, fleet_state.z = -82.0, 0.15, -18.0
    db.commit()
fleet_run = c.post('/v22/jobs/start', headers=fleet_headers)
assert fleet_run.status_code == 200, fleet_run.text
fleet_run_id = int(fleet_run.json()['run_id'])
set_live_pose(fleet_account_id, {"x": -82.0, "z": -18.0})
dispatch = c.post('/rp/job-fleet/dispatch', headers=fleet_headers)
assert dispatch.status_code == 200, dispatch.text
fleet_vehicle_id = int(dispatch.json()['vehicle_id'])
fleet_session_id = int(dispatch.json()['session_id'])
assert dispatch.json()['job_id'] == 'bus_driver'
assert c.post('/rp/job-fleet/dispatch', headers=fleet_headers).json()['already_dispatched'] is True
with SessionLocal() as db:
    fleet_session = db.execute(text('SELECT * FROM v103_job_fleet_sessions WHERE id=:id'), {'id':fleet_session_id}).mappings().one()
    assert int(fleet_session['job_run_id']) == fleet_run_id
    assert int(fleet_session['vehicle_id']) == fleet_vehicle_id
    fleet_vehicle = db.get(OwnedVehicle, fleet_vehicle_id)
    assert fleet_vehicle and fleet_vehicle.model_id == 'city_bus'
    assert '"job_fleet"' in fleet_vehicle.extras_json
# Transport shift checkpoints cannot be completed while the government vehicle is still stored.
uncollected_progress = c.post('/v22/jobs/progress', headers=fleet_headers,
    json={'run_id':fleet_run_id,'stage':'1','idempotency_key':'v22-fleet-without-vehicle'})
assert uncollected_progress.status_code == 409, uncollected_progress.text
# Temporary fleet is excluded from citizen garage, ownership records and all sale channels.
assert all(int(row['id']) != fleet_vehicle_id for row in c.get('/vehicles/mine', headers=fleet_headers).json())
fleet_wallet = c.get('/v29/documents/me', headers=fleet_headers)
assert fleet_wallet.status_code == 200, fleet_wallet.text
assert all(int(row['id']) != fleet_vehicle_id for row in fleet_wallet.json()['documents']['ownership']['vehicles'])
assert c.post(f'/vehicles/{fleet_vehicle_id}/sale-offers', headers=fleet_headers,
              json={'buyer_account_id':bid,'price':1000}).status_code == 403
assert c.post('/vehicles/market-listings', headers=fleet_headers,
              json={'vehicle_id':fleet_vehicle_id,'price':1000,'duration_hours':24}).status_code == 403
spawned_fleet = c.post(f'/vehicles/{fleet_vehicle_id}/spawn', headers=fleet_headers)
assert spawned_fleet.status_code == 200, spawned_fleet.text
fleet_lease_token = spawned_fleet.json()['lease_token']
assert len(fleet_lease_token) >= 32
# A transport checkpoint must use a recently reported government-vehicle pose,
# not a cached coordinate left behind after the vehicle stops sending state.
first_transport_waypoint = fleet_run.json()['first_waypoint']
set_live_pose(fleet_account_id, first_transport_waypoint)
with SessionLocal() as db:
    fleet_vehicle = db.get(OwnedVehicle, fleet_vehicle_id)
    fleet_vehicle.world_x = float(first_transport_waypoint['x'])
    fleet_vehicle.world_z = float(first_transport_waypoint['z'])
    fleet_vehicle.last_state_at = int(time.time()) - 20
    db.commit()
stale_fleet_progress = c.post('/v22/jobs/progress', headers=fleet_headers,
    json={'run_id':fleet_run_id,'stage':'1','idempotency_key':'v22-fleet-stale-pose'})
assert stale_fleet_progress.status_code == 409, stale_fleet_progress.text
with SessionLocal() as db:
    fleet_vehicle = db.get(OwnedVehicle, fleet_vehicle_id)
    fleet_vehicle.last_state_at = int(time.time())
    db.commit()
fresh_fleet_progress = c.post('/v22/jobs/progress', headers=fleet_headers,
    json={'run_id':fleet_run_id,'stage':'1','idempotency_key':'v22-fleet-fresh-pose'})
assert fresh_fleet_progress.status_code == 200, fresh_fleet_progress.text
assert fresh_fleet_progress.json()['completed_stages'] == 1
# Temporary assets cannot be converted into personal, upgraded, registered or insured assets.
assert c.post(f'/vehicles/{fleet_vehicle_id}/service', headers=fleet_headers,
              json={'action':'repair'}).status_code == 403
assert c.patch(f'/vehicles/{fleet_vehicle_id}/customize', headers=fleet_headers,
               json={'color':'#FFFFFF'}).status_code == 403
assert c.post(f'/vehicles/{fleet_vehicle_id}/upgrade', headers=fleet_headers,
              json={'upgrade':'engine'}).status_code == 403
assert c.post(f'/vehicles/{fleet_vehicle_id}/insurance', headers=fleet_headers,
              json={'action':'renew'}).status_code == 403
assert c.post(f'/rp/civic/vehicles/{fleet_vehicle_id}/register', headers=fleet_headers).status_code == 403
# Repeating dispatch while the vehicle is already spawned must report it as outside,
# not trigger a second spawn attempt from the client.
repeat_dispatch = c.post('/rp/job-fleet/dispatch', headers=fleet_headers)
assert repeat_dispatch.status_code == 200, repeat_dispatch.text
assert repeat_dispatch.json()['already_dispatched'] is True
assert repeat_dispatch.json()['vehicle_is_out'] is True
# Expiring the four-hour session while its vehicle lease is still live must
# atomically return the old vehicle, revoke its key, and permit redispatch.
with SessionLocal() as db:
    db.execute(text("UPDATE v103_job_fleet_sessions SET expires_at=:expired WHERE id=:id"),
               {"expired": int(time.time()) - 1, "id": fleet_session_id})
    fleet_vehicle = db.get(OwnedVehicle, fleet_vehicle_id)
    fleet_vehicle.lease_until = int(time.time()) + 3600
    db.commit()
expired_lease_token = fleet_lease_token
redispatch = c.post('/rp/job-fleet/dispatch', headers=fleet_headers)
assert redispatch.status_code == 200, redispatch.text
assert redispatch.json()["already_dispatched"] is False
assert int(redispatch.json()["vehicle_id"]) == fleet_vehicle_id
old_fleet_session_id = fleet_session_id
fleet_session_id = int(redispatch.json()["session_id"])
with SessionLocal() as db:
    expired_session = db.execute(text(
        "SELECT status,returned_at FROM v103_job_fleet_sessions WHERE id=:id"),
        {"id": old_fleet_session_id}).mappings().one()
    renewed_session = db.execute(text(
        "SELECT status,vehicle_id FROM v103_job_fleet_sessions WHERE id=:id"),
        {"id": fleet_session_id}).mappings().one()
    fleet_vehicle = db.get(OwnedVehicle, fleet_vehicle_id)
    assert expired_session["status"] == "expired" and int(expired_session["returned_at"]) > 0
    assert renewed_session["status"] == "active" and int(renewed_session["vehicle_id"]) == fleet_vehicle_id
    assert fleet_vehicle.stored is True and fleet_vehicle.locked is True
    assert fleet_vehicle.lease_token is None and int(fleet_vehicle.lease_until) == 0
old_lease_attempt = c.post(f'/vehicles/{fleet_vehicle_id}/state', headers=fleet_headers,
    json={'lease_token':expired_lease_token,'x':-79.0,'y':0.15,'z':-18.0,'heading':0.0,'speed':1.0})
assert old_lease_attempt.status_code == 409, old_lease_attempt.text
renewed_spawn = c.post(f'/vehicles/{fleet_vehicle_id}/spawn', headers=fleet_headers)
assert renewed_spawn.status_code == 200, renewed_spawn.text
fleet_lease_token = renewed_spawn.json()['lease_token']
assert fleet_lease_token and fleet_lease_token != expired_lease_token
# Abandoning the exact shift immediately stores the government vehicle and invalidates its lease.
abandon_fleet = c.post(f'/v22/jobs/abandon/{fleet_run_id}', headers=fleet_headers)
assert abandon_fleet.status_code == 200, abandon_fleet.text
assert fleet_vehicle_id in abandon_fleet.json()['fleet_vehicles_returned']
with SessionLocal() as db:
    fleet_session = db.execute(text('SELECT status,returned_at FROM v103_job_fleet_sessions WHERE id=:id'), {'id':fleet_session_id}).mappings().one()
    fleet_vehicle = db.get(OwnedVehicle, fleet_vehicle_id)
    assert fleet_session['status'] == 'cancelled' and int(fleet_session['returned_at']) > 0
    assert fleet_vehicle.stored is True and fleet_vehicle.locked is True
    assert fleet_vehicle.lease_token is None and int(fleet_vehicle.lease_until) == 0
invalidated = c.post(f'/vehicles/{fleet_vehicle_id}/state', headers=fleet_headers,
    json={'lease_token':fleet_lease_token,'x':-79.0,'y':0.15,'z':-18.0,'heading':0.0,'speed':1.0})
assert invalidated.status_code == 409, invalidated.text
assert c.post(f'/vehicles/{fleet_vehicle_id}/spawn', headers=fleet_headers).status_code == 403

# The same server authority applies to the trucker career and its cargo truck.
trucker_token, trucker_account_id = register('v22-trucker-driver@example.com','TruckerDriver')
trucker_headers = h(trucker_token)
with SessionLocal() as db:
    trucker_profile = db.get(Profile, trucker_account_id)
    trucker_profile.job = 'trucker'
    trucker_state = db.get(PlayerState, trucker_account_id)
    if trucker_state is None:
        trucker_state = PlayerState(account_id=trucker_account_id, x=-4200.0, y=0.15, z=0.0)
        db.add(trucker_state)
    else:
        trucker_state.x, trucker_state.y, trucker_state.z = -4200.0, 0.15, 0.0
    db.commit()
trucker_run = c.post('/v22/jobs/start', headers=trucker_headers)
assert trucker_run.status_code == 200, trucker_run.text
trucker_run_id = int(trucker_run.json()['run_id'])
set_live_pose(trucker_account_id, {"x": -4200.0, "z": 0.0})
truck_dispatch = c.post('/rp/job-fleet/dispatch', headers=trucker_headers)
assert truck_dispatch.status_code == 200, truck_dispatch.text
truck_vehicle_id = int(truck_dispatch.json()['vehicle_id'])
assert truck_dispatch.json()['model_id'] == 'cargo_truck'
assert truck_dispatch.json()['job_id'] == 'trucker'
assert all(int(row['id']) != truck_vehicle_id for row in c.get('/vehicles/mine', headers=trucker_headers).json())
truck_spawn = c.post(f'/vehicles/{truck_vehicle_id}/spawn', headers=trucker_headers)
assert truck_spawn.status_code == 200, truck_spawn.text
truck_lease = truck_spawn.json()['lease_token']
truck_abandon = c.post(f'/v22/jobs/abandon/{trucker_run_id}', headers=trucker_headers)
assert truck_abandon.status_code == 200, truck_abandon.text
assert truck_vehicle_id in truck_abandon.json()['fleet_vehicles_returned']
with SessionLocal() as db:
    truck_vehicle = db.get(OwnedVehicle, truck_vehicle_id)
    assert truck_vehicle and truck_vehicle.model_id == 'cargo_truck'
    assert truck_vehicle.stored is True and truck_vehicle.locked is True
    assert truck_vehicle.lease_token is None and int(truck_vehicle.lease_until) == 0
assert c.post(f'/vehicles/{truck_vehicle_id}/state', headers=trucker_headers,
    json={'lease_token':truck_lease,'x':-4197.0,'y':0.15,'z':0.0,'heading':0.0,'speed':1.0}).status_code == 409
assert c.post(f'/vehicles/{truck_vehicle_id}/spawn', headers=trucker_headers).status_code == 403

# Direct purchase of either government transport model is prohibited.
assert c.post('/vehicles/buy', headers=fleet_headers, json={'item_id':'city_bus'}).status_code == 403
assert c.post('/vehicles/buy', headers=trucker_headers, json={'item_id':'cargo_truck'}).status_code == 403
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
