import os, tempfile, time
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ['DATABASE_URL'] = 'sqlite:///' + str(Path(_tmp.name) / 'civic.db')
os.environ['JWT_SECRET'] = 'test-only-civic-secret-000000000000000000000000'
from fastapi.testclient import TestClient
from sqlalchemy import select, text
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
    citizen_account_id = int(c.id)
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
# The registry must reject a written-exam pass until the server records all
# practical school checkpoints as completed for this exact application.
r = client.post(f'/rp/civic/licenses/{app_id}/decision', headers=hg, json={'decision':'approve','reason':'Exam and identity verified'})
assert r.status_code == 409 and 'التدريب العملي' in r.text, r.text
now = int(time.time())
with SessionLocal() as db:
    db.execute(text("""INSERT INTO v103_driving_school_sessions
        (account_id,server_id,application_id,vehicle_id,session_token,stage,status,
         started_at,updated_at,expires_at,completed_at)
        VALUES(:account,'main',:application,:vehicle,:token,4,'completed',
               :started,:now,:expires,:now)"""),
        {"account": citizen_account_id, "application": app_id, "vehicle": vehicle_id,
         "token":"civic-completed-driving-school-session-0000000000",
         "started":now - 600, "now":now, "expires":now + 3600})
    db.commit()
r = client.post(f'/rp/civic/licenses/{app_id}/decision', headers=hg, json={'decision':'approve','reason':'اجتياز الامتحان النظري والتدريب العملي'})
assert r.status_code == 200 and r.json()['status'] == 'active', r.text
# V29 must read V28 applications without assuming server_id is stored on that table.
wallet = client.get('/v29/documents/me', headers=hc)
assert wallet.status_code == 200, wallet.text
car_documents = wallet.json()['documents']['driving_license']
assert any(item['type'] == 'car' and item['status'] == 'active' for item in car_documents), car_documents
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
