"""V98 wardrobe API security and wallet regression tests.

These tests exercise the real FastAPI routes against the isolated SQLite database
created by backend/tests/run_suite.py. Client-provided asset IDs are never treated
as proof of ownership.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import Account, SessionLocal, app
from app.v57_economy_and_race_prizes import GoldWallet


PASSWORD = "WiseCity-Test-Password-2026"


def register(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/auth/register",
        json={"email": email, "password": PASSWORD, "display_name": "WardrobeHero"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_wardrobe_purchase_is_owned_slot_bound_and_account_scoped():
    client = TestClient(app)
    owner_headers = register(client, "v98.wardrobe.owner@example.test")
    other_headers = register(client, "v98.wardrobe.other@example.test")

    catalog = client.get("/character/wardrobe/catalog", headers=owner_headers)
    assert catalog.status_code == 200, catalog.text
    jacket = next(item for item in catalog.json() if item["id"] == "jacket_02")
    assert jacket["slot"] == "top"
    assert jacket["price"] > 0 and jacket["currency"] == "USD"
    assert jacket["rarity"] == "rare"
    assert jacket["asset"] == "jacket"
    assert jacket["visual_type"] == "material_variant"
    legendary = next(item for item in catalog.json() if item["id"] == "urban_jacket_04")
    assert legendary["currency"] == "GOLD" and legendary["rarity"] == "legendary"

    before = client.get("/me", headers=owner_headers)
    assert before.status_code == 200, before.text
    starting_cash = before.json()["profile"]["cash"]

    purchase = client.post(
        "/character/wardrobe/buy",
        json={"item_id": "jacket_02"},
        headers=owner_headers,
    )
    assert purchase.status_code == 200, purchase.text
    assert purchase.json()["cash"] == starting_cash - jacket["price"]

    # Knowing an asset ID must not let a different account equip the owner's item.
    stolen_equip = client.put(
        "/character/appearance",
        json={
            "gender": "male",
            "skin_tone": "medium",
            "hair_style": "short",
            "hair_color": "black",
            "outfit": {"top": "jacket_02"},
        },
        headers=other_headers,
    )
    assert stolen_equip.status_code == 403, stolen_equip.text

    # A legitimately owned item still cannot be assigned to an incompatible slot.
    wrong_slot = client.put(
        "/character/appearance",
        json={
            "gender": "male",
            "skin_tone": "medium",
            "hair_style": "short",
            "hair_color": "black",
            "outfit": {"shoes": "jacket_02"},
        },
        headers=owner_headers,
    )
    assert wrong_slot.status_code == 400, wrong_slot.text

    equipped = client.put(
        "/character/appearance",
        json={
            "gender": "male",
            "skin_tone": "medium",
            "hair_style": "short",
            "hair_color": "black",
            "outfit": {"top": "jacket_02"},
        },
        headers=owner_headers,
    )
    assert equipped.status_code == 200, equipped.text
    assert equipped.json()["appearance"]["outfit"]["top"] == "jacket_02"


def test_wardrobe_invalid_and_duplicate_purchases_never_double_debit():
    client = TestClient(app)
    headers = register(client, "v98.wardrobe.wallet@example.test")

    before = client.get("/me", headers=headers)
    assert before.status_code == 200, before.text
    starting_cash = before.json()["profile"]["cash"]

    invalid = client.post(
        "/character/wardrobe/buy",
        json={"item_id": "not_a_real_wardrobe_item"},
        headers=headers,
    )
    assert invalid.status_code == 404, invalid.text
    after_invalid = client.get("/me", headers=headers)
    assert after_invalid.status_code == 200, after_invalid.text
    assert after_invalid.json()["profile"]["cash"] == starting_cash

    first = client.post(
        "/character/wardrobe/buy",
        json={"item_id": "jacket_02"},
        headers=headers,
    )
    assert first.status_code == 200, first.text
    cash_after_first = first.json()["cash"]
    assert cash_after_first < starting_cash

    duplicate = client.post(
        "/character/wardrobe/buy",
        json={"item_id": "jacket_02"},
        headers=headers,
    )
    assert duplicate.status_code == 409, duplicate.text
    after_duplicate = client.get("/me", headers=headers)
    assert after_duplicate.status_code == 200, after_duplicate.text
    assert after_duplicate.json()["profile"]["cash"] == cash_after_first


def test_new_player_receives_only_one_starter_outfit_and_gold_tiers_are_not_free():
    client = TestClient(app)
    headers = register(client, "v98.wardrobe.starter@example.test")
    wardrobe = client.get("/character/wardrobe", headers=headers)
    assert wardrobe.status_code == 200, wardrobe.text
    starter_ids = {item["item_id"] for item in wardrobe.json()["items"] if item["source"] == "starter"}
    assert starter_ids == {"shirt", "denim", "sneakers", "average", "adult"}
    catalog = {item["id"]: item for item in wardrobe.json()["catalog"]}
    assert catalog["shirt"]["price"] == catalog["denim"]["price"] == catalog["sneakers"]["price"] == catalog["average"]["price"] == 0
    assert catalog["average"]["slot"] == "body_type"
    assert catalog["adult"]["slot"] == "age_group" and catalog["adult"]["price"] == 0
    assert catalog["young"]["currency"] == "USD" and catalog["young"]["price"] > 0
    assert catalog["senior"]["currency"] == "GOLD" and catalog["senior"]["rarity"] == "elite"
    assert catalog["dress"]["currency"] == "GOLD" and catalog["dress"]["rarity"] == "special"
    assert catalog["mature"]["currency"] == "GOLD" and catalog["mature"]["rarity"] == "special"
    assert catalog["slim"]["currency"] == "USD" and catalog["slim"]["price"] > 0
    assert catalog["athletic"]["currency"] == "GOLD" and catalog["athletic"]["rarity"] == "legendary"
    assert catalog["hoodie"]["price"] > 0 and catalog["hoodie"]["currency"] == "USD"
    assert catalog["urban_jacket_04"]["currency"] == "GOLD"
    assert catalog["sneakers_black_01"]["rarity"] == "elite"
    assert client.post("/character/wardrobe/buy", json={"item_id": "urban_jacket_04"}, headers=headers).status_code == 403
    locked_character_style = client.put("/character/appearance", json={
        "gender": "male", "skin_tone": "medium", "hair_style": "short", "hair_color": "black",
        "outfit": {"body_type": "slim"},
    }, headers=headers)
    assert locked_character_style.status_code == 403
    cash_character_style = client.post("/character/wardrobe/buy", json={"item_id": "slim"}, headers=headers)
    assert cash_character_style.status_code == 200, cash_character_style.text
    equipped_character_style = client.put("/character/appearance", json={
        "gender": "male", "skin_tone": "medium", "hair_style": "short", "hair_color": "black",
        "outfit": {"body_type": "slim"},
    }, headers=headers)
    assert equipped_character_style.status_code == 200, equipped_character_style.text
    locked_age_style = client.put("/character/appearance", json={
        "gender": "male", "skin_tone": "medium", "hair_style": "short", "hair_color": "black",
        "outfit": {"age_group": "young"},
    }, headers=headers)
    assert locked_age_style.status_code == 403
    age_purchase = client.post("/character/wardrobe/buy", json={"item_id": "young"}, headers=headers)
    assert age_purchase.status_code == 200, age_purchase.text
    age_equipped = client.put("/character/appearance", json={
        "gender": "male", "skin_tone": "medium", "hair_style": "short", "hair_color": "black",
        "outfit": {"age_group": "young"},
    }, headers=headers)
    assert age_equipped.status_code == 200, age_equipped.text


def test_gold_wardrobe_purchase_is_atomic_and_premium_only():
    client = TestClient(app)
    email = "v98.wardrobe.gold@example.test"
    headers = register(client, email)
    with SessionLocal() as db:
        account = db.query(Account).filter(Account.email == email).first()
        db.add(GoldWallet(account_id=account.id, gold=48))
        db.commit()
    cash_route_before = client.post("/character/wardrobe/buy", json={"item_id": "urban_jacket_04"}, headers=headers)
    assert cash_route_before.status_code == 403
    purchase = client.post("/character/wardrobe/buy-gold", json={"item_id": "urban_jacket_04"}, headers=headers)
    assert purchase.status_code == 200, purchase.text
    assert purchase.json()["currency"] == "GOLD"
    assert purchase.json()["gold"] == 36
    character_purchase = client.post("/character/wardrobe/buy-gold", json={"item_id": "athletic"}, headers=headers)
    assert character_purchase.status_code == 200, character_purchase.text
    assert character_purchase.json()["rarity"] == "legendary"
    assert character_purchase.json()["gold"] == 21
    equipped = client.put("/character/appearance", json={
        "gender": "male", "skin_tone": "medium", "hair_style": "short", "hair_color": "black",
        "outfit": {"body_type": "athletic"},
    }, headers=headers)
    assert equipped.status_code == 200, equipped.text
    senior_purchase = client.post("/character/wardrobe/buy-gold", json={"item_id": "senior"}, headers=headers)
    assert senior_purchase.status_code == 200, senior_purchase.text
    assert senior_purchase.json()["rarity"] == "elite"
    assert senior_purchase.json()["gold"] == 11
    special_purchase = client.post("/character/wardrobe/buy-gold", json={"item_id": "dress"}, headers=headers)
    assert special_purchase.status_code == 200, special_purchase.text
    assert special_purchase.json()["rarity"] == "special"
    assert special_purchase.json()["gold"] == 3
    duplicate = client.post("/character/wardrobe/buy-gold", json={"item_id": "urban_jacket_04"}, headers=headers)
    assert duplicate.status_code == 409, duplicate.text


def test_wardrobe_endpoints_require_an_authenticated_account():
    client = TestClient(app)
    assert client.get("/character/wardrobe/catalog").status_code == 401
    assert client.get("/character/wardrobe").status_code == 401
    assert client.post(
        "/character/wardrobe/buy", json={"item_id": "urban_jacket_04"}
    ).status_code == 401
