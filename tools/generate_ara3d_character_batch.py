#!/usr/bin/env python3
"""Prepare and validate a pinned Ara3D CC0 character batch for WISE CITY RP."""
from __future__ import annotations
import argparse, hashlib, json, shutil, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data/ara3d_character_catalog.json"
OUT = ROOT / "assets/models/characters/ara3d"
ROLE_PRESETS = [
    ("ara3d-police-officer", "شرطي", "police", "The Police Officer (USA)", {"name":"ara3d-police-officer","outfitPattern":"solid","outfitTint":"#1b2e45"}),
    ("ara3d-motorcycle-cop", "شرطي دراجات نارية", "police", "The Motorcycle Cop", {"name":"ara3d-motorcycle-cop","outfitPattern":"solid","outfitTint":"#1b2e45"}),
    ("ara3d-soldier", "جندي", "army", "The Soldier", {"name":"ara3d-soldier"}),
    ("ara3d-republican-guard", "الحرس الجمهوري", "republican_guard", "The Soldier", {"name":"ara3d-republican-guard","outfitPattern":"solid","outfitTint":"#203b2b"}),
    ("ara3d-army-medic", "مسعف عسكري", "army_medic", "The Army Medic", {"name":"ara3d-army-medic"}),
    ("ara3d-doctor", "طبيب", "ems", "The Doctor", {"name":"ara3d-doctor"}),
    ("ara3d-nurse", "ممرض", "ems", "The Nurse", {"name":"ara3d-nurse"}),
    ("ara3d-paramedic", "مسعف", "ems", "The Paramedic", {"name":"ara3d-paramedic"}),
    ("ara3d-security-guard", "حارس أمن", "security", "The Security Guard", {"name":"ara3d-security-guard","outfitPattern":"solid","outfitTint":"#1c2530"}),
]
CIVILIAN_COUNT = 40

def catalog_entries():
    entries = []
    for ident, label, role, preset, params in ROLE_PRESETS:
        entries.append({"id":ident,"label_ar":label,"role":role,"preset":preset,"file":ident+".glb"})
    for seed in range(1, CIVILIAN_COUNT + 1):
        ident = f"ara3d-civilian-{seed:02d}"
        entries.append({"id":ident,"label_ar":f"مظهر مدني {seed:02d}","role":"civilian","preset":"Random","seed":seed,"file":ident+".glb"})
    return entries

def write_catalog(entries):
    CATALOG.parent.mkdir(parents=True, exist_ok=True)
    CATALOG.write_text(json.dumps({"schema_version":1,"source":"Ara3D Gen 0.28.0","characters":entries},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def prepare():
    params_dir = ROOT / ".tmp/ara3d_params"
    shutil.rmtree(params_dir, ignore_errors=True)
    params_dir.mkdir(parents=True)
    for ident, label, role, preset, params in ROLE_PRESETS:
        doc = {"$schema":"https://ara3dgen.com/schemas/character.v1.json","kind":"ara-character","version":1,"preset":preset,"params":params}
        (params_dir / f"{ident}.json").write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    write_catalog(catalog_entries())
    print(f"Prepared {len(ROLE_PRESETS)} role presets and {CIVILIAN_COUNT} random civilian seeds.")

def inspect_glb(path: Path):
    payload = path.read_bytes()
    if len(payload) < 20 or payload[:4] != b"glTF":
        raise ValueError(f"{path.name}: invalid GLB header")
    version, total = struct.unpack_from("<II", payload, 4)
    if version != 2 or total != len(payload):
        raise ValueError(f"{path.name}: invalid GLB v2 length/version")
    offset, doc = 12, None
    while offset + 8 <= len(payload):
        chunk_len, chunk_type = struct.unpack_from("<II", payload, offset)
        offset += 8
        chunk = payload[offset:offset+chunk_len]
        if len(chunk) != chunk_len:
            raise ValueError(f"{path.name}: truncated GLB chunk")
        if chunk_type == 0x4E4F534A:
            doc = json.loads(chunk.decode("utf-8").rstrip(" \t\r\n\0"))
            break
        offset += chunk_len
    if doc is None:
        raise ValueError(f"{path.name}: missing glTF JSON chunk")
    triangles = 0
    accessors = doc.get("accessors", [])
    for mesh in doc.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            mode = primitive.get("mode", 4)
            if "indices" in primitive:
                count = int(accessors[int(primitive["indices"])]["count"])
            else:
                position_index = int(primitive.get("attributes", {}).get("POSITION", -1))
                count = int(accessors[position_index]["count"]) if position_index >= 0 else 0
            if mode == 4: triangles += count // 3
            elif mode in (5, 6): triangles += max(0, count - 2)
    animations = [str(a.get("name","")) for a in doc.get("animations", [])]
    lower = [name.lower() for name in animations]
    for required in ("idle", "walk", "run"):
        if not any(required in name for name in lower):
            raise ValueError(f"{path.name}: missing {required} animation; found {animations}")
    if not doc.get("skins"):
        raise ValueError(f"{path.name}: no rigged skin/skeleton")
    if not doc.get("meshes") or not doc.get("materials"):
        raise ValueError(f"{path.name}: missing mesh or material")
    if not 5000 <= triangles <= 120000:
        raise ValueError(f"{path.name}: triangle count outside mobile target: {triangles}")
    if len(payload) > 25_000_000:
        raise ValueError(f"{path.name}: exceeds 25 MB mobile asset limit")
    return {"sha256":hashlib.sha256(payload).hexdigest(),"bytes":len(payload),"triangles":triangles,
            "meshes":len(doc.get("meshes",[])),"materials":len(doc.get("materials",[])),
            "images":len(doc.get("images",[])),"skins":len(doc.get("skins",[])),"animations":animations}

def find_glb(folder: Path, stem: str) -> Path:
    candidates = [folder / f"{stem}.glb", folder / f"{stem.replace('_','-')}.glb", folder / f"{stem.replace('-','_')}.glb"]
    for candidate in candidates:
        if candidate.is_file(): return candidate
    raise FileNotFoundError(f"Missing Ara3D export {stem}.glb in {folder}")

def collect(random_dir: Path, roles_dir: Path):
    OUT.mkdir(parents=True, exist_ok=True)
    records, entries = [], catalog_entries()
    for seed in range(1, CIVILIAN_COUNT + 1):
        source = find_glb(random_dir, f"random-{seed}")
        ident = f"ara3d-civilian-{seed:02d}"
        shutil.copy2(source, OUT / f"{ident}.glb")
    for ident, label, role, preset, params in ROLE_PRESETS:
        source = find_glb(roles_dir, ident)
        shutil.copy2(source, OUT / f"{ident}.glb")
    for entry in entries:
        path = OUT / entry["file"]
        if not path.is_file(): raise FileNotFoundError(f"Missing generated character: {path}")
        facts = inspect_glb(path)
        entry.update(facts)
        records.append({"id":entry["id"],"file":entry["file"],"label_ar":entry["label_ar"],"role":entry["role"],
                        "preset":entry.get("preset",""),"seed":entry.get("seed"),**facts})
    if len({item["sha256"] for item in records}) != len(records):
        raise ValueError("Ara3D produced duplicate character files; refusing to import repeated models.")
    write_catalog(entries)
    manifest = {"schema_version":1,"source":"Ara3D Gen 0.28.0","asset_count":len(records),
                "random_civilian_count":CIVILIAN_COUNT,"role_preset_count":len(ROLE_PRESETS),
                "detail":"medium","animations":["idle","walk","run"],"license":"MakeHuman CC0 1.0; CMU motion capture source terms",
                "assets":records}
    (OUT / "manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    license_text = """# Ara3D character batch — WISE CITY RP

- Generator: Ara3D Gen 0.28.0; CLI source code is MIT licensed.
- Character base data: MakeHuman character assets, CC0 1.0 Universal.
- Animation source: Carnegie Mellon University Graphics Lab Motion Capture Database. The source permits commercial use under its terms; motion data is not redistributed as a standalone dataset.
- Imported output: 49 rigged GLB characters, medium detail, with idle/walk/run animation clips.
- Integrity: each GLB has a SHA-256 digest, byte size, triangle count, skeleton and animation facts in the generated manifest.

The game uses generated character exports, not the Ara3D generator's source data archive. Retain this notice and acknowledge the CMU Graphics Lab Motion Capture Database in game credits.
"""
    license_path = ROOT / "LICENSES/ARA3D_CHARACTER_BATCH.md"
    license_path.parent.mkdir(parents=True, exist_ok=True)
    license_path.write_text(license_text,encoding="utf-8")
    print(f"Validated and collected {len(records)} Ara3D characters ({sum(x['bytes'] for x in records)/1e6:.1f} MB).")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--random-dir", default=".tmp/ara3d_random")
    parser.add_argument("--roles-dir", default=".tmp/ara3d_roles")
    args = parser.parse_args()
    if args.prepare == args.collect:
        parser.error("choose exactly one of --prepare or --collect")
    if args.prepare: prepare()
    else: collect(ROOT / args.random_dir, ROOT / args.roles_dir)

if __name__ == "__main__":
    main()
