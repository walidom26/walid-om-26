"""Static integration contract for the persistent V57 championship."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
service = (ROOT / "backend/app/v57_championship_service.py").read_text(encoding="utf-8")
rules = (ROOT / "backend/app/v57_friday_championship.py").read_text(encoding="utf-8")
main = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
game = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")

for model in (
    "v57_championships", "v57_championship_entries",
    "v57_championship_rounds", "v57_championship_round_entries",
    "v57_championship_refunds", "v57_championship_prizes",
):
    assert model in service

for route in (
    '@app.get("/v57/championship/current")',
    '@app.post("/v57/championships/{championship_id}/join")',
    '@app.post("/v57/championships/{championship_id}/leave")',
    '@app.post("/v57/championships/{championship_id}/checkpoint")',
    '@app.get("/v57/championships/{championship_id}/leaderboard")',
    '@app.post("/v57/admin/championships/{championship_id}/verify")',
):
    assert route in service

assert "from __future__ import annotations" not in service
# Request body schemas are function-local; preserve runtime annotations so FastAPI can resolve them.
assert "class JoinInput(BaseModel):" in service
assert "def v57_championship_join(championship_id: int, data: JoinInput," in service
assert "next_race_start(_aware_now())" in service
assert "registration_open_at=start_at - 15 * 60" in service
assert "ENTRY_FEE_CASH" in service
assert "if len(entries) != 100:" in service
assert "def _refund_all(" in service
assert "ChampionshipRefund(" in service
assert "uq_v57_championship_account" in service
assert "uq_v57_championship_round" in service
assert "uq_v57_round_account" in service
assert "uq_v57_championship_prize" in service

# Six elimination rounds and the 3-minute round break stay governed by the rules module.
assert "ROUND_BREAK_SECONDS" in rules
assert "def evaluate_round(" in rules
assert "def final_prizes(" in rules
assert "result = evaluate_round(" in service
assert "if finished_count >= int(round_row.qualifiers_needed):" in service
assert "if championship.status == \"intermission\":" in service

# Finish order is generated only from server timestamps and server world positions.
assert 'server_position = context["server_position"]' in service
assert "server_position(account.id)" in service
assert "CHAMPIONSHIP_CHECKPOINTS[expected]" in service
assert "finished_at_ms = now_ms" in service
assert "finished_at_ms" in service
assert "finish_order" not in service[service.index("class CheckpointInput"):service.index("class VerifyInput")]
assert "vehicle.lease_until" in service
assert "vehicle_catalog = context.get(\"vehicle_catalog\", {})" in service
assert "is_motorcycle" in service
assert "v28_license_applications" in service
assert '"job_fleet"' in service and '"driving_school"' in service
assert "round deadline" not in service.lower() or "ROUND_DEADLINE_SECONDS" in service
assert 'from app.v57_championship_service import register_v57_championship' in main
assert 'register_v57_championship(app, {' in main
assert '"server_position": _v22_current_world_position' in main
assert main.index("register_v57_championship(app") > main.index("register_v57_economy(app")

# Only admin verification pays from the server-stored final-round result.
verify = service[service.index('def v57_admin_verify'):service.index('app.include_router') if 'app.include_router' in service else len(service)]
assert "Depends(admin_account)" in verify
assert "final_prizes(" in verify
assert "GoldWallet" in verify
assert "EconomyLedger(" in verify
assert "ChampionshipGoldLedger(" in verify
assert "currency=\"GOLD\"" in verify
assert "ChampionshipPrize(" in verify
assert '"championship_prize"' in verify

for fn in (
    "func fetch_v57_championship()",
    "func join_v57_championship(championship_id: int, vehicle_id: int)",
    "func leave_v57_championship(championship_id: int)",
    "func submit_v57_championship_checkpoint(championship_id: int, checkpoint_key: String)",
    "func fetch_v57_championship_leaderboard(championship_id: int)",
):
    assert fn in api

for marker in (
    '"v57_championship_current": _show_v57_championship(payload)',
    '"v57_championship_join":',
    '"v57_championship_leave":',
    '"v57_championship_checkpoint":',
    "leave_v57_championship(leave_championship_id)",
    "func _show_v57_championship(payload: Dictionary)",
    "func _show_v57_championship_leaderboard(payload: Dictionary)",
    "func _install_v57_championship_button() -> void:",
    'call_deferred("_install_v57_championship_button")',
    "submit_v57_championship_checkpoint(event_id, next_key)",
    "عرض سياراتي وأرقامها",
    "ApiClient.fetch_my_vehicles()",
    '"vehicle_mine":',
):
    assert marker in game

print("PASS: V57 championship persistence, server checkpoint verification, refunds, admin settlement and Godot client wiring.")
