"""End-to-end authorization tests for private V67 faction and gang radio rooms.

Run from the repository root:
    python backend/tests/faction_radio_v67_test.py
"""
import os
import uuid

os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = "test-only-v67-radio-secret-000000000000000000"
os.environ["LIVEKIT_PUBLIC_URL"] = "ws://127.0.0.1:7880"
os.environ["LIVEKIT_API_KEY"] = "test_livekit_key"
os.environ["LIVEKIT_API_SECRET"] = "test_livekit_secret_000000000000000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal, Account, FactionMembership
import app.main as main_module

client = TestClient(app)

def _qualify_gang_founder(account_id: int) -> None:
    """Keep legacy gang-system fixtures aligned with current lawful entry rules."""
    with SessionLocal() as db:
        profile = db.get(main_module.Profile, int(account_id))
        assert profile is not None
        profile.level = max(8, int(profile.level or 1))
        civic = main_module._v100_civic
        card_model = civic["CivicIdentityCard"]
        license_model = civic["CivicLicense"]
        display_name = str(profile.display_name or f"Test {account_id}")
        if db.get(card_model, int(account_id)) is None:
            db.add(card_model(
                account_id=int(account_id),
                card_number=f"WC-TEST-{int(account_id):08d}",
                display_name=display_name[:48],
                signature=display_name[:48],
                issued_at=1_800_000_000,
            ))
        for license_type in ("driving", "weapon"):
            existing = db.query(license_model).filter_by(
                account_id=int(account_id), license_type=license_type
            ).first()
            if existing is None:
                db.add(license_model(
                    account_id=int(account_id), license_type=license_type,
                    issued_at=1_800_000_000, training_session_id=0,
                ))
        db.commit()



def register(label: str) -> tuple[int, str]:
    email = f"{label.lower()}-{uuid.uuid4().hex[:10]}@radio.test"
    response = client.post("/auth/register", json={
        "email": email,
        "password": "StrongRadioTest123!",
        "display_name": label,
    })
    assert response.status_code == 200, response.text
    data = response.json()
    _qualify_gang_founder(int(data["account_id"]))
    return int(data["account_id"]), str(data["access_token"])


def auth(token: str) -> dict:
    return {"Authorization": "Bearer " + token}


def main() -> None:
    gang_leader_id, gang_leader_token = register("RadioGangLeader")
    gang_member_id, gang_member_token = register("RadioGangMember")
    police_id, police_token = register("RadioPolice")
    ems_id, ems_token = register("RadioEMS")
    army_id, army_token = register("RadioArmy")
    guard_id, guard_token = register("RadioGuard")
    outsider_id, outsider_token = register("RadioOutsider")

    # Create a real V24 gang and accept the member through the normal invitation flow.
    created = client.post("/v24/gangs", headers=auth(gang_leader_token), json={
        "name": "Radio Test " + uuid.uuid4().hex[:6],
        "tag": "R" + uuid.uuid4().hex[:5].upper(),
        "headquarters_key": "safehouse_1",
    })
    assert created.status_code == 200, created.text
    gang_id = int(created.json()["gang_id"])
    invite = client.post("/v80/gangs/invites", headers=auth(gang_leader_token),
                         json={"account_id": gang_member_id})
    assert invite.status_code == 200, invite.text
    invitations = client.get("/v80/gangs/invites", headers=auth(gang_member_token))
    assert invitations.status_code == 200, invitations.text
    invitation_id = int(invitations.json()["invites"][0]["id"])
    accepted = client.post("/v80/gangs/invites/accept", headers=auth(gang_member_token),
                           json={"invite_id": invitation_id})
    assert accepted.status_code == 200, accepted.text

    # An accepted faction member receives their faction channel immediately,
    # even when off duty. No other faction channel is listed or authorized.
    with SessionLocal() as db:
        db.add_all([
            FactionMembership(account_id=police_id, faction_id="police", rank=1, on_duty=False),
            FactionMembership(account_id=ems_id, faction_id="ems", rank=1, on_duty=False),
            FactionMembership(account_id=army_id, faction_id="army", rank=1, on_duty=False),
            FactionMembership(account_id=guard_id, faction_id="republican_guard", rank=1, on_duty=False),
        ])
        db.commit()

    # Every official faction gets exactly its own private channel, including
    # EMS, Army and Republican Guard; cross-faction token requests are denied.
    faction_members = [
        ("police", police_token),
        ("ems", ems_token),
        ("army", army_token),
        ("republican_guard", guard_token),
    ]
    for faction_id, faction_token in faction_members:
        own_channels = client.get("/v67/radio/channels", headers=auth(faction_token))
        assert own_channels.status_code == 200, own_channels.text
        assert [item["id"] for item in own_channels.json()["channels"]] == [f"faction:{faction_id}"]
        own_token = client.post("/v67/radio/token", headers=auth(faction_token),
                                json={"channel_id": f"faction:{faction_id}"})
        assert own_token.status_code == 200, own_token.text
        assert own_token.json()["room"] == f"wise-main-faction-{faction_id}"
        for other_faction, _other_token in faction_members:
            if other_faction == faction_id:
                continue
            denied_cross_faction = client.post(
                "/v67/radio/token", headers=auth(faction_token),
                json={"channel_id": f"faction:{other_faction}"})
            assert denied_cross_faction.status_code == 403, (
                faction_id, other_faction, denied_cross_faction.text)

    police_channels = client.get("/v67/radio/channels", headers=auth(police_token))
    assert police_channels.status_code == 200, police_channels.text
    police_ids = [item["id"] for item in police_channels.json()["channels"]]
    assert police_ids == ["faction:police"], police_ids
    own_police = client.post("/v67/radio/token", headers=auth(police_token),
                             json={"channel_id": "faction:police"})
    assert own_police.status_code == 200, own_police.text
    assert own_police.json()["room"] == "wise-main-faction-police"
    # The same faction on another game server must receive a different LiveKit room.
    with SessionLocal() as db:
        db.get(Account, police_id).server_id = "elite"
        db.commit()
    elite_police = client.post("/v67/radio/token", headers=auth(police_token),
                               json={"channel_id": "faction:police"})
    assert elite_police.status_code == 200, elite_police.text
    assert elite_police.json()["room"] == "wise-elite-faction-police"
    assert elite_police.json()["room"] != own_police.json()["room"]
    with SessionLocal() as db:
        db.get(Account, police_id).server_id = "main"
        db.commit()
    denied_other_faction = client.post("/v67/radio/token", headers=auth(police_token),
                                       json={"channel_id": "faction:ems"})
    assert denied_other_faction.status_code == 403, denied_other_faction.text

    # If legacy records ever contain both membership types, faction membership
    # remains the single radio identity; the account cannot also use the gang room.
    with SessionLocal() as db:
        db.add(FactionMembership(account_id=gang_leader_id, faction_id="ems", rank=1, on_duty=False))
        db.commit()
    dual_channels = client.get("/v67/radio/channels", headers=auth(gang_leader_token))
    assert dual_channels.status_code == 200, dual_channels.text
    assert [item["id"] for item in dual_channels.json()["channels"]] == ["faction:ems"]
    denied_dual_gang = client.post("/v67/radio/token", headers=auth(gang_leader_token),
                                   json={"channel_id": f"gang:{gang_id}"})
    assert denied_dual_gang.status_code == 403, denied_dual_gang.text

    # A gang member sees and can enter only the exact gang they joined.
    gang_channels = client.get("/v67/radio/channels", headers=auth(gang_member_token))
    assert gang_channels.status_code == 200, gang_channels.text
    gang_ids = [item["id"] for item in gang_channels.json()["channels"]]
    assert gang_ids == [f"gang:{gang_id}"], gang_ids
    own_gang = client.post("/v67/radio/token", headers=auth(gang_member_token),
                           json={"channel_id": f"gang:{gang_id}"})
    assert own_gang.status_code == 200, own_gang.text
    assert own_gang.json()["room"] == f"wise-main-gang-{gang_id}"
    # Moving the account to another server must invalidate the old gang membership
    # for radio authorization instead of simply issuing a new-server room token.
    with SessionLocal() as db:
        db.get(Account, gang_member_id).server_id = "elite"
        db.commit()
    moved_channels = client.get("/v67/radio/channels", headers=auth(gang_member_token))
    assert moved_channels.status_code == 200, moved_channels.text
    assert moved_channels.json()["channels"] == []
    moved_gang = client.post("/v67/radio/token", headers=auth(gang_member_token),
                             json={"channel_id": f"gang:{gang_id}"})
    assert moved_gang.status_code == 403, moved_gang.text
    with SessionLocal() as db:
        db.get(Account, gang_member_id).server_id = "main"
        db.commit()
    with SessionLocal() as db:
        # A member may use the gang channel on the new server only after the
        # gang owner is also assigned to that same server.
        db.get(Account, gang_member_id).server_id = "elite"
        db.get(Account, gang_leader_id).server_id = "elite"
        db.commit()
    elite_gang = client.post("/v67/radio/token", headers=auth(gang_member_token),
                             json={"channel_id": f"gang:{gang_id}"})
    assert elite_gang.status_code == 200, elite_gang.text
    assert elite_gang.json()["room"] == f"wise-elite-gang-{gang_id}"
    assert elite_gang.json()["room"] != own_gang.json()["room"]
    with SessionLocal() as db:
        db.get(Account, gang_member_id).server_id = "main"
        db.get(Account, gang_leader_id).server_id = "main"
        db.commit()
    denied_other_gang = client.post("/v67/radio/token", headers=auth(gang_member_token),
                                    json={"channel_id": f"gang:{gang_id + 100000}"})
    assert denied_other_gang.status_code == 403, denied_other_gang.text

    # A non-member cannot request faction or gang tokens; there is no shared frequency.
    outsider_channels = client.get("/v67/radio/channels", headers=auth(outsider_token))
    assert outsider_channels.status_code == 200, outsider_channels.text
    assert outsider_channels.json()["channels"] == []
    for forbidden in ("faction:police", f"gang:{gang_id}", "joint:operations"):
        denied = client.post("/v67/radio/token", headers=auth(outsider_token),
                             json={"channel_id": forbidden})
        assert denied.status_code in (400, 403), (forbidden, denied.text)

    # Removing active membership immediately removes gang radio authorization.
    with SessionLocal() as db:
        db.execute(text("UPDATE v24_gang_members SET active=FALSE WHERE account_id=:aid"),
                   {"aid": gang_member_id})
        db.commit()
    inactive_channels = client.get("/v67/radio/channels", headers=auth(gang_member_token))
    assert inactive_channels.status_code == 200, inactive_channels.text
    assert inactive_channels.json()["channels"] == []
    inactive_token = client.post("/v67/radio/token", headers=auth(gang_member_token),
                                 json={"channel_id": f"gang:{gang_id}"})
    assert inactive_token.status_code == 403, inactive_token.text

    # The authenticated city-wide voice room is available to ordinary players too.
    world_voice = client.post("/v66/voice/world-token", headers=auth(outsider_token))
    assert world_voice.status_code == 200, world_voice.text
    assert world_voice.json()["room"] == "wise-city-world-main"
    # City-wide proximity voice is also isolated across selected game servers.
    with SessionLocal() as db:
        db.get(Account, outsider_id).server_id = "elite"
        db.commit()
    elite_world_voice = client.post("/v66/voice/world-token", headers=auth(outsider_token))
    assert elite_world_voice.status_code == 200, elite_world_voice.text
    assert elite_world_voice.json()["room"] == "wise-city-world-elite"
    assert elite_world_voice.json()["room"] != world_voice.json()["room"]
    with SessionLocal() as db:
        db.get(Account, outsider_id).server_id = "main"
        db.commit()
    assert world_voice.json()["url"] == "ws://127.0.0.1:7880"
    assert world_voice.json()["mode"] == "world_push_to_talk"
    assert world_voice.json()["token"]
    unauthenticated_world_voice = client.post("/v66/voice/world-token")
    assert unauthenticated_world_voice.status_code == 401, unauthenticated_world_voice.text

    # Missing public LiveKit URL must fail closed rather than issue a misleading token.
    configured_url = os.environ.get("LIVEKIT_PUBLIC_URL", "")
    os.environ["LIVEKIT_PUBLIC_URL"] = ""
    try:
        unavailable_world_voice = client.post("/v66/voice/world-token", headers=auth(outsider_token))
        assert unavailable_world_voice.status_code == 503, unavailable_world_voice.text
    finally:
        os.environ["LIVEKIT_PUBLIC_URL"] = configured_url

    print("V67 radio authorization passed: faction-only, exact gang-only, off-duty faction unlock, no shared channels, inactive gang revoked.")


if __name__ == "__main__":
    main()
