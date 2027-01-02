"""Run with: PYTHONPATH=backend .testvenv/bin/python backend/tests/v19_test.py"""
import os, tempfile, time
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v19.db")
os.environ["JWT_SECRET"] = "test-only-v19-secret-do-not-use-in-production"
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from app.main import app, SessionLocal, Account, Profile, OwnedVehicle, PlayerLicense, FactionMembership, VehicleSaleOffer, UsedVehicleListing
client = TestClient(app)

def register(email: str, display: str):
    response = client.post('/auth/register', json={"email":email,"password":"StrongPass123!","display_name":display})
    assert response.status_code == 200, response.text
    account_id = int(response.json()["account_id"])
    now = int(time.time())
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO v28_license_applications
            (account_id,license_type,status,exam_attempts,exam_score,applied_at,decided_at,expires_at)
            VALUES(:account,'car','active',1,100,:now,:now,:expires)"""),
            {"account":account_id,"now":now,"expires":now + 365 * 86400})
        db.commit()
    return response.json()["access_token"], account_id


def register_without_license(email: str, display: str):
    response = client.post('/auth/register', json={"email": email, "password": "StrongPass123!", "display_name": display})
    assert response.status_code == 200, response.text
    return response.json()["access_token"], int(response.json()["account_id"])


def headers(token: str):
    return {"Authorization":"Bearer " + token}

seller_token, seller_id = register("seller-v19@test.invalid", "SellerV19")
buyer_token, buyer_id = register("buyer-v19@test.invalid", "BuyerV19")
outsider_token, outsider_id = register("outsider-v19@test.invalid", "OutsiderV19")
with SessionLocal() as db:
    for account_id in (seller_id, buyer_id, outsider_id):
        profile = db.scalar(select(Profile).where(Profile.account_id==account_id))
        profile.bank = 500000
    db.commit()

# Catalog contains materially different categories, while official fleet models cannot be bought by civilians.
catalog = client.get('/vehicles/catalog')
assert catalog.status_code == 200 and len(catalog.json()) >= 20
assert {"economy_hatch","sport_coupe","luxury_sedan","offroad_4x4","sport_motorcycle","city_bus","cargo_truck"}.issubset({v["id"] for v in catalog.json()})
assert client.post('/vehicles/buy',headers=headers(seller_token),json={"item_id":"police_sedan"}).status_code == 403
bought=client.post('/vehicles/buy',headers=headers(seller_token),json={"item_id":"compact_sedan"})
assert bought.status_code==200,bought.text
vehicle_id=bought.json()["vehicle_id"]
assert len(client.get('/vehicles/mine',headers=headers(seller_token)).json())==1
assert client.patch(f'/vehicles/{vehicle_id}/garage?stored=false',headers=headers(seller_token)).status_code==409
assert client.patch(f'/vehicles/{vehicle_id}/garage?stored=true',headers=headers(seller_token)).status_code==409
assert client.post(f'/vehicles/{vehicle_id}/spawn',headers=headers(outsider_token)).status_code==404

# Server issues a unique drive token and rejects a duplicate spawn or forged movement token.
spawn=client.post(f'/vehicles/{vehicle_id}/spawn',headers=headers(seller_token))
assert spawn.status_code==200,spawn.text
lease=spawn.json()["lease_token"]
position=spawn.json()["vehicle"]["position"]
assert len(lease)==48 and spawn.json()["vehicle"]["stored"] is False
assert client.patch(f'/vehicles/{vehicle_id}/garage?stored=false',headers=headers(seller_token)).status_code==409
assert client.patch(f'/vehicles/{vehicle_id}/garage?stored=true',headers=headers(seller_token)).status_code==409
with SessionLocal() as db:
    leased_vehicle = db.get(OwnedVehicle, vehicle_id)
    assert leased_vehicle is not None and leased_vehicle.stored is False
    assert leased_vehicle.lease_token == lease and leased_vehicle.lease_until > int(time.time())
assert client.post(f'/vehicles/{vehicle_id}/spawn',headers=headers(seller_token)).status_code==409
assert client.post(f'/vehicles/{vehicle_id}/state',headers=headers(seller_token),json={"lease_token":"x"*48,"x":position["x"],"y":position["y"],"z":position["z"],"heading":0,"speed":0}).status_code==409

# A plausible short movement persists location, odometer and fuel on the server; teleport and client condition injection are rejected.
state=client.post(f'/vehicles/{vehicle_id}/state',headers=headers(seller_token),json={"lease_token":lease,"x":position["x"]+8,"y":position["y"],"z":position["z"],"heading":0.2,"speed":10})
assert state.status_code==200,state.text
assert state.json()["odometer"]>0 and state.json()["fuel"]<100
damage=client.post(f'/vehicles/{vehicle_id}/damage',headers=headers(seller_token),json={"lease_token":lease,"damage":3,"impact_speed":10})
assert damage.status_code==200 and damage.json()["health"]==970,damage.text
assert client.post(f'/vehicles/{vehicle_id}/damage',headers=headers(seller_token),json={"lease_token":lease,"damage":3,"impact_speed":90}).status_code==400
teleport=client.post(f'/vehicles/{vehicle_id}/state',headers=headers(seller_token),json={"lease_token":lease,"x":9000,"y":0,"z":9000,"heading":0,"speed":10,"health":1,"fuel":0})
assert teleport.status_code==409,teleport.text

# Store, upgrade, custom color/wheels/plate/extras and insurance are persisted and charged server-side.
stored=client.post(f'/vehicles/{vehicle_id}/store',headers=headers(seller_token),json={"lease_token":lease})
assert stored.status_code==200 and stored.json()["vehicle"]["locked"] is True
custom=client.patch(f'/vehicles/{vehicle_id}/customize',headers=headers(seller_token),json={"color":"#12ABEF","wheel_style":"sport","plate":"WISE-19","extras":["roof_rack"]})
assert custom.status_code==200,custom.text
assert custom.json()["vehicle"]["color"]=="#12ABEF" and custom.json()["vehicle"]["plate"]=="WISE-19"
upgrade=client.post(f'/vehicles/{vehicle_id}/upgrade',headers=headers(seller_token),json={"upgrade":"engine"})
assert upgrade.status_code==200 and upgrade.json()["level"]==1
insurance=client.post(f'/vehicles/{vehicle_id}/insurance',headers=headers(seller_token),json={"action":"renew"})
assert insurance.status_code==200 and insurance.json()["insurance_until"]>0
with SessionLocal() as db:
    vehicle=db.get(OwnedVehicle,vehicle_id)
    vehicle.health=500
    db.commit()
claim=client.post(f'/vehicles/{vehicle_id}/insurance',headers=headers(seller_token),json={"action":"claim"})
assert claim.status_code==200 and claim.json()["health"]==1000 and claim.json()["stored"] is True

# Faction garage is limited to approved members on duty, and each member gets one active time-limited fleet lease.
assert client.get('/factions/garage',headers=headers(outsider_token)).status_code==403
with SessionLocal() as db:
    db.add(FactionMembership(account_id=seller_id,faction_id="police",rank=2,on_duty=True))
    db.commit()
fleet=client.get('/factions/garage',headers=headers(seller_token))
assert fleet.status_code==200 and "police_sedan" in [v["id"] for v in fleet.json()["vehicles"]]
assert client.post('/factions/garage/dispatch',headers=headers(seller_token),json={"model_id":"army_suv"}).status_code==403
lease_response=client.post('/factions/garage/dispatch',headers=headers(seller_token),json={"model_id":"police_sedan"})
assert lease_response.status_code==200,lease_response.text
assert client.post('/factions/garage/dispatch',headers=headers(seller_token),json={"model_id":"police_suv"}).status_code==409
assert client.post('/factions/garage/return',headers=headers(seller_token),json={"lease_token":lease_response.json()["lease_token"]}).status_code==200

# A pending sale offer is not a transfer: both the exact seller and buyer must confirm before escrowed settlement.
with SessionLocal() as db:
    db.get(Account,buyer_id).server_id="closed-2"
    db.commit()
assert client.post(f'/vehicles/{vehicle_id}/sale-offers',headers=headers(seller_token),json={"buyer_account_id":buyer_id,"price":45000}).status_code==400
with SessionLocal() as db:
    db.get(Account,buyer_id).server_id="main"
    db.commit()
offer_response=client.post(f'/vehicles/{vehicle_id}/sale-offers',headers=headers(seller_token),json={"buyer_account_id":buyer_id,"price":45000})
assert offer_response.status_code==200,offer_response.text
offer_id=offer_response.json()["offer_id"]
assert client.post(f'/vehicles/sale-offers/{offer_id}/confirm',headers=headers(outsider_token)).status_code==403
buyer_confirm=client.post(f'/vehicles/sale-offers/{offer_id}/confirm',headers=headers(buyer_token))
assert buyer_confirm.status_code==200 and buyer_confirm.json()["status"]=="pending"
with SessionLocal() as db:
    current=db.get(OwnedVehicle,vehicle_id)
    assert current.owner_account_id==seller_id
    db.get(Account,buyer_id).server_id="closed-2"
    db.commit()
assert client.post(f'/vehicles/sale-offers/{offer_id}/confirm',headers=headers(seller_token)).status_code==409
with SessionLocal() as db:
    db.get(Account,buyer_id).server_id="main"
    db.commit()
seller_confirm=client.post(f'/vehicles/sale-offers/{offer_id}/confirm',headers=headers(seller_token))
assert seller_confirm.status_code==200 and seller_confirm.json()["status"]=="completed" and seller_confirm.json()["owner_account_id"]==buyer_id
assert client.get('/vehicles/mine',headers=headers(seller_token)).json()==[]
new_owner=client.get('/vehicles/mine',headers=headers(buyer_token)).json()
assert len(new_owner)==1 and new_owner[0]["id"]==vehicle_id and new_owner[0]["locked"] is True
assert client.post(f'/vehicles/{vehicle_id}/spawn',headers=headers(seller_token)).status_code==404
buyer_spawn=client.post(f'/vehicles/{vehicle_id}/spawn',headers=headers(buyer_token))
assert buyer_spawn.status_code==200
assert client.post(f'/vehicles/{vehicle_id}/store',headers=headers(buyer_token),json={"lease_token":buyer_spawn.json()["lease_token"]}).status_code==200
auction=client.post('/auction/listings',headers=headers(buyer_token),json={"item_type":"vehicle","item_id":vehicle_id,"title":"V19 test car","start_price":30000,"buy_now_price":50000,"duration_hours":24})
assert auction.status_code==200,auction.text
auction_id=auction.json()["listing_id"]
assert client.post(f'/vehicles/{vehicle_id}/spawn',headers=headers(buyer_token)).status_code==409
assert client.post(f'/vehicles/{vehicle_id}/sale-offers',headers=headers(buyer_token),json={"buyer_account_id":seller_id,"price":30000}).status_code==409
assert client.post('/auction/listings',headers=headers(seller_token),json={"item_type":"vehicle","item_id":vehicle_id,"title":"forged seller listing","start_price":1000}).status_code==404
auction_buy=client.post(f'/auction/listings/{auction_id}/buy-now',headers=headers(outsider_token))
assert auction_buy.status_code==200,auction_buy.text
with SessionLocal() as db:
    current=db.get(OwnedVehicle,vehicle_id)
    assert current.owner_account_id==outsider_id and current.stored is True and current.lease_token is None

# Public used-car market: publish, browse/filter, cancel, relist, buy exactly once.
second_buy=client.post('/vehicles/buy',headers=headers(seller_token),json={"item_id":"compact_sedan"})
assert second_buy.status_code==200,second_buy.text
market_vehicle_id=second_buy.json()["vehicle_id"]
assert client.post('/vehicles/market-listings',headers=headers(seller_token),json={"vehicle_id":market_vehicle_id,"price":0,"duration_hours":72}).status_code==422
assert client.post('/vehicles/market-listings',headers=headers(seller_token),json={"vehicle_id":market_vehicle_id,"price":62000,"duration_hours":200}).status_code==422
listing_response=client.post('/vehicles/market-listings',headers=headers(seller_token),json={"vehicle_id":market_vehicle_id,"price":62000,"duration_hours":72})
assert listing_response.status_code==200,listing_response.text
market_listing_id=listing_response.json()["listing_id"]
public_list=client.get('/vehicles/market-listings',headers=headers(buyer_token))
assert public_list.status_code==200 and any(row["id"]==market_listing_id and row["seller_name"]=="SellerV19" and "seller_id" not in row for row in public_list.json())
filtered=client.get('/vehicles/market-listings?min_price=60000&max_price=65000&model_id=compact_sedan',headers=headers(buyer_token))
assert filtered.status_code==200 and len(filtered.json())==1 and filtered.json()[0]["vehicle_id"]==market_vehicle_id
with SessionLocal() as db:
    db.get(Account,buyer_id).server_id="closed-2"
    db.commit()
assert client.get('/vehicles/market-listings',headers=headers(buyer_token)).json()==[]
assert client.post(f'/vehicles/market-listings/{market_listing_id}/buy',headers=headers(buyer_token)).status_code==409
with SessionLocal() as db:
    db.get(Account,buyer_id).server_id="main"
    db.commit()
assert client.post(f'/vehicles/{market_vehicle_id}/sale-offers',headers=headers(seller_token),json={"buyer_account_id":buyer_id,"price":60000}).status_code==409
assert client.post('/auction/listings',headers=headers(seller_token),json={"item_type":"vehicle","item_id":market_vehicle_id,"title":"duplicate listing","start_price":1000}).status_code==409
assert client.post(f'/vehicles/market-listings/{market_listing_id}/cancel',headers=headers(outsider_token)).status_code==404
assert client.post(f'/vehicles/{market_vehicle_id}/spawn',headers=headers(seller_token)).status_code==409
assert client.post(f'/vehicles/market-listings/{market_listing_id}/buy',headers=headers(seller_token)).status_code==400
cancelled=client.post(f'/vehicles/market-listings/{market_listing_id}/cancel',headers=headers(seller_token))
assert cancelled.status_code==200 and cancelled.json()["status"]=="cancelled"
assert client.get('/vehicles/market-listings',headers=headers(buyer_token)).json()==[]
expired=client.post('/vehicles/market-listings',headers=headers(seller_token),json={"vehicle_id":market_vehicle_id,"price":61000,"duration_hours":1})
assert expired.status_code==200,expired.text
with SessionLocal() as db:
    expired_row=db.get(UsedVehicleListing,expired.json()["listing_id"])
    expired_row.expires_at=int(__import__("time").time())-1
    db.commit()
assert all(row["id"]!=expired.json()["listing_id"] for row in client.get('/vehicles/market-listings',headers=headers(buyer_token)).json())
assert client.post(f'/vehicles/market-listings/{expired.json()["listing_id"]}/buy',headers=headers(outsider_token)).status_code==404
relisted=client.post('/vehicles/market-listings',headers=headers(seller_token),json={"vehicle_id":market_vehicle_id,"price":62000,"duration_hours":72})
assert relisted.status_code==200,relisted.text
relisted_id=relisted.json()["listing_id"]
with SessionLocal() as db:
    poor_buyer=db.scalar(select(Profile).where(Profile.account_id==outsider_id))
    poor_buyer.bank=0
    db.commit()
assert client.post(f'/vehicles/market-listings/{relisted_id}/buy',headers=headers(outsider_token)).status_code==400
with SessionLocal() as db:
    funded_buyer=db.scalar(select(Profile).where(Profile.account_id==outsider_id))
    funded_buyer.bank=500000
    db.commit()
market_purchase=client.post(f'/vehicles/market-listings/{relisted_id}/buy',headers=headers(outsider_token))
assert market_purchase.status_code==200,market_purchase.text
assert market_purchase.json()["status"]=="sold" and market_purchase.json()["owner_account_id"]==outsider_id
assert client.post(f'/vehicles/market-listings/{relisted_id}/buy',headers=headers(buyer_token)).status_code==404
assert client.post(f'/vehicles/{market_vehicle_id}/spawn',headers=headers(seller_token)).status_code==404
assert len([v for v in client.get('/vehicles/mine',headers=headers(outsider_token)).json() if v["id"]==market_vehicle_id])==1

# Civilian car leases and ongoing movement require an active car licence;
# motorcycles are exempt, and training cars are allowed only through active school sessions.
unlicensed_token, unlicensed_id = register_without_license(
    "unlicensed-v19@test.invalid", "UnlicensedV19"
)
with SessionLocal() as db:
    unlicensed_profile = db.get(Profile, unlicensed_id)
    unlicensed_profile.bank = 500000
    db.commit()

unlicensed_headers = headers(unlicensed_token)
car_purchase = client.post('/vehicles/buy', headers=unlicensed_headers, json={"item_id": "compact_sedan"})
assert car_purchase.status_code == 200, car_purchase.text
unlicensed_car_id = int(car_purchase.json()["vehicle_id"])
# A legacy administrative approval is not a substitute for the practical school route.
with SessionLocal() as db:
    db.add(PlayerLicense(account_id=unlicensed_id, license_type="car", status="approved"))
    db.commit()
car_without_license = client.post(f'/vehicles/{unlicensed_car_id}/spawn', headers=unlicensed_headers)
assert car_without_license.status_code == 403, car_without_license.text

motorcycle_purchase = client.post('/vehicles/buy', headers=unlicensed_headers, json={"item_id": "sport_motorcycle"})
assert motorcycle_purchase.status_code == 200, motorcycle_purchase.text
motorcycle_id = int(motorcycle_purchase.json()["vehicle_id"])
motorcycle_spawn = client.post(f'/vehicles/{motorcycle_id}/spawn', headers=unlicensed_headers)
assert motorcycle_spawn.status_code == 200, motorcycle_spawn.text
motorcycle_lease = motorcycle_spawn.json()["lease_token"]
motorcycle_position = motorcycle_spawn.json()["vehicle"]["position"]
motorcycle_state = client.post(
    f'/vehicles/{motorcycle_id}/state',
    headers=unlicensed_headers,
    json={"lease_token": motorcycle_lease, "x": motorcycle_position["x"] + 2.0,
          "y": motorcycle_position["y"], "z": motorcycle_position["z"],
          "heading": 0.0, "speed": 5.0},
)
assert motorcycle_state.status_code == 200, motorcycle_state.text

now = int(time.time())
with SessionLocal() as db:
    db.execute(text("""INSERT INTO v28_license_applications
        (account_id,license_type,status,exam_attempts,exam_score,applied_at,decided_at,expires_at)
        VALUES(:account,'car','active',1,100,:now,:now,:expires)"""),
        {"account": unlicensed_id, "now": now, "expires": now + 365 * 86400})
    db.commit()

licensed_car_spawn = client.post(f'/vehicles/{unlicensed_car_id}/spawn', headers=unlicensed_headers)
assert licensed_car_spawn.status_code == 200, licensed_car_spawn.text
car_lease = licensed_car_spawn.json()["lease_token"]
car_position = licensed_car_spawn.json()["vehicle"]["position"]
with SessionLocal() as db:
    # Simulate one elapsed server second; client claims zero speed while moving 30 m.
    leased = db.get(OwnedVehicle, unlicensed_car_id)
    leased.last_state_at = int(time.time()) - 1
    db.commit()
measured_state = client.post(
    f'/vehicles/{unlicensed_car_id}/state',
    headers=unlicensed_headers,
    json={"lease_token": car_lease, "x": car_position["x"] + 30.0,
          "y": car_position["y"], "z": car_position["z"],
          "heading": 0.0, "speed": 0.0},
)
assert measured_state.status_code == 200, measured_state.text
with SessionLocal() as db:
    measured = db.get(OwnedVehicle, unlicensed_car_id)
    assert measured.last_reported_speed >= 10.0, measured.last_reported_speed
car_position = measured_state.json()["position"]
with SessionLocal() as db:
    db.execute(text("""UPDATE v28_license_applications
        SET expires_at=:expired WHERE account_id=:account AND license_type='car'"""),
        {"account": unlicensed_id, "expired": int(time.time()) - 1})
    db.commit()
expired_car_state = client.post(
    f'/vehicles/{unlicensed_car_id}/state',
    headers=unlicensed_headers,
    json={"lease_token": car_lease, "x": car_position["x"],
          "y": car_position["y"], "z": car_position["z"],
          "heading": 0.0, "speed": 0.0},
)
assert expired_car_state.status_code == 403, expired_car_state.text

print('PASS V19: catalog, faction-only restriction, purchase, owner isolation, lease/movement validation, fuel/odometer/collision damage, service/customization/insurance, faction duty leases, dual-confirm sale, locked vehicle auction, buy-now transfer and public used-car market')
print('PASS V103 licensing: civilian cars require a current car licence for spawn and movement; motorcycles remain exempt; expiry revokes driving authority.')
_tmp.cleanup()
