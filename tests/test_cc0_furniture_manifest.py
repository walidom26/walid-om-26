import hashlib
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "assets/models/external/cc0_mint/asset_manifest.json"

def test_cc0_furniture_manifest_and_payloads():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert data["license"] == "CC0-1.0"
    assert data["model_count"] == len(data["assets"]) == 24
    assert sum(item["category"] == "furniture" for item in data["assets"]) == 11
    assert sum(item["category"] == "buildings" for item in data["assets"]) == 13
    assert data["asset_bytes_total"] == sum(int(item["expected_bytes"]) for item in data["assets"])
    seen = set()
    for item in data["assets"]:
        assert item["license"] == "CC0-1.0"
        path = ROOT / item["path"]
        assert path.is_file(), item["path"]
        raw = path.read_bytes()
        assert len(raw) == item["expected_bytes"], item["id"]
        assert hashlib.sha256(raw).hexdigest() == item["sha256"], item["id"]
        assert raw[:4] == b"glTF", item["id"]
        version, declared_size = struct.unpack_from("<II", raw, 4)
        assert version == 2 and declared_size == len(raw), item["id"]
        assert item["id"] not in seen
        seen.add(item["id"])
