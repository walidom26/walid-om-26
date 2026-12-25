"""Static regression tests for unique API result dispatch in the main scene."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")

start = main.index("func _on_api_request_finished(")
end = main.find("\nfunc ", start + 10)
dispatch = main[start:end if end >= 0 else len(main)]

case_lines = re.findall(r'^        ((?:"[^"]+"\s*,?\s*)+):\s*$', dispatch, flags=re.MULTILINE)
labels = [label for line in case_lines for label in re.findall(r'"([^"]+)"', line)]
duplicates = sorted({label for label in labels if labels.count(label) > 1})
assert not duplicates, f"Duplicate API result handlers shadow later branches: {duplicates}"

roster_start = dispatch.index('        "v27_faction_roster":')
roster_end = dispatch.find("\n        \"", roster_start + 12)
roster_handler = dispatch[roster_start:roster_end]
assert "if pending_faction_command_panel:" in roster_handler
assert "_show_faction_command_panel(payload)" in roster_handler
assert "else:" in roster_handler
assert "_show_army_roster(payload)" in roster_handler

vehicle_start = dispatch.index('        "v27_faction_vehicle_return":')
vehicle_end = dispatch.find("\n        \"", vehicle_start + 12)
vehicle_handler = dispatch[vehicle_start:vehicle_end]
assert "_clear_faction_vehicle_after_server_return()" in vehicle_handler
assert "ApiClient.fetch_v27_faction_fleet()" in vehicle_handler

assert dispatch.count('"v27_faction_tasks":') == 1
print("PASS: API result dispatch has no duplicate keys or shadowed handlers")
print("PASS: faction roster opens the correct leadership/army view")
print("PASS: faction vehicle return clears the local vehicle and refreshes the fleet")


# V27 faction facilities endpoint must be registered exactly once; duplicate FastAPI
# decorators silently shadow the intended handler and make the API surface ambiguous.
v27_source = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
assert v27_source.count('@app.get("/v27/factions/facilities")') == 1, \
    "V27 faction facilities route is registered more than once"
print("PASS: V27 faction facilities route is registered exactly once")
