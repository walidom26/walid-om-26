"""V27 faction facility and fleet authorization integration checks."""
import os, tempfile, time
from pathlib import Path
_tmp=tempfile.TemporaryDirectory()
os.environ['DATABASE_URL']='sqlite:///'+str(Path(_tmp.name)/'factions.db')
os.environ['JWT_SECRET']='test-only-faction-secret-000000000000000000'
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from app.main import app, SessionLocal, Account, Profile, FactionMembership, FactionMemberUnit, FactionVehiclePermit, FactionPayrollProgress, V23FactionTraining, _v100_civic

client=TestClient(app)
r=client.post('/auth/register',json={'email':'faction@test.invalid','password':'FactionPass!123','display_name':'FactionTest'})
assert r.status_code==200, r.text
token=r.json()['access_token']; h={'Authorization':'Bearer '+token}
with SessionLocal() as db:
    account=db.scalar(select(Account).where(Account.email=='faction@test.invalid'))
    db.add(FactionMembership(account_id=account.id,faction_id='police',rank=5,on_duty=True))
    db.add(FactionMemberUnit(account_id=account.id,unit_id='general'))
    db.add(_v100_civic["CivicLicense"](account_id=account.id, license_type="driving",
        issued_at=1_800_000_000, training_session_id=0))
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
assert client.post('/v27/factions/vehicles/return',headers=h,json={'lease_token':lease_token}).status_code==200
assert client.post('/v27/factions/vehicles/return',headers=h,json={'lease_token':lease_token}).status_code==404
# Unit-bound SWAT fleet requires both the SWAT unit and a passed qualification.
with SessionLocal() as db:
    m=db.get(FactionMembership,account.id); m.rank=7
    u=db.get(FactionMemberUnit,account.id); u.unit_id='swat'
    db.commit()
assert client.post('/v27/factions/vehicles/checkout',headers=h,json={'model_id':'swat_van'}).status_code==403
# A faction commander can manage only lower-ranked members while on duty.
target_response=client.post('/auth/register',json={'email':'junior@test.invalid','password':'JuniorPass!123','display_name':'Junior'})
assert target_response.status_code==200
target_account_id=int(target_response.json()['account_id'])
with SessionLocal() as db:
    junior_profile=db.get(Profile,target_account_id)
    assert junior_profile is not None
    junior_profile.level=10
    db.add(_v100_civic["CivicIdentityCard"](account_id=target_account_id,
        card_number=f"WC-V27-{target_account_id:08d}", display_name=junior_profile.display_name,
        signature=junior_profile.display_name, issued_at=int(time.time())))
    for license_type in ("driving","weapon"):
        db.add(_v100_civic["CivicLicense"](account_id=target_account_id,
            license_type=license_type, issued_at=int(time.time()), training_session_id=0))
    leader=db.get(FactionMembership,account.id); leader.rank=11; leader.on_duty=True
    db.add(FactionMembership(account_id=target_account_id,faction_id='police',rank=1,on_duty=False))
    # The member starts at public rank 0 (legacy storage rank 1). Seed the
    # exact V103 promotion evidence so this test exercises command authority,
    # rather than bypassing the progression gate added in V42.
    db.add(FactionPayrollProgress(account_id=target_account_id, faction_id='police',
        xp=6000, updated_at=1))
    ledger=Account.metadata.tables['v41_faction_service_point_ledger']
    db.execute(ledger.insert(), [
        {'task_id': target_account_id*1000+index+1, 'account_id': target_account_id,
         'faction_id': 'police', 'points': 10,
         'source': 'V103:test_unique_task_%d' % (1 if index == 2 else index+1),
         'created_at': index+1, 'rank_number': 0}
        for index in range(3)
    ])
    db.commit()
# The old V27 arbitrary-rank setter is retired for official factions, even
# for a high-ranking actor; command mutations must use V42 with a reason.
assert client.patch('/v27/factions/members/rank',headers=h,json={'account_id':target_account_id,'rank':2}).status_code==410
with SessionLocal() as db:
    db.get(FactionMembership,account.id).rank=12
    db.commit()
assert client.patch('/v27/factions/members/rank',headers=h,json={'account_id':target_account_id,'rank':2}).status_code==410
promotion=client.post('/v42/factions/members/promote',headers=h,json={
    'target_account_id':target_account_id,'reason':'Promotion after documented review'
})
assert promotion.status_code==200,promotion.text
promotion_result=promotion.json()
assert promotion_result['success'] is True
assert promotion_result['rank_number']==1
assert promotion_result['faction_xp']==6000
assert promotion_result['unique_tasks']==3 and promotion_result['unique_task_types']==2
with SessionLocal() as db:
    # Storage keeps rank values one-based while the public rank is zero-based.
    assert db.get(FactionMembership,target_account_id).rank==2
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
    db.add(_v100_civic["CivicLicense"](account_id=guard_account.id, license_type="driving",
        issued_at=1_800_000_000, training_session_id=0))
    db.commit()
assert client.post('/v27/factions/vehicles/checkout',headers=gh,json={'model_id':'guard_armored'}).status_code==403
with SessionLocal() as db:
    db.add(FactionVehiclePermit(account_id=guard_account.id,vehicle_class='armored',granted_by=account.id,expires_at=9999999999,active=True))
    db.commit()
armored=client.post('/v27/factions/vehicles/checkout',headers=gh,json={'model_id':'guard_armored'})
assert armored.status_code==200,armored.text
assert client.post('/v27/factions/vehicles/return',headers=gh,json={'lease_token':armored.json()['lease_token']}).status_code==200
print('PASS: faction facilities, rank-based room access, command rank/unit management, duty-gated fleet checkout, duplicate prevention, lease return, SWAT qualification, real gang/court membership and Guard armored-vehicle permit')
