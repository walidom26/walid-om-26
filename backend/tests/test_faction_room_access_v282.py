import os, tempfile
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ['DATABASE_URL'] = 'sqlite:///' + str(Path(_tmp.name) / 'rooms.db')
os.environ['JWT_SECRET'] = 'test-only-faction-rooms-secret-000000000000'
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Account, FactionMembership, FactionMemberUnit, live_world
client = TestClient(app)

def make(email, name):
    r = client.post('/auth/register', json={'email': email, 'password': 'RoomPass!12345', 'display_name': name})
    assert r.status_code == 200, r.text
    return r.json()['access_token']

member_token = make('investigator@test.invalid', 'Investigator')
wrong_unit_token = make('patrol@test.invalid', 'Patrol')
civilian_token = make('civilian@test.invalid', 'Civilian')
with SessionLocal() as db:
    a = db.scalar(select(Account).where(Account.email == 'investigator@test.invalid'))
    b = db.scalar(select(Account).where(Account.email == 'patrol@test.invalid'))
    db.add(FactionMembership(account_id=a.id, faction_id='police', rank=6, on_duty=True))
    db.add(FactionMemberUnit(account_id=a.id, unit_id='investigations'))
    db.add(FactionMembership(account_id=b.id, faction_id='police', rank=6, on_duty=True))
    db.add(FactionMemberUnit(account_id=b.id, unit_id='patrol'))
    db.commit()
    police_anchor = (-2800.0, 2800.0)
    for member_account in (a, b):
        room = f"{member_account.server_id or 'main'}:legacy-room-test-{member_account.id}"
        ws = object()
        live_world.rooms.setdefault(room, {})[member_account.id] = {
            "ws": ws,
            "state": {"x": police_anchor[0], "y": 0.15, "z": police_anchor[1], "heading": 0.0},
        }
        live_world.by_account[member_account.id] = (room, ws)
ha = {'Authorization': 'Bearer ' + member_token}
hb = {'Authorization': 'Bearer ' + wrong_unit_token}
hc = {'Authorization': 'Bearer ' + civilian_token}
# Public lobby can be visited without faction membership, while protected
# rooms remain hidden from civilians in the facility access listing.
r = client.post('/v27/factions/rooms/access', headers=ha, json={'faction_id':'police','room_id':'public_lobby'})
assert r.status_code == 200 and r.json()['allowed'] is True, r.text
r = client.get('/v27/factions/facility/police', headers=hc)
assert r.status_code == 200, r.text
civilian_rooms = {x['id']: x for x in r.json()['rooms']}
assert civilian_rooms['public_lobby']['allowed'] is True, r.text
assert civilian_rooms['chief_office']['allowed'] is False, r.text
assert r.json()['membership_source'] == 'none'
# Investigations member with sufficient rank and active duty can enter evidence lab.
r = client.post('/v27/factions/rooms/access', headers=ha, json={'faction_id':'police','room_id':'investigation_lab'})
assert r.status_code == 200 and r.json()['allowed'] is True, r.text
# Same rank but wrong unit is denied.
r = client.post('/v27/factions/rooms/access', headers=hb, json={'faction_id':'police','room_id':'investigation_lab'})
assert r.status_code == 200 and r.json()['allowed'] is False and r.json()['reason'] == 'wrong_unit', r.text
# Unknown rooms are rejected instead of silently allowing access.
r = client.post('/v27/factions/rooms/access', headers=ha, json={'faction_id':'police','room_id':'secret_room'})
assert r.status_code == 404, r.text
print('PASS: public room, rank/unit protected room, wrong-unit denial, and unknown-room rejection')
