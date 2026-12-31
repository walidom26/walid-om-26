"""V39 service workflows: run with python -m pytest backend/tests/test_services_v39.py"""
import os, tempfile
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v39.db")
os.environ["JWT_SECRET"] = "test-only-secret-not-for-production-000000000000"
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, Account, Profile, FactionMembership, OwnedVehicle, SessionLocal

client = TestClient(app)
def register(email, name):
    r=client.post('/auth/register',json={"email":email,"password":"StrongPass!123","display_name":name})
    assert r.status_code==200,r.text
    return {"Authorization":"Bearer "+r.json()['access_token']}

def test_mechanic_and_taxi_persist_and_settle():
    customer=register('customer-v39@test.invalid','Customer')
    mechanic=register('mechanic-v39@test.invalid','Mechanic')
    driver=register('driver-v39@test.invalid','Driver')
    with SessionLocal() as db:
        customer_id=db.scalar(select(Account).where(Account.email=='customer-v39@test.invalid')).id
        mechanic_id=db.scalar(select(Account).where(Account.email=='mechanic-v39@test.invalid')).id
        driver_id=db.scalar(select(Account).where(Account.email=='driver-v39@test.invalid')).id
        db.add(FactionMembership(account_id=mechanic_id,faction_id='mechanic',rank=2,on_duty=True))
        customer_profile=db.get(Profile,customer_id);customer_profile.cash=10000
        driver_profile=db.get(Profile,driver_id);driver_profile.cash=100
        vehicle=OwnedVehicle(owner_account_id=customer_id,model_id='compact_sedan',display_name='Test Sedan',plate='V39TEST',health=500,fuel=50,odometer=0,stored=False,locked=False,world_x=5,world_y=0,world_z=5)
        db.add(vehicle);db.commit();vehicle_id=vehicle.id
    # A tow must reference a vehicle owned by the caller; never charge for a no-op tow.
    tow_without_vehicle=client.post('/v39/mechanic/orders',headers=customer,json={"x":5,"z":5,"kind":"tow"})
    assert tow_without_vehicle.status_code==400,tow_without_vehicle.text
    order=client.post('/v39/mechanic/orders',headers=customer,json={"x":5,"z":5,"vehicle_id":vehicle_id,"kind":"repair"})
    assert order.status_code==200,order.text
    oid=order.json()['id']
    assert client.post(f'/v39/mechanic/orders/{oid}/accept',headers=mechanic).status_code==200
    # A civilian cannot complete work even with a valid order id.
    assert client.post(f'/v39/mechanic/orders/{oid}/complete',headers=customer,json={"x":5,"z":5}).status_code==403
    assert client.post(f'/v39/mechanic/orders/{oid}/complete',headers=mechanic,json={"x":100,"z":100}).status_code==400
    completed=client.post(f'/v39/mechanic/orders/{oid}/complete',headers=mechanic,json={"x":5,"z":5})
    assert completed.status_code==200,completed.text
    assert completed.json()['total']==500 and completed.json()['vehicle_health']==1000
    assert client.post('/v39/taxi/driver/register',headers=driver).status_code==200
    ride=client.post('/v39/taxi/rides',headers=customer,json={"x":0,"z":0,"dest_x":100,"dest_z":0})
    assert ride.status_code==200,ride.text
    rid=ride.json()['id']
    assert client.post(f'/v39/taxi/rides/{rid}/accept',headers=driver).status_code==200
    assert client.post(f'/v39/taxi/rides/{rid}/start',headers=driver,json={"x":0,"z":0}).status_code==200
    assert client.post(f'/v39/taxi/rides/{rid}/meter',headers=driver,json={"x":10,"z":0}).json()['distance']==10
    settled=client.post(f'/v39/taxi/rides/{rid}/complete',headers=driver,json={"x":20,"z":0})
    assert settled.status_code==200 and settled.json()['fare']==180,settled.text
    assert client.post(f'/v39/taxi/rides/{rid}/rate',headers=customer,json={"rating":5}).status_code==200
    assert client.post(f'/v39/taxi/rides/{rid}/rate',headers=customer,json={"rating":5}).status_code==409
    with SessionLocal() as db:
        assert db.get(OwnedVehicle,vehicle_id).health==1000
        assert db.get(Profile,customer_id).cash==10000-500-180
        assert db.get(Profile,driver_id).cash==280
    print('PASS: V39 mechanic permissions, repair and wallet ledger; taxi matching, metering, settlement and one-time rating')


def test_mechanic_orders_and_taxi_rides_are_server_scoped():
    customer=register("customer-isolation-v39@test.invalid","Local Customer")
    remote_worker=register("remote-worker-v39@test.invalid","Remote Worker")
    with SessionLocal() as db:
        customer_id=db.scalar(select(Account).where(Account.email=="customer-isolation-v39@test.invalid")).id
        remote_id=db.scalar(select(Account).where(Account.email=="remote-worker-v39@test.invalid")).id
        db.get(Account,remote_id).server_id="isolated-server"
        db.add(FactionMembership(account_id=remote_id,faction_id="mechanic",rank=2,on_duty=True))
        db.commit()
    remote_driver=client.post("/v39/taxi/driver/register",headers=remote_worker)
    assert remote_driver.status_code==200,remote_driver.text
    with SessionLocal() as db:
        vehicle=OwnedVehicle(owner_account_id=customer_id,model_id="compact_sedan",
            display_name="Isolation Sedan",plate="V39ISO",health=600,fuel=60,
            odometer=0,stored=False,locked=False,world_x=8,world_y=0,world_z=8)
        db.add(vehicle)
        db.get(Profile,customer_id).cash=5000
        db.commit()
        vehicle_id=vehicle.id
    order=client.post("/v39/mechanic/orders",headers=customer,json={
        "x":8,"z":8,"vehicle_id":vehicle_id,"kind":"repair"})
    assert order.status_code==200,order.text
    order_id=order.json()["id"]
    assert client.get("/v39/mechanic/orders",headers=remote_worker).json()["orders"]==[]
    assert client.post(f"/v39/mechanic/orders/{order_id}/accept",headers=remote_worker).status_code==409
    ride=client.post("/v39/taxi/rides",headers=customer,json={
        "x":0,"z":0,"dest_x":90,"dest_z":0})
    assert ride.status_code==200,ride.text
    ride_id=ride.json()["id"]
    assert client.get("/v39/taxi/rides",headers=remote_worker).json()["rides"]==[]
    assert client.post(f"/v39/taxi/rides/{ride_id}/accept",headers=remote_worker).status_code==409
