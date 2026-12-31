"""V113 faction unit command center contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = (ROOT / "backend/app/faction_progression_v41.py").read_text(encoding="utf-8")
MAIN = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
PANEL = (ROOT / "scripts/ui/faction_roster_panel.gd").read_text(encoding="utf-8")


def test_unit_center_is_leadership_only_and_server_scoped():
    assert '@app.get("/v41/factions/units")' in BACKEND
    assert 'int(actor.rank or 1) - 1 < 11' in BACKEND
    assert 'Account.server_id == account.server_id' in BACKEND
    assert 'FactionMembership.faction_id == actor.faction_id' in BACKEND


def test_unit_center_uses_authoritative_assignments_and_faction_catalog():
    assert 'FactionMemberUnit = ns.get("FactionMemberUnit")' in BACKEND
    assert 'faction_catalog = ns.get("V23_FACTIONS", {})' in BACKEND
    assert 'FactionMemberUnit.account_id.in_(account_ids)' in BACKEND
    assert '"mission_profile": str(assignment.mission_profile if assignment else "standard")' in BACKEND
    assert '"unit_id": unit_id' in BACKEND
    assert '"can_assign_unit": member_id != int(account.id)' in BACKEND
    assert '"assignment": str(assignment.assignment if assignment else unit_id)' in BACKEND
    assert '"units": units' in BACKEND
    assert '"FactionMemberUnit": FactionMemberUnit' in MAIN
    assert '"V23_FACTIONS": V23_FACTIONS' in MAIN


def test_unit_assignment_rejects_members_from_another_server():
    source = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
    start = source.index('@app.patch("/v27/factions/members/unit")')
    end = source.index('@app.post("/v27/factions/members/dismiss")', start)
    route = source[start:end]
    assert 'target_account=db.get(Account,data.account_id)' in route
    assert 'target_account.server_id!=account.server_id' in route
    assert route.index('target_account.server_id!=account.server_id') < route.index('db.add(FactionMemberUnit(')
    assert 'العضو المستهدف ليس من فصيلك في هذا السيرفر' in route


def test_unit_task_counts_are_limited_to_the_current_server():
    assert 'task_table = Account.metadata.tables.get("v27_faction_tasks")' in BACKEND
    assert 'or_(' in BACKEND
    assert 'task_table.c.assigned_account_id.is_(None)' in BACKEND
    assert 'and_(' in BACKEND
    assert 'task_table.c.assigned_account_id.in_(server_accounts)' in BACKEND
    assert 'task_table.c.created_by.in_(server_accounts)' in BACKEND
    assert '"pending_review"' in BACKEND


def test_unit_center_is_connected_to_rank_gated_game_ui():
    assert 'func fetch_v41_faction_units()' in API
    assert '"/v41/factions/units"' in API
    assert 'unit_center_button.visible = actor_rank >= 11' in PANEL
    assert 'unit_center_button.pressed.connect(_show_unit_center)' in PANEL
    assert 'func _show_unit_center()' in PANEL
    assert 'func _assign_member_unit(account_id: int, picker: OptionButton)' in PANEL
    assert 'ApiClient.set_v27_faction_member_unit(account_id, unit_id)' in PANEL
    assert 'operation == "v27_faction_unit_update"' in PANEL
    assert 'operation == "v41_faction_units"' in PANEL
    assert '"تأمين المواكب"' in PANEL


def test_rank_change_and_dismiss_are_server_scoped():
    source = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
    rank_start = source.index('@app.patch("/v27/factions/members/rank")')
    unit_start = source.index('@app.patch("/v27/factions/members/unit")', rank_start)
    rank_route = source[rank_start:unit_start]
    dismiss_start = source.index('@app.post("/v27/factions/members/dismiss")')
    review_start = source.index('@app.post("/v27/factions/tasks/review")', dismiss_start)
    dismiss_route = source[dismiss_start:review_start]
    for route in (rank_route, dismiss_route):
        assert 'target_account=db.get(Account,data.account_id)' in route
        assert 'target_account.server_id!=account.server_id' in route
        assert 'العضو المستهدف ليس من فصيلك في هذا السيرفر' in route


def test_task_review_and_board_are_server_scoped():
    source = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
    review_start = source.index('@app.post("/v27/factions/tasks/review")')
    board_start = source.index('@app.get("/v27/factions/tasks")', review_start)
    claim_start = source.index('@app.post("/v27/factions/tasks/claim")', board_start)
    review_route = source[review_start:board_start]
    board_route = source[board_start:claim_start]
    assert 'submitter_account=db.get(Account,row["assigned_account_id"])' in review_route
    assert 'submitter_account.server_id!=account.server_id' in review_route
    assert 'server_accounts=select(Account.id).where(Account.server_id==account.server_id)' in board_route
    assert 'faction_tasks.c.assigned_account_id.in_(server_accounts)' in board_route
