"""V27 faction facility and fleet authorization integration checks."""
import os, tempfile, time
from pathlib import Path
_tmp=tempfile.TemporaryDirectory()
os.environ['DATABASE_URL']='sqlite:///'+str(Path(_tmp.name)/'factions.db')
os.environ['JWT_SECRET']='test-only-faction-secret-000000000000000000'
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from app.main import app, Base, SessionLocal, Account, FactionVehicleLease, FactionMembership, FactionMemberUnit, FactionVehiclePermit, V23FactionTraining, FactionPayrollProgress, live_world

client=TestClient(app, client=("127.0.0.27", 8000))
r=client.post('/auth/register',json={'email':'faction@test.invalid','password':'FactionPass!123','display_name':'FactionTest'})
assert r.status_code==200, r.text
token=r.json()['access_token']; h={'Authorization':'Bearer '+token}
with SessionLocal() as db:
    account=db.scalar(select(Account).where(Account.email=='faction@test.invalid'))
    db.add(FactionMembership(account_id=account.id,faction_id='police',rank=5,on_duty=True))
    db.add(FactionMemberUnit(account_id=account.id,unit_id='general'))
    db.commit()
catalog=client.get('/v27/factions/catalog')
assert catalog.status_code==200 and len(catalog.json()['factions'])==8
assert len(catalog.json()['factions']['police']['ranks'])==14
for faction_id in ('police','army','republican_guard','ems'):
    definition=catalog.json()['factions'][faction_id]
    assert len(definition['ranks'])==14
assert catalog.json()['swat']['parent']=='police'
cat=client.get('/v27/factions/facilities')
assert cat.status_code==200 and set(cat.json()['facilities'])=={'police','army','republican_guard','ems','government','mechanic','taxi','media'}
assert 'V73' in cat.json()['gang_facility_status']
access=client.get('/v27/factions/facility/police',headers=h)
assert access.status_code==200 and access.json()['facility']=='مجمّع قيادة الشرطة'
rooms={x['id']:x for x in access.json()['rooms']}
assert rooms['public_lobby']['allowed'] is True
assert rooms['chief_office']['allowed'] is False
fleet=client.get('/v27/factions/fleet',headers=h)
assert fleet.status_code==200 and any(v['model_id']=='police_sedan' and v['available_to_member'] for v in fleet.json()['vehicles'])
checkout=client.post('/v27/factions/vehicles/checkout',headers=h,json={'model_id':'police_sedan'})
assert checkout.status_code==200,checkout.text
assert client.post('/v27/factions/vehicles/checkout',headers=h,json={'model_id':'police_sedan'}).status_code==409
active=client.get('/v27/factions/fleet',headers=h).json()['active_checkout']
assert active and active['model_id']=='police_sedan'
lease_token=checkout.json()['lease_token']
assert len(lease_token)==48
telemetry=client.post('/v100/fleet/telemetry',headers=h,json={'lease_token':lease_token,'x':12.0,'y':0.0,'z':8.0,'heading':0.0,'speed':0.0})
assert telemetry.status_code==200 and telemetry.json()['baseline'] is True,telemetry.text
assert client.post('/v27/factions/vehicles/return',headers=h,json={'lease_token':lease_token}).status_code==200
replayed_return=client.post('/v27/factions/vehicles/return',headers=h,json={'lease_token':lease_token})
assert replayed_return.status_code==200 and replayed_return.json().get('replayed') is True
# Unit-bound SWAT fleet requires both the SWAT unit and a passed qualification.
with SessionLocal() as db:
    m=db.get(FactionMembership,account.id); m.rank=7
    u=db.get(FactionMemberUnit,account.id); u.unit_id='swat'
    db.commit()
assert client.post('/v27/factions/vehicles/checkout',headers=h,json={'model_id':'swat_van'}).status_code==403
# A faction commander can manage only lower-ranked members while on duty.
target_response=client.post('/auth/register',json={'email':'junior@test.invalid','password':'JuniorPass!123','display_name':'Junior'})
assert target_response.status_code==200
target_account_id=int(target_response.json().get('account_id') or target_response.json().get('account', {}).get('id', 0))
assert target_account_id > 0
with SessionLocal() as db:
    db.add(FactionPayrollProgress(account_id=target_account_id, faction_id='police', xp=6000, updated_at=1))
    service_ledger = Account.metadata.tables['v41_faction_service_point_ledger']
    db.execute(service_ledger.insert(), [
        {'task_id': target_account_id * 1000 + 1, 'account_id': target_account_id,
         'faction_id': 'police', 'points': 40, 'source': 'V103:promotion_patrol_a',
         'created_at': 1, 'rank_number': 0},
        {'task_id': target_account_id * 1000 + 2, 'account_id': target_account_id,
         'faction_id': 'police', 'points': 40, 'source': 'V103:promotion_patrol_a',
         'created_at': 2, 'rank_number': 0},
        {'task_id': target_account_id * 1000 + 3, 'account_id': target_account_id,
         'faction_id': 'police', 'points': 40, 'source': 'V103:promotion_patrol_b',
         'created_at': 3, 'rank_number': 0},
    ])
    leader=db.get(FactionMembership,account.id); leader.rank=11; leader.on_duty=True
    db.add(FactionMembership(account_id=target_account_id,faction_id='police',rank=1,on_duty=False))
    db.commit()
# The old V27 arbitrary-rank setter is retired for official factions, even
# for a high-ranking actor; command mutations must use V42 with a reason.
assert client.patch('/v27/factions/members/rank',headers=h,json={'account_id':target_account_id,'rank':2}).status_code==410
with SessionLocal() as db:
    db.get(FactionMembership,account.id).rank=12
    db.commit()
assert client.patch('/v27/factions/members/rank',headers=h,json={'account_id':target_account_id,'rank':2}).status_code==410
assert client.post('/v42/factions/members/promote',headers=h,json={
    'target_account_id':target_account_id,'reason':'Promotion after documented review'
}).status_code==200
# Regression: a deputy cannot use the legacy endpoint to push rank 10 to 11.
with SessionLocal() as db:
    db.get(FactionMembership,account.id).rank=13
    db.get(FactionMembership,target_account_id).rank=11
    db.commit()
assert client.patch('/v27/factions/members/rank',headers=h,json={'account_id':target_account_id,'rank':12}).status_code==410
assert client.post('/v42/factions/members/promote',headers=h,json={
    'target_account_id':target_account_id,'reason':'Deputy limit must be enforced'
}).status_code==403
with SessionLocal() as db:
    db.get(FactionMembership,target_account_id).rank=2
    db.get(FactionMembership,account.id).rank=12
    db.commit()
assert client.patch('/v27/factions/members/unit',headers=h,json={'account_id':target_account_id,'unit_id':'traffic'}).status_code==200
# Specialist police teams are distinct command assignments with rank-band enforcement.
with SessionLocal() as db:
    junior=db.get(FactionMembership,target_account_id); junior.rank=5
    db.commit()
assert client.patch('/v27/factions/members/unit',headers=h,json={'account_id':target_account_id,'unit_id':'fto'}).status_code==200
assert client.get('/factions/membership',headers={'Authorization':'Bearer '+target_response.json()['access_token']}).json()['unit_id']=='fto'
assert client.patch('/v27/factions/members/unit',headers=h,json={'account_id':target_account_id,'unit_id':'swat'}).status_code==400
with SessionLocal() as db:
    junior=db.get(FactionMembership,target_account_id); junior.rank=7
    db.commit()
assert client.patch('/v27/factions/members/unit',headers=h,json={'account_id':target_account_id,'unit_id':'swat'}).status_code==200
assert client.patch('/v27/factions/members/unit',headers=h,json={'account_id':target_account_id,'unit_id':'ufs'}).status_code==400
with SessionLocal() as db:
    junior=db.get(FactionMembership,target_account_id); junior.rank=9
    db.commit()
assert client.patch('/v27/factions/members/unit',headers=h,json={'account_id':target_account_id,'unit_id':'ufs'}).status_code==200
# Official police rank changes must use the audited V42 command API.
assert client.patch('/v27/factions/members/rank',headers=h,json={'account_id':target_account_id,'rank':13}).status_code==410
# Legacy V27 gang rooms are retired; all gang HQ entry and private-room
# authorization must use the server-assigned V73/V85 session system.
gang=client.get('/v27/factions/facility/gang',headers=h)
assert gang.status_code==410, gang.text
with SessionLocal() as db:
    db.execute(text("INSERT INTO v24_court_roles(account_id,role,license_no,active) VALUES(:a,'judge','J-TEST-01',1)"),{'a':account.id})
    db.commit()
gov=client.get('/v27/factions/facility/government',headers=h)
assert gov.status_code==200 and gov.json()['membership_source']=='v24_court_roles'
assert next(x for x in gov.json()['rooms'] if x['id']=='judge_chambers')['allowed'] is True
# Armored Guard fleet is denied until the required course and explicit command permit exist.
guard_response=client.post('/auth/register',json={'email':'guard@test.invalid','password':'GuardPass!123','display_name':'GuardTest'})
assert guard_response.status_code==200
guard_token=guard_response.json()['access_token']; gh={'Authorization':'Bearer '+guard_token}
with SessionLocal() as db:
    guard_account=db.scalar(select(Account).where(Account.email=='guard@test.invalid'))
    db.add(FactionMembership(account_id=guard_account.id,faction_id='republican_guard',rank=10,on_duty=True))
    db.add(FactionMemberUnit(account_id=guard_account.id,unit_id='heavy_vehicles'))
    db.add(V23FactionTraining(account_id=guard_account.id,faction_id='republican_guard',course_id='guard_security',score=3,passed=True))
    db.commit()
assert client.post('/v27/factions/vehicles/checkout',headers=gh,json={'model_id':'guard_armored'}).status_code==403
with SessionLocal() as db:
    db.add(FactionVehiclePermit(account_id=guard_account.id,vehicle_class='armored',granted_by=account.id,expires_at=9999999999,active=True))
    db.commit()
armored=client.post('/v27/factions/vehicles/checkout',headers=gh,json={'model_id':'guard_armored'})
assert armored.status_code==200,armored.text
with SessionLocal() as db:
    lease=db.scalar(select(FactionVehicleLease).where(FactionVehicleLease.lease_token==armored.json()['lease_token']))
    telemetry=Base.metadata.tables['v100_faction_fleet_telemetry']
    db.execute(telemetry.insert().values(lease_id=lease.id,account_id=guard_account.id,faction_id='republican_guard',model_id='guard_armored',x=0,y=0,z=0,heading=0,speed=0,fuel_percent=100,health=1000,odometer_m=0,last_state_at=int(time.time()),last_damage_at=0))
    db.commit()
assert client.post('/v27/factions/vehicles/return',headers=gh,json={'lease_token':armored.json()['lease_token']}).status_code==200
print('PASS: faction facilities, rank-based room access, command rank/unit management, duty-gated fleet checkout, duplicate prevention, lease return, SWAT qualification, real gang/court membership and Guard armored-vehicle permit')


# EMS emergency response fleet uses an actual catalogued fire engine with strict rank/unit/course gates.
ems_response=client.post('/auth/register',json={'email':'ems-fleet@test.invalid','password':'EmsFleetPass!123','display_name':'EmsFleet'})
assert ems_response.status_code==200, ems_response.text
eh={'Authorization':'Bearer '+ems_response.json()['access_token']}
with SessionLocal() as db:
    ems_account=db.scalar(select(Account).where(Account.email=='ems-fleet@test.invalid'))
    db.add(FactionMembership(account_id=ems_account.id,faction_id='ems',rank=6,on_duty=True))
    db.add(FactionMemberUnit(account_id=ems_account.id,unit_id='emergency'))
    db.commit()
ems_fleet=client.get('/v27/factions/fleet',headers=eh)
assert ems_fleet.status_code==200, ems_fleet.text
fire_engine=next(v for v in ems_fleet.json()['vehicles'] if v['model_id']=='fire_engine')
assert fire_engine['available_to_member'] is False
assert client.post('/v27/factions/vehicles/checkout',headers=eh,json={'model_id':'fire_engine'}).status_code==403
with SessionLocal() as db:
    db.add(V23FactionTraining(account_id=ems_account.id,faction_id='ems',course_id='ems_advanced',score=3,passed=True))
    db.commit()
# Passing the course is not enough while assigned to a non-response unit.
with SessionLocal() as db:
    db.get(FactionMemberUnit,ems_account.id).unit_id='triage'
    db.commit()
assert client.post('/v27/factions/vehicles/checkout',headers=eh,json={'model_id':'fire_engine'}).status_code==403
with SessionLocal() as db:
    db.get(FactionMemberUnit,ems_account.id).unit_id='emergency'
    db.commit()
ems_fleet=client.get('/v27/factions/fleet',headers=eh)
fire_engine=next(v for v in ems_fleet.json()['vehicles'] if v['model_id']=='fire_engine')
assert fire_engine['available_to_member'] is True
fire_checkout=client.post('/v27/factions/vehicles/checkout',headers=eh,json={'model_id':'fire_engine'})
assert fire_checkout.status_code==200, fire_checkout.text
assert fire_checkout.json()['model_id']=='fire_engine'
assert client.post('/v27/factions/vehicles/return',headers=eh,json={'lease_token':fire_checkout.json()['lease_token']}).status_code==200
catalog_models={v['id']:v for v in __import__('json').loads((Path(__file__).resolve().parents[2]/'data/vehicles_catalog.json').read_text(encoding='utf-8'))['models']}
assert catalog_models['fire_engine']['faction']=='ems'
print('PASS: EMS fire engine is catalogued, displayed rank 5 (stored rank 6), emergency-unit and advanced-course gated, and checked out/returned through the server.')


# V289: room access also requires a live, server-authoritative world pose
# inside the matching exterior HQ approach area.
FACTION_HQ_APPROACHES = {
    "police": (-2800.0, 2800.0),
    "army": (-2800.0, -2800.0),
    "republican_guard": (2750.0, -4075.0),
    "ems": (90.0, -1362.0),
}

def _set_authoritative_test_pose(account_id, faction_id, x=None, z=None):
    assert faction_id in FACTION_HQ_APPROACHES
    center_x, center_z = FACTION_HQ_APPROACHES[faction_id]
    with SessionLocal() as db:
        member_account = db.get(Account, account_id)
        assert member_account is not None
        server_id = str(member_account.server_id or "main")
    room = f"{server_id}:faction-room-test-{account_id}"
    ws = object()
    live_world.rooms.setdefault(room, {})[account_id] = {
        "ws": ws,
        "state": {
            "x": center_x if x is None else float(x),
            "y": 0.15,
            "z": center_z if z is None else float(z),
            "heading": 0.0,
        },
    }
    live_world.by_account[account_id] = (room, ws)


# V287: server-side room authorization matrix for all four official factions.
def _register_room_member(email, faction_id, rank, unit_id):
    response = client.post('/auth/register',json={'email':email,'password':'RoomAccessPass!123','display_name':email.split('@')[0]})
    assert response.status_code==200, response.text
    headers={'Authorization':'Bearer '+response.json()['access_token']}
    with SessionLocal() as db:
        member_account=db.scalar(select(Account).where(Account.email==email))
        assert member_account is not None, f"registered account missing for {email}"
        account_id=member_account.id
        db.add(FactionMembership(account_id=account_id,faction_id=faction_id,rank=rank,on_duty=True))
        db.add(FactionMemberUnit(account_id=account_id,unit_id=unit_id))
        db.commit()
    _set_authoritative_test_pose(account_id, faction_id)
    return headers, account_id

def _room(headers, faction_id, room_id):
    response=client.post('/v27/factions/rooms/access',headers=headers,json={'faction_id':faction_id,'room_id':room_id})
    assert response.status_code==200,response.text
    return response.json()

citizen_response=client.post('/auth/register',json={'email':'public-hospital-room@test.invalid','password':'RoomAccessPass!123','display_name':'HospitalGuest'})
assert citizen_response.status_code==200,citizen_response.text
citizen_headers={'Authorization':'Bearer '+citizen_response.json()['access_token']}
with SessionLocal() as db:
    citizen_account=db.scalar(select(Account).where(Account.email=='public-hospital-room@test.invalid'))
    assert citizen_account is not None
    citizen_account_id=citizen_account.id
# Public rooms do not require faction membership, but still require a live
# world session at the actual campus entrance; distance is server verified.
_set_authoritative_test_pose(citizen_account_id,'ems',0.0,0.0)
assert _room(citizen_headers,'ems','reception')['reason']=='outside_facility'
_set_authoritative_test_pose(citizen_account_id,'ems')
assert _room(citizen_headers,'ems','reception')['allowed'] is True
assert _room(citizen_headers,'ems','triage')['allowed'] is True
assert _room(citizen_headers,'ems','patient_ward')['allowed'] is True
assert _room(citizen_headers,'ems','medical_records')['allowed'] is False

police_rooms,police_room_id=_register_room_member('police-room-access@test.invalid','police',6,'general')
_set_authoritative_test_pose(police_room_id,'police',0.0,0.0)
assert _room(police_rooms,'police','investigation_lab')['reason']=='outside_facility'
_set_authoritative_test_pose(police_room_id,'police')
assert _room(police_rooms,'police','investigation_lab')['reason']=='wrong_unit'
assert _room(police_rooms,'army','operations_center')['reason']=='wrong_faction'
with SessionLocal() as db:
    db.get(FactionMemberUnit,police_room_id).unit_id='investigations'
    db.commit()
assert _room(police_rooms,'police','investigation_lab')['allowed'] is True
_set_authoritative_test_pose(police_room_id,'army')

army_rooms,army_room_id=_register_room_member('army-room-access@test.invalid','army',5,'infantry')
assert _room(army_rooms,'army','operations_center')['reason']=='wrong_unit'
assert _room(army_rooms,'republican_guard','civilian_cell')['reason']=='wrong_faction'
with SessionLocal() as db:
    db.get(FactionMemberUnit,army_room_id).unit_id='operations'
    db.commit()
assert _room(army_rooms,'army','operations_center')['allowed'] is True

guard_rooms,guard_room_id=_register_room_member('guard-room-access@test.invalid','republican_guard',5,'general')
assert _room(guard_rooms,'republican_guard','civilian_cell')['reason']=='wrong_unit'
assert _room(guard_rooms,'ems','medical_records')['reason']=='wrong_faction'
with SessionLocal() as db:
    db.get(FactionMemberUnit,guard_room_id).unit_id='operations'
    db.commit()
assert _room(guard_rooms,'republican_guard','civilian_cell')['allowed'] is True
assert _room(guard_rooms,'republican_guard','government_cell')['reason']=='rank_too_low'
with SessionLocal() as db:
    db.get(FactionMembership,guard_room_id).rank=9
    db.commit()
assert _room(guard_rooms,'republican_guard','government_cell')['allowed'] is True

ems_rank4,ems_rank4_id=_register_room_member('ems-room-rank4@test.invalid','ems',5,'emergency')
assert _room(ems_rank4,'ems','emergency')['reason']=='rank_too_low'
assert _room(ems_rank4,'ems','pharmacy')['allowed'] is True
ems_rank5,ems_rank5_id=_register_room_member('ems-room-rank5@test.invalid','ems',6,'general')
assert _room(ems_rank5,'ems','emergency')['reason']=='wrong_unit'
assert _room(ems_rank5,'police','investigation_lab')['reason']=='wrong_faction'
with SessionLocal() as db:
    db.get(FactionMemberUnit,ems_rank5_id).unit_id='emergency'
    db.commit()
assert _room(ems_rank5,'ems','emergency')['allowed'] is True

off_duty_member,off_duty_id=_register_room_member('off-duty-garage-room@test.invalid','police',1,'general')
with SessionLocal() as db:
    db.get(FactionMembership,off_duty_id).on_duty=False
    db.commit()
assert _room(off_duty_member,'police','fleet_garage')['allowed'] is True
assert _room(off_duty_member,'police','patrol_dispatch')['reason']=='off_duty'
print('PASS: room access enforces faction/rank/exact unit/on-duty across Police, Army, Guard and EMS; public care and off-duty vehicle return remain reachable.')
