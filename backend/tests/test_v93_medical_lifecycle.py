"""V93 medical lifecycle, treatment and server-bound EMS contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "backend" / "app" / "main.py"
TEXT = SOURCE.read_text(encoding="utf-8")


def source_for(name: str) -> str:
    start = TEXT.index(f"def {name}(")
    next_route = TEXT.find("\n@app.", start)
    return TEXT[start: next_route if next_route >= 0 else len(TEXT)]


def test_medical_status_is_read_only_and_defaults_to_healthy():
    source = source_for("medical_status")
    assert '"health": 100, "is_down": False' in source
    assert "db.add(" not in source
    assert "db.commit()" not in source


def test_damage_serializes_medical_state_creation_and_updates():
    source = source_for("medical_damage")
    assert "Depends(serialized_write_db_dep)" in source
    assert "death_at=now_ts + 40" in source
    assert "row.is_down = row.health == 0" in source
    assert "row.health = max(0, row.health - amount)" in source
    assert "select(Account).where(Account.id == account.id).with_for_update()" in source
    assert "select(MedicalState).where(MedicalState.account_id == account.id).with_for_update()" in source
    assert "row.health = max(0, row.health - amount)" in source
    assert "row.is_down = row.health == 0" in source


def test_down_state_has_server_timed_ems_rescue_and_death_choice():
    assert "class MedicalDownTimer(Base):" in TEXT
    assert 'def medical_call_ems(' in TEXT
    assert 'def medical_choose_death(' in TEXT
    assert "death_at=now_ts + 40" in TEXT
    assert "RpEmergencyIncident(" in TEXT
    assert 'timer.state = "dead"' in TEXT
    assert 'timer.state = "revived"' in TEXT
    assert '"/medical/call-ems"' in (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
    assert '"/medical/choose-death"' in (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
    overlay = (ROOT / "scripts" / "systems" / "medical_down_overlay.gd").read_text(encoding="utf-8")
    assert "40 ثانية حتى الوفاة" in overlay
    assert "اتصال بالإسعاف" in overlay
    assert "اختيار الموت" in overlay


def test_hospital_treatment_locks_wallet_and_health_and_prevents_repeat_charge():
    source = source_for("hospital_treatment")
    assert "Depends(serialized_write_db_dep)" in source
    assert "select(Profile).where(Profile.account_id == account.id).with_for_update()" in source
    assert "select(MedicalState).where(MedicalState.account_id == account.id).with_for_update()" in source
    assert 'if row.health >= 100 and not row.is_down:' in source
    assert '"cost": 0' in source
    assert 'kind="hospital"' in source
    assert "db.commit()" in source


def test_ems_revive_is_limited_to_same_server_and_downed_players():
    source = source_for("revive_player")
    assert "Depends(serialized_write_db_dep)" in source
    assert "target.server_id != actor.server_id" in source
    assert "if not row or not row.is_down:" in source
    assert 'raise HTTPException(409, "Player is not down and does not need revival")' in source
    assert 'action="medical_revive"' in source


def test_medical_damage_rejects_invalid_amounts_and_down_players_cannot_be_damaged_again():
    source = source_for("medical_damage")
    assert "if amount < 1 or amount > 50:" in source
    assert 'raise HTTPException(409, "Player is already down")' in source
