#!/usr/bin/env python3
import hashlib, json, struct, unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.fetch_mint_cc0_asset_batch import ASSETS, inspect_glb, validate_asset_payload

def synthetic_glb(triangles: int) -> bytes:
 count = triangles * 3
 doc = {"asset":{"version":"2.0"},"meshes":[{"primitives":[{"attributes":{"POSITION":0},"indices":1}]}],
        "accessors":[{"count":count},{"count":count}],"materials":[{}],"images":[{},{},{}],"animations":[],"skins":[]}
 chunk = json.dumps(doc,separators=(",",":")).encode()
 chunk += b" " * ((4-len(chunk)%4)%4)
 total = 12+8+len(chunk)
 return b"glTF"+struct.pack("<II",2,total)+struct.pack("<II",len(chunk),0x4E4F534A)+chunk

class MintAssetBatchTests(unittest.TestCase):
 def test_manifest_has_21_unique_mint_cdn_assets(self):
  self.assertEqual(len(ASSETS),21)
  self.assertEqual(len({x["cdn_id"] for x in ASSETS}),21)
  self.assertEqual(len({x["filename"] for x in ASSETS}),21)
  for item in ASSETS:
   self.assertEqual(len(item["cdn_id"]),64)
   self.assertIn(item["category"],{"buildings","interiors","medical"})
   self.assertTrue(item["source"].startswith("https://mint.gg/free-3d-models/"))
 def test_glb_v2_facts_are_parsed(self):
  facts=inspect_glb(synthetic_glb(123))
  self.assertEqual(facts,{"triangles":123,"meshes":1,"materials":1,"images":3,"animations":0,"skins":0})
 def test_hash_and_triangle_count_are_enforced(self):
  payload=synthetic_glb(123)
  item={"id":"test","sha256":hashlib.sha256(payload).hexdigest(),"triangles":123}
  self.assertEqual(validate_asset_payload(item,payload)["triangles"],123)
  item["triangles"]=124
  with self.assertRaises(ValueError): validate_asset_payload(item,payload)
 def test_invalid_glb_is_rejected(self):
  with self.assertRaises(ValueError): inspect_glb(b"not a GLB")
if __name__=="__main__": unittest.main()
