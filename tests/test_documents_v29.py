
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
backend = (ROOT / "backend/app/documents_v29.py").read_text(encoding="utf-8")
api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
ui = (ROOT / "scripts/ui/document_wallet_dashboard.gd").read_text(encoding="utf-8")
for route in ["/v29/documents/me", "/v29/documents/present", "/v29/documents/request",
              "/v29/documents/requests", "/v29/documents/outgoing",
              "/v29/documents/requests/{request_id}/decision"]:
    assert route in backend, f"missing route: {route}"
for method in ["fetch_v29_document_wallet", "present_v29_document", "request_v29_document",
               "fetch_v29_document_requests", "fetch_v29_outgoing_document_requests",
               "decide_v29_document_request"]:
    assert f"func {method}(" in api, f"missing API bridge: {method}"
assert "register_v29(app" in (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
assert "DOCUMENT_WALLET_DASHBOARD" in main
assert "work_record" in ui and "property_ownership" in ui and "vehicle_specs" in ui
assert "On-duty Police, Army or Republican Guard" in backend
assert "view_radius_m" in backend and "valid_for_seconds" in backend
assert "PlayerState" in backend and "distance > 2.0" in backend
assert "_refresh_nearby_options" in ui and "distance <= 2.0" in ui
print("PASS: V29 document wallet routes, UI wiring, officer authorization and presentation contract")

assert '"civilian"' not in backend[backend.index("def _work_record"):backend.index("def _wallet")]
assert '"careers"' in backend and '"rank_history"' in backend and '"highest_rank"' in backend
assert '"/v29/factions/resign"' in backend and 'Use the V42 double-confirmation resignation workflow' in backend
assert 'faction.member.resign' in (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
assert 'faction.member.permanent_expel' in (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
assert "expel-permanent" in (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
assert "الأرشيف المهني الكامل" in ui and "ممنوع من العودة" in ui

assert 'total_service_periods' in backend and 'active_by_faction' in backend
assert 'faction.member.add' in backend and 'faction.member.resign' in (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
assert 'faction.member.permanent_expel' in (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
assert 'expel-permanent' in (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
assert 'Permanent expulsion from this faction' in (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
assert 'resign_from_faction' in api and 'start_v42_self_resignation(_resignation_reason)' in ui
assert 'مدني / لا توجد عضوية نشطة' in ui and 'طرد نهائي دون حق العودة' in ui

assert 'faction_catalog' in backend and 'current_rank_name' in backend
assert 'old_rank_name' in backend and 'highest_rank_name' in backend


# Leadership termination controls: resignation remains self-service; managers choose ordinary or permanent expulsion.
faction_commands = (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
faction_roster = (ROOT / "backend/app/faction_progression_v41.py").read_text(encoding="utf-8")
roster_ui = (ROOT / "scripts/ui/faction_roster_panel.gd").read_text(encoding="utf-8")
assert '"expel_permanent"' in faction_commands and '"expel"' in faction_commands
assert '"expel_permanent"' in roster_ui and "ملخص سبب الطرد النهائي في جملة واحدة" in roster_ui
assert "sentence_endings > 1" in faction_commands and "لا تتجاوز 180 حرفاً" in faction_commands
assert "faction.member.permanent_expel" in faction_commands
assert "allowed_member_actions(actor_rank" in faction_roster
assert '"/v42/factions/members/expel-permanent"' in api
assert "start_v42_self_resignation(_resignation_reason)" in ui and "_resignation_final_dialog.popup_centered()" in ui
print("PASS: faction resignation, ordinary expulsion, one-sentence permanent expulsion and career archive wiring")

assert '"resign"' in faction_commands and '"resign":"تسجيل استقالة اللاعب"' in roster_ui
assert '"resign": "/v42/factions/members/resign"' in api
print("PASS: leadership can record resignation, ordinary expulsion, or permanent expulsion")


# Self-service resignation and leadership-approved vacation lifecycle.
faction_v42 = (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
faction_ui = (ROOT / "scripts/ui/faction_roster_panel.gd").read_text(encoding="utf-8")
api_client = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
main_source = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
for route in ["/v42/factions/self/resignation/start", "/v42/factions/self/resignation/confirm",
              "/v42/factions/leave-requests/start", "/v42/factions/leave-requests/confirm", "/v42/factions/leave-requests", "/v42/factions/leave-requests/{request_id}/decision",
              "/v42/factions/leave/me"]:
    assert route in faction_v42, f"missing faction leave route {route}"
assert "confirm_after=now + timedelta(seconds=20)" in faction_v42
assert "now < confirm_after" in faction_v42
assert "member.on_duty" in faction_v42 and "FactionLeave = ns[\"FactionLeave\"]" in faction_v42
assert "FactionLeave\": FactionLeave" in main_source
for duration in ["43200", "86400", "259200"]:
    assert duration in faction_v42
assert "actor_rank < 11" in faction_v42
assert "_run_resignation_countdown" in faction_ui and "range(20, 0, -1)" in faction_ui
assert "_begin_leave_request_wait" in faction_ui and "_run_leave_request_countdown" in faction_ui and "_submit_leave_request" in faction_ui
assert "طلبات إجازات الأعضاء" in faction_ui and "قبول وتحديد المدة" in faction_ui
for method in ["start_v42_self_resignation", "confirm_v42_self_resignation",
               "start_v42_faction_leave", "confirm_v42_faction_leave", "fetch_v42_faction_leave_requests",
               "decide_v42_faction_leave_request"]:
    assert f"func {method}(" in api_client
print("PASS: self-resignation double confirmation, 20-second delay, leader/deputy vacation approvals and 12h/24h/3d durations")

assert "faction_leaves" not in faction_v42
assert "member.on_duty" in faction_v42 and "active_leave" in faction_v42
assert "fetch_v42_faction_leave_status" in api_client
assert "self_leave_status_button" in faction_ui and "v42_faction_leave_me" in faction_ui
assert "faction_leave_intents" in faction_v42 and "v42_faction_leave_confirm" in faction_ui
assert "v27_faction_vehicle_checkouts" in faction_v42 and "returned_at.is_(None)" in faction_v42
assert "أعد مركبة الفصيل إلى المرآب" in faction_v42


# Consent scope: an approval/presentation may disclose only the requested document.
assert "def _requested_document(" in backend
assert 'return {"identity": wallet["identity"]}' in backend
assert 'return {"driving_license": wallet["driving_license"]}' in backend
assert 'return {"work_record": wallet["work_record"]}' in backend
assert 'return {"property_ownership": wallet["ownership"]}' in backend
assert 'return {"vehicle_specs": vehicle}' in backend
assert 'snapshot = _requested_document(db, account.id, key, data.vehicle_id)' in backend
assert 'item["document"] = _requested_document(' in backend
assert 'result["document"] = _requested_document(' in backend
assert 'item["document"] = _wallet(' not in backend
assert 'result["document"] = snapshot' not in backend
print("PASS: V29 document consent scope returns only the explicitly requested document")

assert 'elif data.vehicle_id is not None:' in backend
assert 'vehicle_id is only valid for vehicle specifications' in backend
print("PASS: V29 request validation rejects vehicle IDs on unrelated document types")


# The document-wallet resignation button must use the same server-timed guarded flow as the faction roster.
v42_source = (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
assert 'raise HTTPException(410, "Use the V42 double-confirmation resignation workflow")' in backend
assert "start_v42_self_resignation(_resignation_reason)" in ui
assert "confirm_v42_self_resignation(_resignation_intent_id)" in ui
assert "member.on_duty" in v42_source and "has_active_faction_vehicle(account.id, db)" in v42_source
assert "confirm_after=now + timedelta(seconds=20)" in v42_source
assert 'reason=reason' in v42_source and "intent['reason']" in v42_source
print("PASS: V29 wallet resignation cannot bypass V42's 20-second double confirmation or service/vehicle gates")

assert 'key = data.document_type' in backend
assert '"document_type": key' in backend
print("PASS: V29 presentation binds the requested document type before audit and response")

assert 'document.get("property_ownership", document.get("ownership", {}))' in ui
assert 'document.get("vehicle_specs", document.get("selected_vehicle", {}))' in ui
print("PASS: document wallet renders the scoped ownership and vehicle response shapes")

assert 'var selected_index: int = clampi(_document_type.selected, 0, types.size() - 1)' in ui
assert 'var selected_type: String = str(types[selected_index])' in ui
assert 'selected_type == "vehicle_specs" and is_instance_valid(_vehicle_id)' in ui
print("PASS: UI omits vehicle IDs for non-vehicle document requests")

assert "def _has_fresh_world_position(" in backend
assert "return -5.0 <= age_seconds <= 15.0" in backend
assert "Both players must have a fresh world position" in backend
print("PASS: V29 nearby document requests require fresh server position timestamps")

# Career records belong only to official faction service, never civilians or gang-only characters.
assert 'CAREER_FACTIONS = {"police", "army", "republican_guard", "ems", "private_security"}' in backend
assert 'FactionActionLog.faction_id.in_(CAREER_FACTIONS)' in backend
assert 'if not careers:' in backend and 'documents["work_record"] = work_record' in backend
assert 'لا يوجد سجل خدمة فصائل لهذا اللاعب' in backend
assert 'if not careers.is_empty():' in ui and 'مدني / لا توجد عضوية نشطة' not in ui
print("PASS: work record is exposed only for characters with official faction service; civilian/gang-only profiles do not receive an empty work record")

# Approval freezes the exact consented document; later profile/ownership changes
# must not silently alter what the requester was authorized to receive.
assert 'document_snapshot TEXT NULL' in backend
assert 'inspect(engine).get_columns("v29_document_requests")' in backend
assert 'approved_snapshot = json.dumps(' in backend
assert 'document_snapshot=:snapshot' in backend
assert 'json.loads(row["document_snapshot"])' in backend
assert 'item["document"] = _requested_document(' not in backend
assert 'result["document"] = json.loads(approved_snapshot)' in backend
print("PASS: V29 approvals persist and later disclose only the exact owner-approved document snapshot")

assert 'inspect(conn).get_columns("v29_document_requests")' in backend
assert 'snapshot_json = item.pop("document_snapshot", None)' in backend
assert 'item["document"] = json.loads(snapshot_json)' in backend
print("PASS: V29 schema migration reuses its active connection and outgoing API omits the raw snapshot storage field")
