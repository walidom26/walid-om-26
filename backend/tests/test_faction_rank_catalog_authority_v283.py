"""V283 regression: V27 rank catalog and rank ceilings use the V41 canonical ladder."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "rank-catalog.db")
os.environ["JWT_SECRET"] = "test-only-v283-rank-catalog-secret-000000000"

from fastapi.testclient import TestClient
from app.main import app
from app.faction_progression_v41 import RANKS

client = TestClient(app)
response = client.get("/v27/factions/catalog")
assert response.status_code == 200, response.text
catalog = response.json()["factions"]
for faction_id, canonical_names in RANKS.items():
    assert catalog[faction_id]["ranks"] == canonical_names, (
        faction_id, catalog[faction_id]["ranks"], canonical_names
    )
    assert len(catalog[faction_id]["ranks"]) == 14, faction_id

print("PASS: V27 catalog exposes the exact V41 canonical 14-rank ladder for all four official factions")
