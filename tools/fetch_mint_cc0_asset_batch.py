#!/usr/bin/env python3
"""Download and strictly validate a pinned batch of CC0 Mint GLB assets."""
from __future__ import annotations
import hashlib, json, struct, time, urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MAX_ASSET_BYTES = 6 * 1024 * 1024
USER_AGENT = "WISE-CITY-RP-CC0-Asset-Importer/1.0"
ASSETS: list[dict[str, Any]] = [
 {"id":"modern_apartment_building","category":"buildings","filename":"modern_apartment_building.glb","source":"https://mint.gg/free-3d-models/modern-apartment-building","sha256":"6023ae2d514a445951aad8bdb6e796e9c606302a8f38ab305e0a274d6867666a","triangles":19016},
 {"id":"modern_commercial_building","category":"buildings","filename":"modern_commercial_building.glb","source":"https://mint.gg/free-3d-models/modern-commercial-building","sha256":"3094f93bea5b77c8ff2e29b1de8067310a795b3e6d4f00b5cfbdd3475c5809e5","triangles":19450},
 {"id":"modern_library_building","category":"buildings","filename":"modern_library_building.glb","source":"https://mint.gg/free-3d-models/modern-library-building","sha256":"ef4959b14af32269f0a8b24e71c09d74f3a31e91f000cdc13a2f7d344ab35376","triangles":19494},
 {"id":"modern_university_building","category":"buildings","filename":"modern_university_building.glb","source":"https://mint.gg/free-3d-models/modern-university-building","sha256":"eeb5be2565f5c5a2722f4bc0744e17e994a4083818afd72dd3328f8a520d847c","triangles":19342},
 {"id":"city_hall_building","category":"buildings","filename":"city_hall_building.glb","source":"https://mint.gg/free-3d-models/city-hall-building","sha256":"ea181258a875e15d06a0f78d634c76ad1a37a23938096c94fa1a76762c7a7dee","triangles":18760},
 {"id":"modern_coffee_shop","category":"buildings","filename":"modern_coffee_shop.glb","source":"https://mint.gg/free-3d-models/modern-coffee-shop","sha256":"55c9b37b7894ebcc26d90528a9300e01fd9dce2a66922ba47606d6b4d545ffc2","triangles":19212},
 {"id":"modern_police_station","category":"buildings","filename":"modern_police_station.glb","source":"https://mint.gg/free-3d-models/modern-police-station","sha256":"188fb13f24b429e00ed083c7f1a86969e9529ee20a4911de4e42afe0b5df0b9b","triangles":18390},
 {"id":"modern_shopping_mall","category":"buildings","filename":"modern_shopping_mall.glb","source":"https://mint.gg/free-3d-models/modern-shopping-mall","sha256":"d9ac57849f2d979cb0f5de0ec2dd83b3b40b1c6f221297bdffff07a2f028869a","triangles":19466},
 {"id":"modern_office_building","category":"buildings","filename":"modern_office_building.glb","source":"https://mint.gg/free-3d-models/modern-office-building","sha256":"a2b88193aab476371d7f6775878bf43e6ff7366f1defb2578e01f3c774d9b1f3","triangles":19482},
 {"id":"natural_history_museum","category":"buildings","filename":"natural_history_museum.glb","source":"https://mint.gg/free-3d-models/natural-history-museum","sha256":"6ab58500234ca8615a56b6fa20f710e8327248383a675a5445e9865c5a4b625b","triangles":19308},
 {"id":"parliament_building","category":"buildings","filename":"parliament_building.glb","source":"https://mint.gg/free-3d-models/parliament-building","sha256":"a055b109f4a4eb058ae4f88cfeeced1fb70cd360c172273b7a545391988ea021","triangles":19266},
 {"id":"police_station_interior","category":"interiors","filename":"police_station_interior.glb","source":"https://mint.gg/free-3d-models/police-station-interior","sha256":"38ab43ac890cbdaad9cc9cfba943bafa4c449d534e6397deaeee1333e969c602","triangles":18786},
 {"id":"prison_cell_interior","category":"interiors","filename":"prison_cell_interior.glb","source":"https://mint.gg/free-3d-models/prison-cell-interior","sha256":"8e245752fb8194875a975fcf0db1d42d355d2afde584ee9d433a1e52ec1ebeb3","triangles":19986},
 {"id":"pub_bar_interior","category":"interiors","filename":"pub_bar_interior.glb","source":"https://mint.gg/free-3d-models/pub-bar-interior","sha256":"19b9954666ba426fefe159bb660e402032dac9a3db51c12ba06f6f36f0d0fbd2","triangles":19720},
 {"id":"office_reception_lobby","category":"interiors","filename":"office_reception_lobby.glb","source":"https://mint.gg/free-3d-models/office-reception-lobby","sha256":"b57f54eaa83a40a2c08fe30acc5cc2b66eade6dcb8a8a13e8ceac9c7b9a66141","triangles":19112},
 {"id":"school_chemistry_lab","category":"interiors","filename":"school_chemistry_lab.glb","source":"https://mint.gg/free-3d-models/school-chemistry-lab","sha256":"32b9dbc7cfbe29ee6b82ba8dec0872804a7793ab4245dd1dbc3afced1504b38b","triangles":19960},
 {"id":"modern_classroom_interior","category":"interiors","filename":"modern_classroom_interior.glb","source":"https://mint.gg/free-3d-models/modern-classroom-interior","sha256":"2c9fadd778618547010b4120c4a5027deaf471361808e086936bf2ebd973195e","triangles":19548},
 {"id":"doctor_consultation_room","category":"interiors","filename":"doctor_consultation_room.glb","source":"https://mint.gg/free-3d-models/doctor-consultation-room","sha256":"bf47119596e7eec82c8498e5d10567dc9c1919952f98392697acf384d66c8694","triangles":19224},
 {"id":"dental_clinic_room","category":"interiors","filename":"dental_clinic_room.glb","source":"https://mint.gg/free-3d-models/dental-clinic-room","sha256":"f80ae5cdb2758188876768337dd88c4c5384c42202f6b80d27c5311974995bfc","triangles":19766},
 {"id":"adjustable_hospital_bed","category":"medical","filename":"adjustable_hospital_bed.glb","source":"https://mint.gg/free-3d-models/adjustable-hospital-bed","sha256":"617638f1fecda1335e7639c972810a9bf08d4d5ac912620ea3968df2312a808c","triangles":19814},
 {"id":"ambulance_medical_stretcher","category":"medical","filename":"ambulance_medical_stretcher.glb","source":"https://mint.gg/free-3d-models/ambulance-medical-stretcher","sha256":"7d6e779be71b1e774d39b1e7efc832aeefc461e01a948fcecab32c93b22998ab","triangles":18914},
 {"id":"ct_scanner_machine","category":"medical","filename":"ct_scanner_machine.glb","source":"https://mint.gg/free-3d-models/ct-scanner-machine","sha256":"4bdb1945455276e0ec725295a03bcbcc507110b3f9cd6c2e47cc6dba52eeab5a","triangles":19960},
]
DESTINATIONS = {
 "buildings": ROOT / "assets/models/external/cc0_buildings/mint",
 "interiors": ROOT / "assets/models/external/cc0_interiors/mint",
 "medical": ROOT / "assets/models/external/cc0_medical/mint",
}

def inspect_glb(payload: bytes) -> dict[str, int]:
 if len(payload) < 20 or payload[:4] != b"glTF": raise ValueError("not a GLB file")
 version, total_length = struct.unpack_from("<II", payload, 4)
 if version != 2 or total_length != len(payload): raise ValueError("invalid GLB v2 header or length")
 json_length, chunk_type = struct.unpack_from("<II", payload, 12)
 if chunk_type != 0x4E4F534A or 20 + json_length > len(payload): raise ValueError("missing glTF JSON chunk")
 doc = json.loads(payload[20:20 + json_length].decode("utf-8").rstrip(" \t\r\n\0"))
 accessors = doc.get("accessors", [])
 triangles = 0
 for mesh in doc.get("meshes", []):
  for primitive in mesh.get("primitives", []):
   if primitive.get("mode", 4) != 4: continue
   accessor_index = primitive.get("indices")
   if accessor_index is None: accessor_index = primitive.get("attributes", {}).get("POSITION")
   if accessor_index is None or accessor_index >= len(accessors): raise ValueError("invalid triangle accessor")
   triangles += int(accessors[accessor_index].get("count", 0)) // 3
 return {"triangles":triangles,"meshes":len(doc.get("meshes",[])),"materials":len(doc.get("materials",[])),
         "images":len(doc.get("images",[])),"animations":len(doc.get("animations",[])),"skins":len(doc.get("skins",[]))}

def validate_asset_payload(asset: dict[str, Any], payload: bytes) -> dict[str, int]:
 digest = hashlib.sha256(payload).hexdigest()
 if digest != asset["sha256"]: raise ValueError(f"{asset['id']}: SHA-256 mismatch: {digest}")
 facts = inspect_glb(payload)
 expected = {"triangles":int(asset["triangles"]),"meshes":1,"materials":1,"images":3,"animations":0,"skins":0}
 if facts != expected: raise ValueError(f"{asset['id']}: expected {expected}, got {facts}")
 return facts

def download(url: str) -> bytes:
 last_error = None
 for attempt in range(1,4):
  try:
   request = urllib.request.Request(url, headers={"User-Agent":USER_AGENT})
   with urllib.request.urlopen(request, timeout=90) as response: payload = response.read(MAX_ASSET_BYTES + 1)
   if len(payload) > MAX_ASSET_BYTES: raise ValueError("asset exceeds 6 MiB safety limit")
   if len(payload) < 100_000: raise ValueError(f"asset unexpectedly small: {len(payload)} bytes")
   return payload
  except Exception as error:
   last_error = error
   if attempt < 3: time.sleep(attempt * 2)
 raise RuntimeError(f"download failed after retries: {last_error}")

def import_batch() -> dict[str, Any]:
 records = []
 for asset in ASSETS:
  destination_dir = DESTINATIONS[asset["category"]]
  destination_dir.mkdir(parents=True, exist_ok=True)
  destination = destination_dir / asset["filename"]
  url = "https://cdn.mint.gg/owned-artifacts/" + asset["sha256"]
  payload = destination.read_bytes() if destination.is_file() else b""
  try:
   facts = validate_asset_payload(asset, payload) if payload else None
  except Exception:
   facts = None
  if facts is None:
   payload = download(url)
   facts = validate_asset_payload(asset, payload)
   destination.write_bytes(payload)
  records.append({"id":asset["id"],"category":asset["category"],"path":destination.relative_to(ROOT).as_posix(),
                  "source":asset["source"],"download_url":url,"license":"CC0 1.0 Universal",
                  "sha256":asset["sha256"],"bytes":len(payload),**facts})
  print(f"VERIFIED {asset['id']}: {len(payload):,} bytes; {facts['triangles']:,} triangles")
 manifest = {"schema_version":1,"source_library":"Mint free 3D models","license":"CC0 1.0 Universal",
             "asset_count":len(records),"assets":records}
 manifest_path = ROOT / "assets/models/external/cc0_mint_batch_manifest.json"
 manifest_path.parent.mkdir(parents=True,exist_ok=True)
 manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 license_path = ROOT / "LICENSES/MINT_CC0_ASSET_BATCH.md"
 license_path.parent.mkdir(parents=True,exist_ok=True)
 lines = ["# Mint CC0 3D asset batch","","All assets are published by Mint under **CC0 1.0 Universal**. Each source page records the model facts and license. Binary files are SHA-256 pinned and structurally validated before being written.","","| Asset | Category | Triangles | SHA-256 | Source |","|---|---|---:|---|---|"]
 for item in records:
  lines.append(f"| {item['id']} | {item['category']} | {item['triangles']:,} | {item['sha256']} | [Mint model page]({item['source']}) |")
 lines += ["","The imported GLBs are static meshes. The importer rejects unexpected skins or animation clips; no rigging or animation is claimed for this batch.",""]
 license_path.write_text("\n".join(lines),encoding="utf-8")
 print(f"Imported and verified {len(records)} CC0 GLB assets.")
 return manifest

if __name__ == "__main__": import_batch()
