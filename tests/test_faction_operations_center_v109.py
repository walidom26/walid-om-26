"""V109 server-backed faction operations center UI contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PANEL = (ROOT / "scripts/ui/faction_roster_panel.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")


def test_operations_board_uses_authoritative_v27_task_api():
    assert "func _refresh_task_board()" in PANEL
    assert "ApiClient.fetch_v27_faction_tasks()" in PANEL
    assert "ApiClient.claim_v27_faction_task(task_id)" in PANEL
    assert "ApiClient.complete_v27_faction_task(pending_task_id, report)" in PANEL
    assert "ApiClient.review_v27_faction_task(" in PANEL


def test_task_cards_expose_order_evidence_and_rank_gated_actions():
    for token in (
        'payload.get("task_sequence", {})',
        'task.get("evidence_required", false)',
        'task.get("evidence_verified", false)',
        'task.get("available", false)',
        'task.get("review_available", false)',
        '"pending_review"',
        '"استلام المهمة"',
        '"إرسال تقرير الإتمام"',
        '"اعتماد المهمة"',
        '"إرجاع المهمة"',
    ):
        assert token in PANEL


def test_task_reports_require_reason_and_do_not_award_client_side_points():
    assert "report.length() < 5" in PANEL
    assert "ApiClient.review_v27_faction_task(" in PANEL
    assert "ApiClient.fetch_v41_faction_progression()" in PANEL
    assert "ApiClient.fetch_v41_faction_service_points_ledger(10)" in PANEL
    assert "points_reward" in PANEL
    assert "service_points_awarded" not in PANEL
