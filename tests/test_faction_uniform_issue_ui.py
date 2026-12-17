from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
panel = (ROOT / "scripts/ui/faction_roster_panel.gd").read_text(encoding="utf-8")
api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
backend = (ROOT / "backend/app/faction_command_v40.py").read_text(encoding="utf-8")

assert 'استلام الزي الرسمي للفصيل' in panel
assert 'uniform_button.pressed.connect(_issue_official_uniform)' in panel
assert 'func _issue_official_uniform() -> void:' in panel
assert 'ApiClient.refresh_v40_official_uniform(true)' in panel
assert 'operation == "v40_uniform_refresh"' in panel
assert 'ApiClient.fetch_v40_faction_profile()' in panel
assert 'uniform_status_label.text = "الزي المعتمد:' in panel
assert 'operation == "v40_faction_profile"' in panel
assert '"/v40/factions/uniform/refresh"' in api
assert 'if not row.on_duty: raise HTTPException(403' in backend
assert 'official_uniform_payload(row.faction_id, row.rank, uid, assignment, mission, True, False)' in backend
assert 'FactionActionLog' in backend and '"uniform.issue"' in backend

print("Faction uniform issue UI contract checks passed.")
