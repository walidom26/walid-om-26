"""V68 is wired into the live client, backend and combat authority."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
backend_main = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
armory = (ROOT / "backend/app/faction_armory_v68.py").read_text(encoding="utf-8")
combat = (ROOT / "backend/app/v24_systems.py").read_text(encoding="utf-8")
api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
ui = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")

assert "from app.faction_armory_v68 import register_v68_armory" in backend_main
assert 'register_v68_armory(app, {' in backend_main
assert backend_main.index("register_v68_armory(app") < backend_main.index("register_v24(app")
for dependency in (
    '"Base": Base', '"engine": engine', '"current_account": current_account',
    '"db_dep": db_dep', '"serialized_write_db_dep": serialized_write_db_dep',
    '"FactionMembership": FactionMembership', '"FactionActionLog": FactionActionLog',
):
    assert dependency in backend_main[backend_main.index("register_v68_armory(app"):backend_main.index("})", backend_main.index("register_v68_armory(app"))]

assert 'FACTIONS = {"police", "army", "republican_guard"}' in armory
assert 'if not member.on_duty:' in armory
assert '@app.get("/factions/armory")' in armory
assert '@app.post("/factions/armory/collect-all")' in armory
assert 'UniqueConstraint("account_id", "faction_id", "item_id"' in armory
assert '"unlimited_accumulation": True' in armory

assert '"sidearm": ("pistol_standard", "pistol_ammo")' in combat
assert '"smg": ("smg_advanced", "smg_ammo")' in combat
assert '"m4": ("m4", "m4_ammo")' in combat
assert '"akm": ("akm", "akm_ammo")' in combat
assert 'FROM faction_armory_assets' in combat
assert "يجب أن تكون في الخدمة لاستخدام مستودع عتاد الفصيل" in combat
assert "السلاح غير مستلم أو غير متاح لرتبتك في مستودع الفصيل" in combat
assert "لا توجد ذخيرة في مستودع الفصيل؛ استخدم زر جمع كل الذخيرة" in combat

assert 'func fetch_v68_faction_armory()' in api
assert 'func collect_all_v68_faction_armory()' in api
assert '"/factions/armory/collect-all"' in api
assert '"v68_faction_armory": _show_v68_faction_armory(payload)' in main
assert '"v68_faction_armory_collect_all":' in main
assert "func _show_v68_faction_armory(payload: Dictionary)" in main
assert "جمع كل الأسلحة والذخيرة والعتاد المتاح" in main
assert "ApiClient.fetch_v68_faction_armory()" in ui

print("PASS: V68 faction armory is registered and connected to Godot UI and V24 combat.")
