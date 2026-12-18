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
assert "register_v29(app" in main
assert "DOCUMENT_WALLET_DASHBOARD" in main
assert "work_record" in ui and "property_ownership" in ui and "vehicle_specs" in ui
assert "On-duty Police, Army or Republican Guard" in backend
assert "view_radius_m" in backend and "valid_for_seconds" in backend
assert "PlayerState" in backend and "distance > 2.0" in backend
assert "_refresh_nearby_options" in ui and "distance <= 2.0" in ui
print("PASS: V29 document wallet routes, UI wiring, officer authorization and presentation contract")

assert '"civilian"' not in backend[backend.index("def _work_record"):backend.index("def _wallet")]
assert '"careers"' in backend and '"rank_history"' in backend and '"highest_rank"' in backend
assert '"/v29/factions/resign"' in backend and 'faction.member.resign' in backend
assert 'faction.member.permanent_expel' in (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
assert "expel-permanent" in (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
assert "الأرشيف المهني الكامل" in ui and "ممنوع من العودة" in ui

assert 'total_service_periods' in backend and 'active_by_faction' in backend
assert 'faction.member.add' in backend and 'faction.member.resign' in backend
assert 'faction.member.permanent_expel' in (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
assert 'expel-permanent' in (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
assert 'Permanent expulsion from this faction' in (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
assert 'resign_from_faction' in api and 'v29_faction_resign' in ui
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
assert "v29_faction_resign" in ui
print("PASS: faction resignation, ordinary expulsion, one-sentence permanent expulsion and career archive wiring")

assert '"resign"' in faction_commands and '"resign":"تسجيل استقالة اللاعب"' in roster_ui
assert '"resign": "/v42/factions/members/resign"' in api
print("PASS: leadership can record resignation, ordinary expulsion, or permanent expulsion")
