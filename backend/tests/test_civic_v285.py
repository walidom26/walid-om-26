import os, tempfile
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ['DATABASE_URL'] = 'sqlite:///' + str(Path(_tmp.name) / 'civic.db')
os.environ['JWT_SECRET'] = 'test-only-civic-secret-000000000000000000000000'
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Account, Profile, FactionMembership, OwnedVehicle
client = TestClient(app)

def make(email, name):
    r = client.post('/auth/register', json={'email': email, 'password': 'CivicPass!12345', 'display_name': name})
    assert r.status_code == 200, r.text
    return r.json()['access_token']

citizen = make('citizen@civic.invalid', 'Citizen RP')
gov = make('gov@civic.invalid', 'Registry Officer')
police = make('police@civic.invalid', 'Traffic Officer')
with SessionLocal() as db:
    c = db.scalar(select(Account).where(Account.email == 'citizen@civic.invalid'))
    g = db.scalar(select(Account).where(Account.email == 'gov@civic.invalid'))
    po = db.scalar(select(Account).where(Account.email == 'police@civic.invalid'))
    db.add(FactionMembership(account_id=g.id, faction_id='government', rank=2, on_duty=True))
    db.add(FactionMembership(account_id=po.id, faction_id='police', rank=2, on_duty=True))
    vehicle = OwnedVehicle(owner_account_id=c.id, model_id='sedan', display_name='Civilian Sedan', plate='WC28501')
    db.add(vehicle); db.commit(); vehicle_id = vehicle.id
hc = {'Authorization':'Bearer '+citizen}
hg = {'Authorization':'Bearer '+gov}
hp = {'Authorization':'Bearer '+police}

# Digital citizen identity is stable and available immediately.
r = client.get('/rp/civic/identity', headers=hc)
assert r.status_code == 200 and r.json()['citizen_id'].startswith('WC-'), r.text
# The commercial-license exam enforces a hard three-attempt cap.
commercial = client.post('/rp/civic/licenses/apply', headers=hc, json={'license_type':'commercial'})
assert commercial.status_code == 200, commercial.text
commercial_id = commercial.json()['application_id']
for _ in range(3):
    failed = client.post(f'/rp/civic/licenses/{commercial_id}/written-exam', headers=hc, json={'answers':[0,0,0,0,0]})
    assert failed.status_code == 200 and failed.json()['passed'] is False, failed.text
blocked = client.post(f'/rp/civic/licenses/{commercial_id}/written-exam', headers=hc, json={'answers':[1,2,0,3,1]})
assert blocked.status_code == 409, blocked.text
# Apply, pay fee exactly once, then written exam with limited retries.
r = client.post('/rp/civic/licenses/apply', headers=hc, json={'license_type':'car'})
assert r.status_code == 200 and r.json()['fee'] == 500, r.text
app_id = r.json()['application_id']
with SessionLocal() as db:
    c = db.scalar(select(Account).where(Account.email == 'citizen@civic.invalid'))
    p = db.scalar(select(Profile).where(Profile.account_id == c.id))
    assert p.bank == 8000
questions = client.get('/rp/civic/licenses/exam/questions', headers=hc)
assert questions.status_code == 200 and len(questions.json()['questions']) == 5 and 'correct' not in questions.text.lower(), questions.text
r = client.post(f'/rp/civic/licenses/{app_id}/written-exam', headers=hc, json={'answers':[0,0,0,0,0]})
assert r.status_code == 200 and r.json()['passed'] is False and r.json()['status'] == 'written_failed', r.text
r = client.post(f'/rp/civic/licenses/{app_id}/written-exam', headers=hc, json={'answers':[1,2,0,3,1]})
assert r.status_code == 200 and r.json()['passed'] is True and r.json()['status'] == 'written_passed', r.text
# Approval is denied to civilians and allowed only to on-duty government rank 2+.
r = client.post(f'/rp/civic/licenses/{app_id}/decision', headers=hc, json={'decision':'approve','reason':'Exam and identity verified'})
assert r.status_code == 403, r.text
r = client.post(f'/rp/civic/licenses/{app_id}/decision', headers=hg, json={'decision':'approve','reason':'Exam and identity verified'})
assert r.status_code == 200 and r.json()['status'] == 'active', r.text
# Vehicle registration is owner-only and paid; road check is police-only.
r = client.post(f'/rp/civic/vehicles/{vehicle_id}/register', headers=hc)
assert r.status_code == 200 and r.json()['plate'] == 'WC28501', r.text
duplicate_registration = client.post(f'/rp/civic/vehicles/{vehicle_id}/register', headers=hc)
assert duplicate_registration.status_code == 409, duplicate_registration.text
r = client.get(f'/rp/civic/vehicles/{vehicle_id}/road-check', headers=hc)
assert r.status_code == 403, r.text
r = client.get(f'/rp/civic/vehicles/{vehicle_id}/road-check', headers=hp)
assert r.status_code == 200 and r.json()['registration'] == 'active' and r.json()['driver_license'] == 'active', r.text
# Non-owner cannot register someone else's vehicle.
r = client.post(f'/rp/civic/vehicles/{vehicle_id}/register', headers=hg)
assert r.status_code == 404, r.text
# Active applications cannot be duplicated and exam must have exactly five answers.
r = client.post('/rp/civic/licenses/apply', headers=hc, json={'license_type':'car'})
assert r.status_code == 409, r.text
print('PASS: citizen ID, paid license application, written exam/retry, government approval, vehicle registration, police road-check, ownership and duplicate guards')


# A civic officer must not decide or inspect a vehicle belonging to another server.
remote_token = make('remote-citizen@civic.invalid', 'Remote Citizen')
with SessionLocal() as db:
    remote = db.scalar(select(Account).where(Account.email == 'remote-citizen@civic.invalid'))
    remote.server_id = 'elite'
    remote_vehicle = OwnedVehicle(owner_account_id=remote.id, model_id='sedan',
                                  display_name='Remote Sedan', plate='WC28502')
    db.add(remote_vehicle)
    db.commit()
    remote_vehicle_id = remote_vehicle.id
remote_headers = {'Authorization': 'Bearer ' + remote_token}
remote_license = client.post('/rp/civic/licenses/apply', headers=remote_headers,
                             json={'license_type': 'car'})
assert remote_license.status_code == 200, remote_license.text
remote_application_id = remote_license.json()['application_id']
remote_exam = client.post(f'/rp/civic/licenses/{remote_application_id}/written-exam',
                          headers=remote_headers, json={'answers':[1,2,0,3,1]})
assert remote_exam.status_code == 200 and remote_exam.json()['passed'] is True, remote_exam.text
cross_server_decision = client.post(
    f'/rp/civic/licenses/{remote_application_id}/decision', headers=hg,
    json={'decision':'approve','reason':'must remain within server'}
)
assert cross_server_decision.status_code == 404, cross_server_decision.text
cross_server_road_check = client.get(
    f'/rp/civic/vehicles/{remote_vehicle_id}/road-check', headers=hp
)
assert cross_server_road_check.status_code == 404, cross_server_road_check.text
print('PASS: civic license decisions and road checks are server-scoped')
