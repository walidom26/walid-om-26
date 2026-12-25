#!/usr/bin/env python3
"""Static UI contracts for server-authoritative faction leave workflows."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
ems = (ROOT / "scripts/systems/ems_hospital.gd").read_text(encoding="utf-8")
workflow = (ROOT / ".github/workflows/android-build.yml").read_text(encoding="utf-8")
leave_workflow = (ROOT / ".github/workflows/faction-leave-integrity.yml").read_text(encoding="utf-8")

# Republican Guard HQ: requests carry a reason and one of the agreed durations.
guard_start = main.index("func _show_guard_duty_training_window()")
guard_end = main.index("func _show_guard_vehicle_window()", guard_start)
guard_ui = main[guard_start:guard_end]
assert 'leave_reason.placeholder_text = "سبب الإجازة (5 أحرف على الأقل)"' in guard_ui
assert 'leave_duration.add_item("12 ساعة", 12)' in guard_ui
assert 'leave_duration.add_item("24 ساعة", 24)' in guard_ui
assert 'leave_duration.add_item("3 أيام", 72)' in guard_ui
assert "ApiClient.request_faction_leave(leave_reason.text.strip_edges(), leave_duration.get_selected_id())" in guard_ui
assert "ApiClient.fetch_faction_leave_status()" in guard_ui
assert "ApiClient.fetch_pending_faction_leaves()" in guard_ui
assert "leave_reason.text.strip_edges().length() < 5" in guard_ui

# EMS: official leave uses the shared server API, not the local HR toggle.
ems_start = ems.index('    _button(box, "منح إجازة / عودة من الإجازة", _leave)')
ems_end = ems.index('    _button(box, "سجل المناوبات والمهام", _show_records)', ems_start)
ems_ui = ems[ems_start:ems_end]
assert 'server_leave_duration.add_item("12 ساعة", 12)' in ems_ui
assert 'server_leave_duration.add_item("24 ساعة", 24)' in ems_ui
assert 'server_leave_duration.add_item("3 أيام", 72)' in ems_ui
assert "ApiClient.request_faction_leave(server_leave_reason.text.strip_edges(), server_leave_duration.get_selected_id())" in ems_ui
assert "ApiClient.fetch_faction_leave_status()" in ems_ui
assert "ApiClient.fetch_pending_faction_leaves()" in ems_ui
assert "server_leave_reason.text.strip_edges().length() < 5" in ems_ui

assert "duration_hours not in [12, 24, 72]" in api

# Keep the regression check inside the Android/production static-integrity gate.
assert "python tests/test_faction_leave_ui.py" in workflow
print("PASS: Guard and EMS leave requests use server-authoritative 12h/24h/72h durations")
print("PASS: reasons are validated and members can refresh leave status")
print("PASS: leadership pending-review access is wired for both faction panels")

# All four official factions share exactly one authoritative leave-result handler.
assert main.count('        "faction_leave_request":') == 1
assert main.count('        "faction_leave_status":') == 1
leave_start = main.index('        "faction_leave_request":')
leave_end = main.index('        "transfer":', leave_start)
leave_handler = main[leave_start:leave_end]
assert 'ApiClient.fetch_faction_leave_status()' in leave_handler
assert 'GameCore.profile.faction_on_leave = leave_is_active' in leave_handler
assert 'if leave_faction_id == "police":' in leave_handler
assert 'GameCore.profile.leave_ends_at = int(payload.get("ends_at", 0)) if leave_is_active else 0' in leave_handler
print("PASS: leave request refreshes status and the same handler updates police, army, EMS and Republican Guard")

# Police leave UI offers only backend-supported durations and validates the reason.
police_leave_start = main.index("func _show_police_duty_actions()")
police_leave_end = main.index("func _show_faction_leave_requests", police_leave_start)
police_leave_ui = main[police_leave_start:police_leave_end]
assert "var leave_duration := OptionButton.new()" in police_leave_ui
assert 'leave_duration.add_item("12 ساعة", 12)' in police_leave_ui
assert 'leave_duration.add_item("24 ساعة", 24)' in police_leave_ui
assert 'leave_duration.add_item("3 أيام", 72)' in police_leave_ui
assert "leave_reason.text.strip_edges().length() < 5" in police_leave_ui
assert "leave_duration.get_selected_id()" in police_leave_ui
assert "int(leave_duration.value)" not in police_leave_ui
print("PASS: Police leave UI only submits 12h/24h/72h and rejects empty reasons before closing")

assert "backend/tests/test_faction_leave_all_factions.py" in leave_workflow
assert "python -m pytest -q tests/test_faction_leave_all_factions.py" in leave_workflow
print("PASS: dedicated faction leave workflow runs the four-faction lifecycle regression")
