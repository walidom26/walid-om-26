from pathlib import Path
import json
root=Path(__file__).resolve().parents[1]
backend=(root/'backend/app/factions_v27.py').read_text()
main=(root/'backend/app/main.py').read_text()
api=(root/'scripts/systems/api_client.gd').read_text()
ui=(root/'scripts/systems/player_experience_ui.gd').read_text()
main_gd=(root/'scripts/main.gd').read_text()
for route in ['/v27/factions/catalog','/v27/factions/roster','/v27/factions/members/rank','/v27/factions/members/unit','/v27/factions/facilities','/v27/factions/facility/{faction_id}','/v27/factions/fleet','/v27/factions/vehicles/checkout','/v27/factions/vehicles/return','/v27/factions/animation-catalog']:
    assert route in backend, f'missing route {route}'
assert 'register_v27(app, engine, Account, current_account, db_dep, globals())' in main
assert 'faction_id == "gang"' in backend and 'HTTPException(410' in backend
for faction in ['police','army','republican_guard','ems','government','mechanic','taxi','media']:
    assert f'"{faction}"' in backend
for method in ['fetch_v27_faction_catalog','fetch_v27_faction_roster','set_v27_faction_member_rank','set_v27_faction_member_unit','fetch_v27_faction_facilities','fetch_v27_faction_facility','fetch_v27_faction_fleet','checkout_v27_faction_vehicle','return_v27_faction_vehicle','fetch_v27_faction_animation_catalog']:
    assert f'func {method}' in api, f'missing client bridge {method}'
assert 'V27: عرض كتالوج جميع الفصائل والرتب' in ui
assert 'V27: عرض مقار الفصائل والغرف' in ui
assert 'V27: استلام مركبة الفصيل مع التحقق' in ui
assert 'V27: ترقية/تخفيض عضو (للقائد المخوّل)' in ui
assert 'V27: تعيين عضو إلى وحدة (للقائد المخوّل)' in ui
assert '"v27_faction_vehicle_checkout"' in main_gd
assert '"v27_faction_vehicle_return"' in main_gd
assert (root/'backend/migrations/V27_FACTION_OPERATIONS_SQLITE.sql').exists()
assert (root/'backend/migrations/V27_FACTION_OPERATIONS_POSTGRES.sql').exists()
vehicle_catalog=json.loads((root/'data/vehicles_catalog.json').read_text())
model_ids={row['id'] for row in vehicle_catalog['models']}
for model_id in ['police_sedan','police_suv','swat_van','army_suv','army_transport','guard_suv','guard_armored','ems_van','mechanic_tow','taxi_minivan']:
    assert model_id in model_ids, f'fleet vehicle has no project GLB: {model_id}'
print('PASS: V27 faction backend routes, app registration, eight official faction facilities plus retired legacy gang-route guard, Godot API bridge, phone controls and database migrations')
