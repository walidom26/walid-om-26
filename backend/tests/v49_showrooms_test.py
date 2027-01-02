"""V49 showroom catalog contract. Run with PYTHONPATH=backend python backend/tests/v49_showrooms_test.py."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v49_showrooms.db")
os.environ["JWT_SECRET"] = "test-only-v49-showroom-secret"
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_showroom_catalog_is_split_and_civilian_only():
    response = client.get("/vehicles/showrooms")
    assert response.status_code == 200
    showrooms = response.json()
    assert [item["id"] for item in showrooms] == ["standard", "luxury", "sports", "motorcycles", "legendary", "commercial"]
    ids = []
    for showroom in showrooms:
        vehicles = showroom["vehicles"]
        assert vehicles, f"empty showroom: {showroom['id']}"
        assert all(vehicle["price"] > 0 for vehicle in vehicles)
        ids.extend(vehicle["id"] for vehicle in vehicles)
    assert len(ids) == len(set(ids)), "a vehicle must not appear in multiple showrooms"
    by_id = {item["id"]: item["vehicles"] for item in showrooms}
    assert all(v["category"] == "luxury" for v in by_id["luxury"])
    assert all(v["category"] == "sports" for v in by_id["sports"])
    assert all(v["category"] == "legendary" for v in by_id["legendary"])
    assert all(v["category"] == "motorcycle" for v in by_id["motorcycles"])
    assert all(v["category"] == "delivery" for v in by_id["commercial"])
    assert "delivery_van" in {v["id"] for v in by_id["commercial"]}
    assert all(v["category"] not in {"luxury", "sports", "motorcycle", "delivery"} for v in by_id["standard"])

if __name__ == "__main__":
    test_showroom_catalog_is_split_and_civilian_only()
    print("V49_SHOWROOMS_TEST_PASSED")
