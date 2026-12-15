"""V54: the rejected fishing loop is absent and car racing is the replacement."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v54_racing.db")
os.environ["JWT_SECRET"] = "test-only-v54-racing-secret-not-for-production"

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_v22_jobs_replace_fishing_with_car_racing():
    response = client.get("/v22/jobs")
    assert response.status_code == 200, response.text
    jobs = {item["id"]: item for item in response.json()}
    assert "fisher" not in jobs
    assert "street_racer" in jobs
    racer = jobs["street_racer"]
    assert racer["name"] == "متسابق سيارات"
    assert racer["min_level"] == 2
    assert len(racer["stages"]) == 4
    assert "خط النهاية" in racer["route"]


if __name__ == "__main__":
    test_v22_jobs_replace_fishing_with_car_racing()
    print("V54_RACING_REPLACEMENT_TESTS_PASSED")
