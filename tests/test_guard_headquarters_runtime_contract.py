from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_TEST = (ROOT / "tests/test_guard_headquarters_runtime.gd").read_text(encoding="utf-8")
FACILITIES = (ROOT / "scripts/republican_guard_facilities.gd").read_text(encoding="utf-8")


def test_guard_headquarters_runtime_smoke_test_covers_all_floors_and_facade():
    for token in ("GuardFloor_%d", "GuardSignBacking", "GuardEntranceCanopy",
                  "GuardFacadePier_0", "GuardCouncilTable"):
        assert token in RUNTIME_TEST


def test_guard_headquarters_runtime_smoke_test_covers_separate_custody_and_services():
    for token in ("CivilianCustodyFloor", "GovernmentCustodyFloor",
                  "civilian_prison", "government_prison", "duty_training",
                  "vehicles", "missions", "permits", "records", "command", "elevator"):
        assert token in RUNTIME_TEST
    assert "build_headquarters(root, Vector3.ZERO)" in RUNTIME_TEST


def test_guard_headquarters_builder_keeps_server_authoritative_access_contract():
    assert "لا تمنح صلاحية" in FACILITIES
    assert "INTERACTION_ZONE_CATALOG" in FACILITIES
