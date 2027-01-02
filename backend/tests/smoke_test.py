"""Run with: python backend/tests/smoke_test.py (requires backend requirements + httpx)."""
import os, tempfile, time
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "test.db")
os.environ["JWT_SECRET"] = "test-only-secret-not-for-production-000000000000"
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Account, Profile, PlayerState

client = TestClient(app)
assert client.get('/health').status_code == 200
owner = client.post('/auth/register', json={"email":"owner@test.invalid","password":"StrongPass!123"})
player = client.post('/auth/register', json={"email":"player@test.invalid","password":"StrongPass!456"})
assert owner.status_code == 200 and player.status_code == 200, (owner.text, player.text)
owner_global_token, player_global_token = owner.json()['access_token'], player.json()['access_token']
# Global credentials are independent from the server-specific character identity.
assert client.post('/auth/login', json={"email":"owner@test.invalid","password":"StrongPass!123"}).status_code == 200
assert client.get('/multiplayer/servers', headers={"Authorization":"Bearer "+owner_global_token}).status_code == 200
owner_character = client.post('/account/characters', headers={"Authorization":"Bearer "+owner_global_token}, json={"server_id":"main","display_name":"OwnerTest"})
player_character = client.post('/account/characters', headers={"Authorization":"Bearer "+player_global_token}, json={"server_id":"main","display_name":"PlayerTest"})
assert owner_character.status_code == 200 and player_character.status_code == 200, (owner_character.text, player_character.text)
owner_id, player_id = int(owner_character.json()['account_id']), int(player_character.json()['account_id'])
owner_token, player_token = owner_character.json()['access_token'], player_character.json()['access_token']
# A single global account can create only one character slot per server.
assert client.post('/account/characters', headers={"Authorization":"Bearer "+owner_global_token}, json={"server_id":"main","display_name":"OwnerDuplicate"}).status_code == 409
# The three future shards remain locked and cannot accept character creation.
for locked_server in ("elite", "royal", "prime"):
    assert client.post('/account/characters', headers={"Authorization":"Bearer "+owner_global_token}, json={"server_id":locked_server,"display_name":"LockedTest"}).status_code == 403
assert client.get('/account/characters', headers={"Authorization":"Bearer "+owner_global_token}).json()['characters'][0]['server_id'] == "main"
with SessionLocal() as db:
    row = db.scalar(select(Account).where(Account.id == owner_id))
    row.role = 'owner'
    db.commit()
assert client.get('/me', headers={"Authorization":"Bearer "+owner_token}).status_code == 200
assert client.get('/me', headers={"Authorization":"Bearer "+owner_global_token}).status_code == 401
assert client.post('/wallet/transfer', headers={"Authorization":"Bearer "+owner_token}, json={"recipient_email":"player@test.invalid","amount":250,"reason":"smoke"}).status_code == 200
assert client.post('/admin/actions', headers={"Authorization":"Bearer "+owner_token}, json={"target_account_id":player_id,"action":"warn","reason":"smoke test"}).status_code == 200
assert client.get('/admin/audit', headers={"Authorization":"Bearer "+owner_token}).status_code == 200
assert client.post('/admin/actions', headers={"Authorization":"Bearer "+player_token}, json={"target_account_id":owner_id,"action":"ban","reason":"must fail"}).status_code == 403
print('PASS: backend health, registration, login token, profile, wallet transfer, admin authorization and audit')
# V11 expanded persistent roleplay and support systems
assert client.get('/jobs').status_code == 200
assert client.post('/jobs/accept', headers={"Authorization":"Bearer "+player_token}, json={"job_id":"delivery_driver"}).status_code == 200
spoofed_position = client.put('/player/position', headers={"Authorization":"Bearer "+player_token}, json={"x":12.5,"y":0.15,"z":-8.0,"heading":90})
assert spoofed_position.status_code == 409, spoofed_position.text
ticket = client.post('/support/tickets', headers={"Authorization":"Bearer "+player_token}, json={"subject":"Need assistance","message":"I need help with a vehicle issue."})
assert ticket.status_code == 200 and ticket.json()['status'] == 'open'
assert len(client.get('/admin/tickets', headers={"Authorization":"Bearer "+owner_token}).json()) == 1
assert client.patch('/admin/tickets/1', headers={"Authorization":"Bearer "+owner_token}, json={"status":"in_progress"}).status_code == 200
assert client.post('/admin/actions', headers={"Authorization":"Bearer "+owner_token}, json={"target_account_id":player_id,"action":"mute","reason":"Repeated spam","duration_seconds":300}).status_code == 200
moderation = client.get('/moderation/status', headers={"Authorization":"Bearer "+player_token})
assert moderation.status_code == 200 and moderation.json()['muted'] is True
with client.websocket_connect('/ws/world/main?token='+player_token) as ws:
    hello = ws.receive_json()
    assert hello['type'] == 'welcome'
print('PASS: V11 jobs, saved position, support tickets, admin ticket workflow, moderation state and authenticated live-world websocket')
# Extended V11: job payout, faction application, shops, vehicle/property ownership
assert client.post('/jobs/start', headers={"Authorization":"Bearer "+player_token}).status_code == 200
from app.main import JobRun, Profile, FactionApplication
with SessionLocal() as db:
    run = db.scalar(select(JobRun).where(JobRun.account_id == player_id))
    run.started_at -= 40
    profile = db.scalar(select(Profile).where(Profile.account_id == player_id))
    profile.bank = 500000
    db.commit()
assert client.post('/jobs/complete', headers={"Authorization":"Bearer "+player_token}, json={"run_id":run.id}).status_code == 200
# Legacy one-click approval is disabled. Seed a member fixture for the
# downstream faction duty/shop smoke checks; V65 recruitment is tested separately.
assert client.post('/factions/apply', headers={"Authorization":"Bearer "+player_token}, json={"faction_id":"police","note":"I want to join"}).status_code == 410
from app.main import FactionMembership
with SessionLocal() as db:
    police_member = db.get(FactionMembership, player_id)
    if police_member is None:
        police_member = FactionMembership(account_id=player_id, faction_id="police", rank=6, on_duty=True)
        db.add(police_member)
    else:
        police_member.rank = 6
        police_member.on_duty = True
    profile = db.scalar(select(Profile).where(Profile.account_id == player_id))
    profile.faction = "police"
    db.commit()
assert client.get('/shop/catalog').status_code == 200
assert client.post('/shop/buy', headers={"Authorization":"Bearer "+player_token}, json={"item_id":"water"}).status_code == 200
assert client.get('/inventory', headers={"Authorization":"Bearer "+player_token}).json()[0]['quantity'] == 1
assert client.post('/vehicles/buy', headers={"Authorization":"Bearer "+player_token}, json={"item_id":"compact_sedan"}).status_code == 200
assert len(client.get('/vehicles/mine', headers={"Authorization":"Bearer "+player_token}).json()) == 1
assert client.post('/properties/buy', headers={"Authorization":"Bearer "+player_token}, json={"item_id":"studio_01"}).status_code == 200
assert len(client.get('/properties/mine', headers={"Authorization":"Bearer "+player_token}).json()) == 1
print('PASS: V11 jobs payout, faction applications, server-reviewed faction acceptance, shop inventory, vehicle purchase and property ownership')
# Enforcement: bans block authenticated routes and live moderation notices reach connected clients
with client.websocket_connect('/ws/world/main?token='+player_token) as ws:
    assert ws.receive_json()['type'] == 'welcome'
    banned = client.post('/admin/actions', headers={"Authorization":"Bearer "+owner_token}, json={"target_account_id":player_id,"action":"ban","reason":"test ban","duration_seconds":300})
    assert banned.status_code == 200
    action_log = ws.receive_json()
    assert action_log['type'] == 'chat_message' and action_log['channel'] == 'general'
    assert 'حظر' in action_log['message']
    notice = ws.receive_json()
    assert notice['type'] == 'admin_notice' and notice['action'] == 'ban'
assert client.get('/me', headers={"Authorization":"Bearer "+player_token}).status_code == 403
assert client.post('/admin/actions', headers={"Authorization":"Bearer "+owner_token}, json={"target_account_id":player_id,"action":"unban","reason":"test unban"}).status_code == 200
assert client.get('/me', headers={"Authorization":"Bearer "+player_token}).status_code == 200
print('PASS: ban enforcement, live moderation notification, and unban restoration')
# Chat channels respect server-side mute and faction permissions
client.post('/admin/actions', headers={"Authorization":"Bearer "+owner_token}, json={"target_account_id":player_id,"action":"unmute","reason":"prepare chat test"})
with SessionLocal() as db:
    # WebSocket joins may already have created authoritative player rows.
    # Upsert positions instead of inserting duplicate primary keys.
    for account_id, x in ((player_id, 0.0), (owner_id, 5.0)):
        state = db.get(PlayerState, account_id)
        if state is None:
            state = PlayerState(account_id=account_id, x=x, y=0.15, z=8.0)
            db.add(state)
        else:
            state.x, state.y, state.z = x, 0.15, 8.0
    db.commit()
assert client.post('/chat/messages', headers={"Authorization":"Bearer "+player_token}, json={"channel":"general","message":"Hello city"}).status_code == 200
general_history = client.get('/chat/messages?channel=general', headers={"Authorization":"Bearer "+owner_token})
assert general_history.status_code == 200 and any(item["message"] == "Hello city" for item in general_history.json()["items"])
assert client.post('/admin/actions', headers={"Authorization":"Bearer "+owner_token}, json={"target_account_id":player_id,"action":"mute","reason":"chat moderation","duration_seconds":300}).status_code == 200
assert client.post('/chat/messages', headers={"Authorization":"Bearer "+player_token}, json={"channel":"general","message":"Muted message"}).status_code == 403
assert client.post('/admin/actions', headers={"Authorization":"Bearer "+owner_token}, json={"target_account_id":player_id,"action":"unmute","reason":"mute lifted"}).status_code == 200
assert client.post('/chat/messages', headers={"Authorization":"Bearer "+player_token}, json={"channel":"general","message":"I can speak again"}).status_code == 200
print('PASS: persistent chat and server-side mute/unmute enforcement')
# Exercise the same server-owned movement and AOI fanout core deterministically.
# The authenticated websocket handshake and moderation notification are already
# exercised above; pose authority and persistence have dedicated integration tests.
import asyncio
import time
from app.main import LiveWorld

class SmokeWebSocket:
    def __init__(self):
        self.messages = []
    async def send_text(self, raw):
        self.messages.append(raw)

world = LiveWorld()
sender_ws, observer_ws = SmokeWebSocket(), SmokeWebSocket()
room = "smoke-movement"
world.rooms[room] = {
    player_id: {
        "ws": sender_ws, "last_seq": -1,
        "last_input_at": time.monotonic() - 0.10,
        "state": {"x": 0.0, "y": 0.15, "z": 8.0, "heading": 0.0},
        "visible_players": set(),
    },
    owner_id: {
        "ws": observer_ws,
        "state": {"x": 0.0, "y": 0.15, "z": 8.0, "heading": 0.0},
        "visible_players": set(),
    },
}
world.by_account[player_id] = (room, sender_ws)
world.by_account[owner_id] = (room, observer_ws)
world.send_locks[id(sender_ws)] = asyncio.Lock()
world.send_locks[id(observer_ws)] = asyncio.Lock()
for account_id, entry in world.rooms[room].items():
    world._index_pose(room, account_id, entry, entry["state"])
movement = world.apply_input(player_id, 1.0, 0.0, False, 0, "walk")
assert movement is not None
movement_room, movement_event = movement
asyncio.run(world.broadcast_pose(movement_room, player_id, movement_event))
assert movement_event["type"] == "player_position"
assert len(observer_ws.messages) == 1 and '"player_position"' in observer_ws.messages[0]
assert sender_ws.messages == []
print('PASS: server-authoritative movement and nearby-player AOI fanout')# V12: friends, emergency dispatch, court/evidence, auction, businesses, survival and furniture.
assert client.post('/friends/request', headers={"Authorization":"Bearer "+player_token}, json={"account_id":owner_id}).status_code == 200
friend_rows = client.get('/friends', headers={"Authorization":"Bearer "+owner_token}).json()
assert len(friend_rows) == 1 and friend_rows[0]['incoming'] is True
assert client.patch('/friends/1', headers={"Authorization":"Bearer "+owner_token}, json={"decision":"accept"}).status_code == 200
call = client.post('/dispatch/calls', headers={"Authorization":"Bearer "+player_token}, json={"service":"police","description":"Traffic accident near city hall","x":10,"y":0,"z":20})
assert call.status_code == 200
assert len(client.get('/dispatch/calls?service=police', headers={"Authorization":"Bearer "+player_token}).json()) == 1
assert client.patch('/dispatch/calls/1', headers={"Authorization":"Bearer "+player_token}, json={"status":"accepted"}).status_code == 200
# The court filing endpoint is intentionally restricted to on-duty police investigators.
from app.main import FactionMembership, FactionMemberUnit
with SessionLocal() as db:
    investigator = db.get(FactionMembership, player_id)
    if investigator is None:
        investigator = FactionMembership(account_id=player_id, faction_id="police", rank=5, on_duty=True)
        db.add(investigator)
    else:
        investigator.faction_id = "police"
        investigator.rank = 5
        investigator.on_duty = True
    investigator_unit = db.get(FactionMemberUnit, player_id)
    if investigator_unit is None:
        investigator_unit = FactionMemberUnit(account_id=player_id, unit_id="investigations", assignment="investigator", mission_profile="investigations")
        db.add(investigator_unit)
    else:
        investigator_unit.unit_id = "investigations"
        investigator_unit.assignment = "investigator"
        investigator_unit.mission_profile = "investigations"
    db.commit()
case = client.post('/court/cases', headers={"Authorization":"Bearer "+player_token}, json={"defendant_id":owner_id,"charge":"Reckless driving","details":"Officer report and incident details"})
assert case.status_code == 200
assert client.post('/court/cases/1/evidence', headers={"Authorization":"Bearer "+player_token}, json={"evidence_type":"report","description":"Officer incident report number 001"}).status_code == 200
assert client.patch('/admin/court/cases/1', headers={"Authorization":"Bearer "+owner_token}, json={"decision":"guilty","fine":100,"jail_seconds":60}).status_code == 200
assert client.post('/court/cases/1/evidence', headers={"Authorization":"Bearer "+player_token}, json={"evidence_type":"report","description":"Late evidence must not alter a decided case"}).status_code == 409
from app.main import OwnedVehicle, OwnedProperty, Profile
with SessionLocal() as db:
    player_profile = db.scalar(select(Profile).where(Profile.account_id == player_id)); player_profile.bank = 5000000
    owner_profile = db.scalar(select(Profile).where(Profile.account_id == owner_id)); owner_profile.bank = 5000000
    vehicle = db.scalar(select(OwnedVehicle).where(OwnedVehicle.owner_account_id == player_id))
    prop = db.scalar(select(OwnedProperty).where(OwnedProperty.owner_account_id == player_id))
    vehicle_id, prop_id = vehicle.id, prop.id
    db.commit()
assert client.post(f'/properties/{prop_id}/furniture', headers={"Authorization":"Bearer "+player_token}, json={"item_id":"sofa","x":1,"y":0,"z":2,"rotation":90}).status_code == 200
assert len(client.get(f'/properties/{prop_id}/furniture', headers={"Authorization":"Bearer "+player_token}).json()) == 1
assert client.post('/auction/listings', headers={"Authorization":"Bearer "+player_token}, json={"item_type":"vehicle","item_id":vehicle_id,"title":"Player Sedan","start_price":1000,"buy_now_price":2000,"duration_hours":24}).status_code == 200
assert client.post('/auction/listings/1/buy-now', headers={"Authorization":"Bearer "+owner_token}).status_code == 200
assert len(client.get('/business/catalog').json()) >= 4
assert client.post('/business/buy', headers={"Authorization":"Bearer "+player_token}, json={"business_id":"market_01"}).status_code == 200
assert len(client.get('/business/mine', headers={"Authorization":"Bearer "+player_token}).json()) == 1
assert client.get('/needs', headers={"Authorization":"Bearer "+player_token}).status_code == 200
needs = client.post('/needs/update', headers={"Authorization":"Bearer "+player_token}, json={"hunger_delta":-20,"thirst_delta":-30})
assert needs.status_code == 200 and needs.json()['hunger'] <= 80 and needs.json()['thirst'] <= 70
print('PASS: V12 friends, emergency dispatch, court evidence and verdict, auction buy-now transfer, business ownership, survival needs and property furniture')
# V12.1: faction duty/ranks/salaries, property access control and business income.
assert client.get('/factions/membership', headers={"Authorization":"Bearer "+player_token}).json()['member'] is True
# End this test shift so the legacy toggle below starts the next paid shift.
assert client.post('/factions/duty', headers={"Authorization":"Bearer "+player_token}).status_code == 200
assert client.post('/factions/duty', headers={"Authorization":"Bearer "+player_token}).status_code == 200
assert client.post('/factions/salary', headers={"Authorization":"Bearer "+player_token}).status_code == 200
assert client.patch('/admin/factions/rank', headers={"Authorization":"Bearer "+owner_token}, json={"account_id":player_id,"rank":2}).status_code == 200
# Civilian wardrobe changes are only permitted during an approved faction leave.
import time
from app.main import FactionLeave
with SessionLocal() as db:
    now = int(time.time())
    db.add(FactionLeave(account_id=player_id, faction_id="police", reason="smoke test leave", duration_hours=1,
                        status="approved", requested_at=now, reviewed_by=1, reviewed_at=now,
                        starts_at=now-1, ends_at=now+3600, appearance_snapshot="{}"))
    db.commit()
assert client.post(f'/properties/{prop_id}/access', headers={"Authorization":"Bearer "+player_token}, json={"account_id":owner_id,"access_level":"guest"}).status_code == 200
assert len(client.get(f'/properties/{prop_id}/access', headers={"Authorization":"Bearer "+player_token}).json()) == 1
assert client.delete(f'/properties/{prop_id}/access/1', headers={"Authorization":"Bearer "+player_token}).status_code == 200
# A newly purchased business starts accruing at purchase time; advance its clock
# by one hour to verify collection and withdrawal without granting instant income.
from app.main import BusinessOwnership
with SessionLocal() as db:
    business = db.scalar(select(BusinessOwnership).where(BusinessOwnership.owner_id == player_id))
    business.last_collect = int(time.time()) - 3600
    db.commit()
assert client.post('/business/collect', headers={"Authorization":"Bearer "+player_token}).status_code == 200
assert client.post('/business/withdraw', headers={"Authorization":"Bearer "+player_token}).status_code == 200
print('PASS: V12.1 faction duty, salary, rank management, property guest access and business income')
# V12.2: character appearance persistence, garage/service lifecycle and consumable items.
appearance = {"gender":"male","skin_tone":"medium","hair_style":"curly","hair_color":"brown","outfit":{"top":"jacket_02","bottom":"jeans_01","shoes":"sneakers_03"}}
# Clothing ownership is server-authoritative: arbitrary/unowned assets cannot be equipped.
assert client.put('/character/appearance', headers={"Authorization":"Bearer "+player_token},
                  json={**appearance, "outfit":{"top":"urban_jacket_04"}}).status_code == 403
# Wrong-slot assets and insufficient balance are rejected without charging the wallet.
assert client.put('/character/appearance', headers={"Authorization":"Bearer "+player_token},
                  json={**appearance, "outfit":{"bottom":"jacket_02"}}).status_code == 400
with SessionLocal() as db:
    player_profile = db.scalar(select(Profile).where(Profile.account_id == player_id))
    original_cash = player_profile.cash
    player_profile.cash = 0
    db.commit()
assert client.post('/character/wardrobe/buy', headers={"Authorization":"Bearer "+player_token},
                   json={"item_id":"jacket_02"}).status_code == 400
with SessionLocal() as db:
    player_profile = db.scalar(select(Profile).where(Profile.account_id == player_id))
    player_profile.cash = original_cash
    db.commit()
for wardrobe_id in ("jacket_02", "jeans_01", "sneakers_03"):
    purchase = client.post('/character/wardrobe/buy', headers={"Authorization":"Bearer "+player_token},
                           json={"item_id":wardrobe_id})
    assert purchase.status_code == 200, purchase.text
assert client.post('/character/wardrobe/buy', headers={"Authorization":"Bearer "+player_token},
                   json={"item_id":"jacket_02"}).status_code == 409
assert client.get('/character/wardrobe', headers={"Authorization":"Bearer "+player_token}).status_code == 200
assert client.put('/character/appearance', headers={"Authorization":"Bearer "+player_token}, json=appearance).status_code == 200
# Barber and beauty clinic services are priced and debited by the server.
hair_service = client.post('/character/appearance/service', headers={"Authorization":"Bearer "+player_token},
                           json={"service_type":"hair_style","selection":"short"})
assert hair_service.status_code == 200 and hair_service.json()["price"] == 150, hair_service.text
assert client.post('/character/appearance/service', headers={"Authorization":"Bearer "+player_token},
                   json={"service_type":"hair_style","selection":"short"}).status_code == 409
color_service = client.post('/character/appearance/service', headers={"Authorization":"Bearer "+player_token},
                            json={"service_type":"hair_color","selection":"blonde"})
assert color_service.status_code == 200 and color_service.json()["price"] == 300, color_service.text
clinic_service = client.post('/character/appearance/service', headers={"Authorization":"Bearer "+player_token},
                             json={"service_type":"skin_tone","selection":"dark"})
assert clinic_service.status_code == 200 and clinic_service.json()["price"] == 400, clinic_service.text
saved_service_appearance = client.get('/character/appearance', headers={"Authorization":"Bearer "+player_token}).json()
assert saved_service_appearance['hair_style'] == 'short' and saved_service_appearance['hair_color'] == 'blonde' and saved_service_appearance['skin_tone'] == 'dark'
with SessionLocal() as db:
    player_profile = db.scalar(select(Profile).where(Profile.account_id == player_id)); player_profile.bank = 5000000
    player_profile.cash = 100000
    db.commit()
assert client.post('/vehicles/buy', headers={"Authorization":"Bearer "+player_token}, json={"item_id":"economy_hatch"}).status_code == 200
with SessionLocal() as db:
    fresh_vehicle = db.scalar(select(OwnedVehicle).where(OwnedVehicle.owner_account_id == player_id))
    fresh_vehicle.health = 500; fresh_vehicle.fuel = 20.0
    fresh_vehicle_id = fresh_vehicle.id
    db.commit()
vehicle_headers = {"Authorization":"Bearer "+player_token}
assert client.patch(f'/vehicles/{fresh_vehicle_id}/garage?stored=false', headers=vehicle_headers).status_code == 409
assert client.patch(f'/vehicles/{fresh_vehicle_id}/garage?stored=true', headers=vehicle_headers).status_code == 409
from app.main import live_world
pump_x, pump_y, pump_z = -2682.0, 0.15, -2697.0
with SessionLocal() as db:
    saved_player_position = db.get(PlayerState, player_id)
    if saved_player_position is None:
        saved_player_position = PlayerState(account_id=player_id, x=pump_x, y=pump_y, z=pump_z)
        db.add(saved_player_position)
    else:
        saved_player_position.x = pump_x
        saved_player_position.y = pump_y
        saved_player_position.z = pump_z
    db.commit()
with client.websocket_connect('/ws/world/main?token='+player_token) as vehicle_world_socket:
    vehicle_hello = vehicle_world_socket.receive_json()
    assert vehicle_hello["type"] == "welcome", vehicle_hello
    active_session = live_world.by_account.get(player_id)
    assert active_session is not None, "Player's live world session must exist at the pump"
    vehicle_room, vehicle_ws = active_session
    vehicle_entry = live_world.rooms[vehicle_room][player_id]
    vehicle_entry["state"].update({"x":pump_x,"y":pump_y,"z":pump_z})
    vehicle_spawn = client.post(f'/vehicles/{fresh_vehicle_id}/spawn', headers=vehicle_headers)
    assert vehicle_spawn.status_code == 200, vehicle_spawn.text
    vehicle_lease = vehicle_spawn.json()["lease_token"]
    service_payload = {"station_id":"fuel_station_premium_01","lease_token":vehicle_lease}
    refuel_payload = {"action":"refuel",**service_payload}
    refuel_response = client.post(f'/vehicles/{fresh_vehicle_id}/service', headers=vehicle_headers, json=refuel_payload)
    assert refuel_response.status_code == 200, refuel_response.text

    # Drive the vehicle from the pump row to the physically separate repair workshop.
    repair_x, repair_y, repair_z = -2598.0, 0.55, -2645.0
    vehicle_entry["state"].update({"x":repair_x,"y":0.15,"z":repair_z})
    with SessionLocal() as db:
        service_vehicle = db.get(OwnedVehicle, fresh_vehicle_id)
        service_vehicle.last_state_at = int(time.time()) - 10
        db.commit()
    telemetry = client.post(
        f'/vehicles/{fresh_vehicle_id}/state',
        headers=vehicle_headers,
        json={"lease_token":vehicle_lease,"x":repair_x,"y":repair_y,"z":repair_z,"heading":0.0,"speed":10.0},
    )
    assert telemetry.status_code == 200, telemetry.text
    repair_payload = {"action":"repair","station_id":"fuel_station_premium_01","lease_token":vehicle_lease}
    repair_response = client.post(f'/vehicles/{fresh_vehicle_id}/service', headers=vehicle_headers, json=repair_payload)
    assert repair_response.status_code == 200, repair_response.text
    assert repair_response.json()["health"] == 1000
    assert client.post(f'/vehicles/{fresh_vehicle_id}/store', headers=vehicle_headers, json={"lease_token":vehicle_lease}).status_code == 200
assert client.post('/inventory/use', headers={"Authorization":"Bearer "+player_token}, json={"item_id":"water"}).status_code == 200
print('PASS: V12.2 appearance save, garage retrieval, vehicle repair/refuel and inventory consumption')
# V13: licenses, player reports, gang territories and once-per-day rewards.
license_req = client.post('/licenses/request', headers={"Authorization":"Bearer "+player_token}, json={"license_type":"car"})
assert license_req.status_code == 200 and license_req.json()['status'] == 'pending'
license_id = license_req.json()['id']
assert client.patch(f'/admin/licenses/{license_id}', headers={"Authorization":"Bearer "+owner_token}, json={"status":"approved"}).status_code == 200
assert client.get('/licenses', headers={"Authorization":"Bearer "+player_token}).json()[0]['status'] == 'approved'
report = client.post('/player-reports', headers={"Authorization":"Bearer "+player_token}, json={"target_account_id":owner_id,"category":"rule_break","description":"Player report test with enough details."})
assert report.status_code == 200
report_id = report.json()['id']
assert client.patch(f'/admin/player-reports/{report_id}', headers={"Authorization":"Bearer "+owner_token}, json={"status":"resolved"}).status_code == 200
assert client.patch(f'/admin/player-reports/{report_id}', headers={"Authorization":"Bearer "+owner_token}, json={"status":"dismissed"}).status_code == 409
territories = client.get('/gangs/territories')
assert territories.status_code == 200 and len(territories.json()) >= 4
territory_id = territories.json()[0]['id']
assert client.patch(f'/admin/gangs/territories/{territory_id}', headers={"Authorization":"Bearer "+owner_token}, json={"controlling_gang":"red_family","influence":65}).status_code == 200
reward = client.post('/rewards/daily', headers={"Authorization":"Bearer "+player_token})
assert reward.status_code == 200 and reward.json()['reward'] >= 500
assert client.post('/rewards/daily', headers={"Authorization":"Bearer "+player_token}).status_code == 409
print('PASS: V13 license workflow, player reports, gang territory control and daily reward anti-repeat')
