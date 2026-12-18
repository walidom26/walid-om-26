"""V85 gang property title, treasury acquisition and legacy-route isolation tests."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v85_gang_property.db")
os.environ["JWT_SECRET"] = "test-only-v85-gang-property-secret"

from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from app.main import app, SessionLocal, Profile, engine
import app.main as main_module

main_module._AUTH_WINDOWS["/auth/register"] = (100, 3600)
client = TestClient(app)
_case = 0


def register(email, name):
    response = client.post("/auth/register", json={
        "email":email,"password":"StrongPass!123","display_name":name
    })
    assert response.status_code == 200, response.text
    return int(response.json()["account_id"]), {
        "Authorization":"Bearer " + response.json()["access_token"]
    }


def setup(treasury=300000, clean=True):
    global _case
    _case += 1
    if clean:
        with SessionLocal() as db:
            tables=set(inspect(engine).get_table_names())
            for table in ("property_access","property_furniture","v22_property_doors",
                "v85_gang_property_events","v85_gang_property_titles",
                "v85_property_catalog_claims","owned_properties"):
                if table in tables:
                    db.execute(text(f"DELETE FROM {table}"))
            db.commit()
    leader_id, leader = register(f"v85-leader-{_case}@test.invalid","V85 Leader")
    created = client.post("/v24/gangs",headers=leader,json={
        "name":f"V85 Property Gang {_case}","tag":f"P{_case:03d}"
    })
    assert created.status_code == 200, created.text
    gang_id=int(created.json()["gang_id"])
    member_id,member=register(f"v85-member-{_case}@test.invalid","V85 Member")
    deputy_id,deputy=register(f"v85-deputy-{_case}@test.invalid","V85 Deputy")
    outsider_id,outsider=register(f"v85-outsider-{_case}@test.invalid","V85 Guest")
    with SessionLocal() as db:
        now=int(time.time())
        db.execute(text("""INSERT INTO v24_gang_members
            (gang_id,account_id,rank,joined_at,active)
            VALUES(:gang,:member,'member',:now,1),(:gang,:deputy,'officer',:now,1)"""),
            {"gang":gang_id,"member":member_id,"deputy":deputy_id,"now":now})
        db.execute(text("""INSERT INTO v73_gang_rank_assignments
            (account_id,gang_id,rank_key,updated_at)
            VALUES(:deputy,:gang,'deputy',:now)"""),
            {"deputy":deputy_id,"gang":gang_id,"now":now})
        db.execute(text("""INSERT INTO v73_gang_economy
            (gang_id,cash,diamonds,influence,updated_at)
            VALUES(:gang,:cash,0,0,:now)
            ON CONFLICT(gang_id) DO UPDATE SET cash=:cash,updated_at=:now"""),
            {"gang":gang_id,"cash":treasury,"now":now})
        db.commit()
    return gang_id,leader_id,leader,member_id,member,deputy_id,deputy,outsider_id,outsider


def acquire(headers, property_key="villa_01"):
    return client.post("/v85/gangs/properties/acquire",headers=headers,
        json={"property_key":property_key})


def test_leadership_acquires_real_catalog_property_from_shared_gang_treasury():
    gang_id,leader_id,leader,*_ = setup()
    response=acquire(leader)
    assert response.status_code==200,response.text
    data=response.json()
    assert data["owner_type"]=="gang" and data["gang_id"]==gang_id
    assert data["purchase_price"]==240000
    assert data["treasury"]["cash"]==60000
    with SessionLocal() as db:
        row=db.execute(text("""SELECT owner_type,owner_gang_id,owner_account_id
            FROM owned_properties WHERE id=:id"""),{"id":data["property_id"]}).mappings().one()
        title=db.execute(text("""SELECT gang_id,acquired_by,purchase_price,access_policy
            FROM v85_gang_property_titles WHERE property_id=:id"""),{"id":data["property_id"]}).mappings().one()
        assert row["owner_type"]=="gang" and row["owner_gang_id"]==gang_id
        assert row["owner_account_id"]==leader_id
        assert title["gang_id"]==gang_id and title["acquired_by"]==leader_id
        assert title["purchase_price"]==240000 and title["access_policy"]=="member"


def test_non_leader_member_cannot_purchase_group_property():
    _,_,_,_,member,*_=setup()
    response=acquire(member)
    assert response.status_code==403


def test_insufficient_gang_treasury_does_not_create_title_or_property():
    _,_,leader,*_=setup(treasury=1000)
    response=acquire(leader)
    assert response.status_code==409
    with SessionLocal() as db:
        assert db.execute(text("SELECT COUNT(*) FROM owned_properties WHERE owner_type='gang'")).scalar_one()==0


def test_gang_property_appears_in_member_property_list_and_uses_rank_policy():
    _,_,leader,_,member,*_=setup()
    acquired=acquire(leader)
    assert acquired.status_code==200,acquired.text
    property_id=acquired.json()["property_id"]
    listed=client.get("/properties/mine",headers=member)
    assert any(item["id"]==property_id and item["owner_type"]=="gang" for item in listed.json())
    restricted=client.post("/v85/gangs/properties/policy",headers=leader,json={
        "property_id":property_id,"access_policy":"leadership","reason":"حصر دخول العقار بالقيادة"
    })
    assert restricted.status_code==200,restricted.text
    listed_after=client.get("/properties/mine",headers=member)
    assert all(item["id"]!=property_id for item in listed_after.json())
    denied=client.get(f"/properties/{property_id}/furniture",headers=member)
    assert denied.status_code==404


def test_only_leadership_can_manage_furniture_and_guest_access():
    _,_,leader,_,member,_,_,outsider_id,outsider=setup()
    property_id=acquire(leader).json()["property_id"]
    placed=client.post(f"/properties/{property_id}/furniture",headers=leader,json={
        "item_id":"sofa","x":1.0,"y":0.0,"z":1.0,"rotation":0.0
    })
    assert placed.status_code==200,placed.text
    denied=client.post(f"/properties/{property_id}/furniture",headers=member,json={
        "item_id":"chair","x":2.0,"y":0.0,"z":1.0,"rotation":0.0
    })
    assert denied.status_code==404
    guest=client.post(f"/properties/{property_id}/access",headers=leader,json={
        "account_id":outsider_id,"access_level":"guest"
    })
    assert guest.status_code==200,guest.text
    furniture=client.get(f"/properties/{property_id}/furniture",headers=outsider)
    assert furniture.status_code==200 and len(furniture.json())==1


def test_deputy_can_tighten_but_cannot_loosen_group_property_access():
    _,_,leader,_,_,_,deputy,*_=setup()
    property_id=acquire(leader).json()["property_id"]
    loosen=client.post("/v85/gangs/properties/policy",headers=deputy,json={
        "property_id":property_id,"access_policy":"leadership","reason":"تقييد العقار مؤقتا"
    })
    assert loosen.status_code==200,loosen.text
    weaken=client.post("/v85/gangs/properties/policy",headers=deputy,json={
        "property_id":property_id,"access_policy":"member","reason":"محاولة توسيع الوصول"
    })
    assert weaken.status_code==403


def test_removed_member_and_former_custodian_do_not_keep_group_title_access():
    _,leader_id,leader,member_id,member,*_=setup()
    property_id=acquire(leader).json()["property_id"]
    guest_grant=client.post(f"/properties/{property_id}/access",headers=leader,json={
        "account_id":member_id,"access_level":"guest"
    })
    assert guest_grant.status_code==200
    with SessionLocal() as db:
        db.execute(text("UPDATE v24_gang_members SET active=0 WHERE account_id=:id"),{"id":member_id})
        db.execute(text("UPDATE v24_gang_members SET active=0 WHERE account_id=:id"),{"id":leader_id})
        db.commit()
    assert client.get(f"/properties/{property_id}/furniture",headers=member).status_code==404
    assert client.get(f"/v22/properties/{property_id}/doors",headers=member).status_code==404
    assert client.get("/v85/gangs/properties",headers=leader).status_code==403


def test_group_owned_property_cannot_be_personally_rented_sold_or_auctioned():
    _,_,leader,_,_,_,_,outsider_id,_=setup()
    property_id=acquire(leader).json()["property_id"]
    rent=client.post(f"/v22/properties/{property_id}/rent",headers=leader,json={
        "idempotency_key":"v85-rent-gang-property-001","tenant_id":outsider_id,"weekly_rent":1000
    })
    assert rent.status_code==404
    sale=client.post(f"/v22/properties/{property_id}/sell",headers=leader,json={
        "recipient_account_id":outsider_id,"amount":10000
    })
    assert sale.status_code==404
    auction=client.post("/auction/listings",headers=leader,json={
        "item_type":"property","item_id":property_id,"title":"Gang villa",
        "start_price":1000,"buy_now_price":5000,"duration_hours":24
    })
    assert auction.status_code==404


def test_property_title_audit_records_acquisition_and_policy_changes():
    _,_,leader,*_=setup()
    property_id=acquire(leader).json()["property_id"]
    client.post("/v85/gangs/properties/policy",headers=leader,json={
        "property_id":property_id,"access_policy":"captain","reason":"قصر دخول العقار على الضباط"
    })
    audit=client.get(f"/v85/gangs/properties/{property_id}/audit",headers=leader)
    assert audit.status_code==200,audit.text
    actions=[event["action"] for event in audit.json()["events"]]
    assert "acquired" in actions and "policy_changed" in actions


def test_global_catalog_property_cannot_be_owned_by_two_gangs():
    _,_,leader,*_=setup()
    _,_,other_leader,*_=setup(clean=False)
    assert acquire(leader,"apartment_02").status_code==200
    duplicate=acquire(other_leader,"apartment_02")
    assert duplicate.status_code==409


def test_guest_access_can_read_group_property_doors_but_not_change_them():
    _,_,leader,_,_,_,_,outsider_id,outsider=setup()
    property_id=acquire(leader).json()["property_id"]
    grant=client.post(f"/properties/{property_id}/access",headers=leader,json={
        "account_id":outsider_id,"access_level":"guest"
    })
    assert grant.status_code==200
    listing=client.get(f"/v22/properties/{property_id}/doors",headers=outsider)
    assert listing.status_code==200
    update=client.post(f"/v22/properties/{property_id}/doors",headers=outsider,json={
        "door_key":"vault","locked":False
    })
    assert update.status_code==404

def test_personal_purchase_and_gang_purchase_share_one_atomic_catalog_claim():
    _,leader_id,leader,*_=setup()
    with SessionLocal() as db:
        profile=db.query(Profile).filter(Profile.account_id==leader_id).one()
        profile.bank=500000
        db.commit()
    personal=client.post("/properties/buy",headers=leader,json={"item_id":"apartment_02"})
    assert personal.status_code==200,personal.text
    group=acquire(leader,"apartment_02")
    assert group.status_code==409
    with SessionLocal() as db:
        claim=db.execute(text("""SELECT owner_type,property_id FROM v85_property_catalog_claims
            WHERE property_key='apartment_02'""")).mappings().one()
        assert claim["owner_type"]=="player"
        assert claim["property_id"]==personal.json()["property_id"]


def test_active_member_cannot_bypass_rank_policy_with_legacy_guest_grant():
    _,_,leader,member_id,member,*_=setup()
    property_id=acquire(leader).json()["property_id"]
    grant=client.post(f"/properties/{property_id}/access",headers=leader,json={
        "account_id":member_id,"access_level":"guest"
    })
    assert grant.status_code==200,grant.text

    restricted=client.post("/v85/gangs/properties/policy",headers=leader,json={
        "property_id":property_id,"access_policy":"leadership","reason":"قصر الدخول على القيادة فقط"
    })
    assert restricted.status_code==200,restricted.text

    # The old guest row must not override the active member's current rank.
    assert client.get(f"/properties/{property_id}/furniture",headers=member).status_code==404
    assert client.get(f"/v22/properties/{property_id}/doors",headers=member).status_code==404
