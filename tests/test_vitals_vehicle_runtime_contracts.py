"""Runtime-facing contracts for authoritative vitals and vehicle request correlation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VITALS = (ROOT / "scripts" / "systems" / "vitals_and_vehicle_system.gd").read_text(encoding="utf-8")


def test_nullable_server_fields_do_not_zero_unrelated_player_vitals():
    body = VITALS.split("func apply_server_vitals(", 1)[1].split("\nfunc ", 1)[0]
    assert "if not snapshot.has(key) or snapshot[key] == null:" in body
    assert "typeof(raw_value) not in [TYPE_INT, TYPE_FLOAT]" in body
    assert "clampf(float(raw_value), 0.0, VITAL_LIMIT)" in body


def test_vehicle_mutations_cannot_overwrite_the_single_pending_response_owner():
    body = VITALS.split("func request_vehicle_action(", 1)[1].split("\nfunc ", 1)[0]
    assert 'if not _pending_vehicle_id.is_empty() and action in ["lock","unlock","refuel","repair"]:' in body
    assert "return ERR_BUSY" in body


def test_inventory_failure_does_not_clear_an_unrelated_pending_vehicle_action():
    body = VITALS.split("func _on_api_request_finished(", 1)[1].split("\nfunc ", 1)[0]
    failure = body.split("if not success:", 1)[1].split("\n    if operation", 1)[0]
    assert 'if operation in ["vehicle_lock", "vehicle_service"]:' in failure
    assert 'elif operation == "use_item":' in failure
    assert '_pending_vehicle_id = ""' in failure
    assert 'vehicle_action_rejected.emit("", str(payload.get("detail", "تعذر استخدام العنصر.")))' in failure
