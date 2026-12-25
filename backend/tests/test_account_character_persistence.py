"""End-to-end account and character persistence across a fresh login token."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import Account, FactionMembership, Profile, SessionLocal, app


def test_registration_login_profile_and_character_appearance_persist():
    client = TestClient(app)
    registration = client.post(
        "/auth/register",
        json={
            "email": "persist.player@example.test",
            "password": "WiseCity-Test-Password-2026",
            "display_name": "PersistentHero",
        },
    )
    assert registration.status_code == 200, registration.text
    first_token = registration.json()["access_token"]
    first_headers = {"Authorization": f"Bearer {first_token}"}

    profile_before = client.get("/me", headers=first_headers)
    assert profile_before.status_code == 200, profile_before.text
    assert profile_before.json()["profile"]["display_name"] == "PersistentHero"

    appearance_payload = {
        "gender": "female",
        "skin_tone": "dark",
        "hair_style": "curly",
        "hair_color": "brown",
        "outfit": {
            "top": "urban_jacket_04",
            "bottom": "cargo_pants_02",
            "shoes": "sneakers_black_01",
        },
    }
    # A client cannot equip an item merely by guessing an asset identifier.
    rejected_unowned = client.put(
        "/character/appearance",
        json={**appearance_payload, "outfit": {"top": "urban_jacket_04"}},
        headers=first_headers,
    )
    assert rejected_unowned.status_code == 403, rejected_unowned.text
    for item_id in ("urban_jacket_04", "cargo_pants_02", "sneakers_black_01"):
        purchase = client.post(
            "/character/wardrobe/buy", json={"item_id": item_id}, headers=first_headers
        )
        assert purchase.status_code == 200, purchase.text
    duplicate = client.post(
        "/character/wardrobe/buy", json={"item_id": "urban_jacket_04"}, headers=first_headers
    )
    assert duplicate.status_code == 409, duplicate.text

    saved = client.put("/character/appearance", json=appearance_payload, headers=first_headers)
    assert saved.status_code == 200, saved.text
    assert saved.json()["appearance"] == appearance_payload

    # A separate login request creates a fresh token and proves data is loaded
    # from the persistent database rather than the first request's memory.
    login = client.post(
        "/auth/login",
        json={
            "email": "PERSIST.PLAYER@example.test",
            "password": "WiseCity-Test-Password-2026",
        },
    )
    assert login.status_code == 200, login.text
    global_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    selected = client.post(
        "/account/characters/select",
        json={"server_id": "main"},
        headers=global_headers,
    )
    assert selected.status_code == 200, selected.text
    second_headers = {"Authorization": f"Bearer {selected.json()['access_token']}"}

    profile_after = client.get("/me", headers=second_headers)
    appearance_after = client.get("/character/appearance", headers=second_headers)
    assert profile_after.status_code == 200, profile_after.text
    assert profile_after.json()["profile"]["display_name"] == "PersistentHero"
    assert appearance_after.status_code == 200, appearance_after.text
    assert appearance_after.json() == appearance_payload

def test_barber_and_beauty_services_charge_server_wallet_and_persist():
    client = TestClient(app)
    registration = client.post(
        "/auth/register",
        json={
            "email": "appearance.services@example.test",
            "password": "WiseCity-Test-Password-2026",
            "display_name": "AppearanceClient",
        },
    )
    assert registration.status_code == 200, registration.text
    headers = {"Authorization": f"Bearer {registration.json()['access_token']}"}
    before = client.get("/me", headers=headers)
    assert before.status_code == 200, before.text
    starting_cash = before.json()["profile"]["cash"]

    haircut = client.post(
        "/character/appearance/service",
        json={"service_type": "hair_style", "selection": "long"},
        headers=headers,
    )
    assert haircut.status_code == 200, haircut.text
    assert haircut.json()["price"] == 250
    assert haircut.json()["cash"] == starting_cash - 250
    assert haircut.json()["appearance"]["hair_style"] == "long"

    duplicate = client.post(
        "/character/appearance/service",
        json={"service_type": "hair_style", "selection": "long"},
        headers=headers,
    )
    assert duplicate.status_code == 409, duplicate.text

    invalid = client.post(
        "/character/appearance/service",
        json={"service_type": "hair_color", "selection": "neon"},
        headers=headers,
    )
    assert invalid.status_code == 400, invalid.text

    beauty = client.post(
        "/character/appearance/service",
        json={"service_type": "skin_tone", "selection": "dark"},
        headers=headers,
    )
    assert beauty.status_code == 200, beauty.text
    assert beauty.json()["price"] == 400
    assert beauty.json()["cash"] == starting_cash - 650
    saved = client.get("/character/appearance", headers=headers)
    assert saved.status_code == 200, saved.text
    assert saved.json()["hair_style"] == "long"
    assert saved.json()["skin_tone"] == "dark"

def test_legacy_faction_profile_without_membership_cannot_bypass_appearance_leave():
    client = TestClient(app)
    email = "legacy.guard.appearance@example.test"
    registration = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "WiseCity-Test-Password-2026",
            "display_name": "LegacyGuard",
        },
    )
    assert registration.status_code == 200, registration.text
    headers = {"Authorization": f"Bearer {registration.json()['access_token']}"}

    with SessionLocal() as db:
        account = db.query(Account).filter(Account.email == email).first()
        assert account is not None
        profile = db.query(Profile).filter(Profile.account_id == account.id).first()
        assert profile is not None
        profile.faction = "police"
        assert db.query(FactionMembership).filter(
            FactionMembership.account_id == account.id
        ).first() is None
        db.commit()

    appearance = {
        "gender": "male",
        "skin_tone": "medium",
        "hair_style": "short",
        "hair_color": "black",
        "outfit": {},
    }
    save = client.put("/character/appearance", json=appearance, headers=headers)
    assert save.status_code == 403, save.text

    service = client.post(
        "/character/appearance/service",
        json={"service_type": "hair_style", "selection": "long"},
        headers=headers,
    )
    assert service.status_code == 403, service.text
