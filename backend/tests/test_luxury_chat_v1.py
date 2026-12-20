"""V1 luxury chat channel isolation, badges, and trade cooldown integration tests."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "luxury_chat.db")
os.environ["JWT_SECRET"] = "test-only-luxury-chat-secret-000000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select, text
from app.main import app, SessionLocal, Account, FactionMembership, PlayerState

client = TestClient(app)


def make_player(email: str, display_name: str):
    registered = client.post("/auth/register", json={"email": email, "password": "StrongPass!123"})
    assert registered.status_code == 200, registered.text
    global_token = registered.json()["access_token"]
    created = client.post(
        "/account/characters",
        headers={"Authorization": "Bearer " + global_token},
        json={"server_id": "main", "display_name": display_name},
    )
    assert created.status_code == 200, created.text
    return int(created.json()["account_id"]), created.json()["access_token"]


police_a_id, police_a = make_player("chat.police.a@test.invalid", "PoliceA")
police_b_id, police_b = make_player("chat.police.b@test.invalid", "PoliceB")
army_id, army = make_player("chat.army@test.invalid", "Army")
guard_id, guard = make_player("chat.guard@test.invalid", "Guard")
civilian_id, civilian = make_player("chat.civilian@test.invalid", "Civilian")
admin_id, admin = make_player("chat.admin@test.invalid", "Admin")

with SessionLocal() as db:
    for aid, faction in (
        (police_a_id, "police"),
        (police_b_id, "police"),
        (army_id, "army"),
        (guard_id, "republican_guard"),
    ):
        db.add(FactionMembership(account_id=aid, faction_id=faction, rank=3, on_duty=True))
    db.get(Account, admin_id).role = "owner"
    db.commit()

# General/local chat is proximity-only and requires an active world position.
assert client.post("/chat/messages", headers={"Authorization": "Bearer " + civilian}, json={"channel": "general", "message": "outside world"}).status_code == 409
with SessionLocal() as db:
    db.add(PlayerState(account_id=civilian_id, x=0.0, y=0.0, z=0.0))
    db.commit()
local_message = client.post("/chat/messages", headers={"Authorization": "Bearer " + civilian}, json={"channel": "general", "message": "Hello nearby city"})
assert local_message.status_code == 200, local_message.text
local_history = client.get("/chat/messages?channel=general", headers={"Authorization": "Bearer " + civilian})
assert local_history.status_code == 200 and any(x["message"] == "Hello nearby city" for x in local_history.json()["items"])

# Faction chat is private to members of the same faction, not merely any faction.
assert client.post("/chat/messages", headers={"Authorization": "Bearer " + police_a}, json={"channel": "faction", "message": "Police only"}).status_code == 200
police_history = client.get("/chat/messages?channel=faction", headers={"Authorization": "Bearer " + police_b})
assert police_history.status_code == 200 and any(x["message"] == "Police only" for x in police_history.json()["items"])
assert client.get("/chat/messages?channel=faction", headers={"Authorization": "Bearer " + army}).status_code == 200
army_history = client.get("/chat/messages?channel=faction", headers={"Authorization": "Bearer " + army})
assert all(x["message"] != "Police only" for x in army_history.json()["items"])
assert client.post("/chat/messages", headers={"Authorization": "Bearer " + civilian}, json={"channel": "faction", "message": "spoof"}).status_code == 403

# Emergency chat is shared only by police, army, Republican Guard, and EMS.
assert client.post("/chat/messages", headers={"Authorization": "Bearer " + guard}, json={"channel": "emergency", "message": "Guard ready"}).status_code == 200
assert client.get("/chat/messages?channel=emergency", headers={"Authorization": "Bearer " + police_a}).status_code == 200
assert any(x["message"] == "Guard ready" for x in client.get("/chat/messages?channel=emergency", headers={"Authorization": "Bearer " + army}).json()["items"])
assert client.get("/chat/messages?channel=emergency", headers={"Authorization": "Bearer " + civilian}).status_code == 403

# Staff channel is server-authorized; ordinary accounts cannot read or write it.
assert client.post("/chat/messages", headers={"Authorization": "Bearer " + admin}, json={"channel": "staff", "message": "Staff notice"}).status_code == 200
assert client.get("/chat/messages?channel=staff", headers={"Authorization": "Bearer " + admin}).status_code == 200
assert client.get("/chat/messages?channel=staff", headers={"Authorization": "Bearer " + civilian}).status_code == 403
assert client.post("/chat/messages", headers={"Authorization": "Bearer " + civilian}, json={"channel": "staff", "message": "spoof"}).status_code == 403

# Each gang has a separate room; a member of one gang cannot read another gang's messages.
gang_a_id, gang_a = make_player("chat.gang.a@test.invalid", "GangA")
gang_b_id, gang_b = make_player("chat.gang.b@test.invalid", "GangB")
with SessionLocal() as db:
    gid_a = db.execute(text("INSERT INTO v24_gangs(name,tag,owner_account_id,headquarters_key,created_at) VALUES('Chat Gang A','CGA',:aid,'safehouse_1',100) RETURNING id"), {"aid": gang_a_id}).scalar_one()
    gid_b = db.execute(text("INSERT INTO v24_gangs(name,tag,owner_account_id,headquarters_key,created_at) VALUES('Chat Gang B','CGB',:aid,'safehouse_2',100) RETURNING id"), {"aid": gang_b_id}).scalar_one()
    db.execute(text("INSERT INTO v24_gang_members(gang_id,account_id,rank,joined_at,active) VALUES(:gid,:aid,'leader',100,1)"), {"gid": gid_a, "aid": gang_a_id})
    db.execute(text("INSERT INTO v24_gang_members(gang_id,account_id,rank,joined_at,active) VALUES(:gid,:aid,'leader',100,1)"), {"gid": gid_b, "aid": gang_b_id})
    db.commit()
assert client.post("/chat/messages", headers={"Authorization": "Bearer " + gang_a}, json={"channel": "gang", "message": "Gang A secret"}).status_code == 200
gang_a_history = client.get("/chat/messages?channel=gang", headers={"Authorization": "Bearer " + gang_a})
gang_b_history = client.get("/chat/messages?channel=gang", headers={"Authorization": "Bearer " + gang_b})
assert gang_a_history.status_code == 200 and any(x["message"] == "Gang A secret" for x in gang_a_history.json()["items"])
assert gang_b_history.status_code == 200 and all(x["message"] != "Gang A secret" for x in gang_b_history.json()["items"])

# Trade channel is public but enforces the 30-second sender cooldown.
first_trade = client.post("/chat/messages", headers={"Authorization": "Bearer " + civilian}, json={"channel": "buy_sell", "message": "Selling a sedan"})
assert first_trade.status_code == 200, first_trade.text
second_trade = client.post("/chat/messages", headers={"Authorization": "Bearer " + civilian}, json={"channel": "buy_sell", "message": "Selling another sedan"})
assert second_trade.status_code == 429, second_trade.text
public_trade = client.get("/chat/messages?channel=buy_sell", headers={"Authorization": "Bearer " + police_a})
assert public_trade.status_code == 200 and any(x["message"] == "Selling a sedan" for x in public_trade.json()["items"])

# Server-generated identity fields support faction insignia, rank, admin crown and gang label.
badge_item = next(x for x in police_history.json()["items"] if x["message"] == "Police only")
assert badge_item["sender_name"] == "PoliceA"
assert badge_item["faction_id"] == "police" and badge_item["faction_tag"] == "🚔"
assert badge_item["rank"] == 3
print("PASS: luxury chat faction isolation, emergency/staff permissions, gang isolation, trade cooldown, and sender identity metadata")
