"""Regression contracts: live chat broadcasts must stay inside one game server."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT / "backend" / "app" / "main.py"


def test_faction_live_broadcast_is_scoped_to_sender_server():
    source = MAIN.read_text(encoding="utf-8")
    block = source.split('elif channel == "faction":', 1)[1].split(
        'elif channel == "gang":', 1
    )[0]
    assert "join(Account, Account.id == FactionMembership.account_id)" in block
    assert "Account.server_id == account.server_id" in block


def test_emergency_live_broadcast_is_scoped_to_sender_server():
    source = MAIN.read_text(encoding="utf-8")
    block = source.split('elif channel == "emergency":', 1)[1].split(
        'elif channel == "staff":', 1
    )[0]
    assert "join(Account, Account.id == FactionMembership.account_id)" in block
    assert "Account.server_id == account.server_id" in block
    assert '"medical","ambulance"' in block


def test_staff_live_broadcast_is_scoped_to_sender_server():
    source = MAIN.read_text(encoding="utf-8")
    block = source.split('elif channel == "staff":', 1)[1].split(
        "else:", 1
    )[0]
    assert "Account.server_id == account.server_id" in block
