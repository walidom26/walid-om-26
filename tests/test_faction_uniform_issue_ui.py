from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
panel = (ROOT / "scripts/ui/faction_roster_panel.gd").read_text(encoding="utf-8")
main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
backend = (ROOT / "backend/app/faction_command_v40.py").read_text(encoding="utf-8")

# Uniform is not a user-operated locker action: the authoritative profile is
# fetched with the roster and the main scene applies the server-derived look.
assert 'ApiClient.fetch_v40_faction_profile()' in panel
assert 'operation == "v40_faction_profile"' in panel
assert 'uniform_status_label.text = "الزي المعتمد:' in panel
assert 'استلام الزي الرسمي للفصيل' not in panel
assert 'func _issue_official_uniform()' not in panel
assert 'v40_faction_profile' in main and '_refresh_player_uniform()' in main
assert 'official_uniform_payload(row.faction_id, row.rank, uid, assignment, mission, bool(row.on_duty), bool(leave))' in backend
assert 'FactionLeave' in backend and 'on_leave' in backend
assert 'official_uniform_payload(row.faction_id, row.rank, uid, assignment, mission, bool(row.on_duty), bool(leave))' in backend

print("Faction automatic uniform profile contract checks passed.")
