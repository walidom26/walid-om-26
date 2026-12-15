#!/usr/bin/env python3
"""Import a curated, photoreal Poly Haven CC0 model batch for WISE CITY RP."""
from __future__ import annotations
import concurrent.futures
import hashlib
import json
import os
import pathlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.polyhaven.com"
UA = "WISE-CITY-RP-AssetImporter/1.0 (CC0 game asset ingestion)"
ROOT = pathlib.Path("assets/models/external/polyhaven")
MANIFEST = pathlib.Path("assets/models/external/polyhaven_world_manifest_v60.json")
MAX_ASSETS = 100
MAX_TOTAL_BYTES = 800 * 1024 * 1024
MAX_ONE_ASSET_BYTES = 32 * 1024 * 1024
MIN_NEW_ASSETS = 35
RESOLUTIONS = ("2k", "1k")
QUOTAS = [
    ("Nature", 28),
    ("Furniture", 18),
    ("Decor & Art", 12),
    ("Lighting", 8),
    ("Architecture", 8),
    ("Containers & Storage", 7),
    ("Electronics & Appliances", 5),
    ("Tools & Equipment", 5),
    ("Industrial & Infrastructure", 4),
    ("Apparel & Personal Items", 2),
    ("Vehicles & Transport", 1),
    ("Food & Kitchen", 2),
]
KEYWORDS = {
    "Nature": ("tree","plant","flower","bush","shrub","grass","fern","palm","leaf","ivy","succulent","rock","stone","moss","cactus","branch","hedge","flowerpot"),
    "Furniture": ("chair","sofa","table","desk","cabinet","bed","shelf","wardrobe","bench","stool","drawer","couch","counter","bookcase","locker"),
    "Decor & Art": ("vase","sculpture","painting","mirror","clock","rug","statue","art","decor","ornament","carpet","cushion","curtain","picture","frame"),
    "Lighting": ("lamp","light","chandelier","sconce","streetlight","floodlight","lantern","bulb"),
    "Architecture": ("door","window","railing","stairs","column","facade","balcony","gate","fence","roof","arch","pillar","wall","stair"),
    "Containers & Storage": ("crate","box","barrel","storage","basket","trash","bin","container","case","suitcase","canister"),
    "Electronics & Appliances": ("monitor","computer","radio","camera","phone","television","printer","speaker","keyboard","appliance","screen","laptop"),
    "Tools & Equipment": ("tool","toolbox","wrench","ladder","generator","extinguisher","equipment","cart","wheel","workbench","drill","saw"),
    "Industrial & Infrastructure": ("machine","industrial","pipe","electrical","utility","workshop","transformer","cable","barrier","hydrant","manhole","flood"),
    "Apparel & Personal Items": ("backpack","helmet","bag","clothing","hat","cap","boots","uniform","glove","sunglasses"),
    "Vehicles & Transport": ("car","bicycle","motorcycle","truck","van","scooter","bus","cart","wheelbarrow"),
    "Food & Kitchen": ("kitchen","food","plate","bottle","glass","cookware","coffee","cup","pan","pot","dish"),
}
FACTION_WORDS = ("radio","transceiver","security","camera","barrier","floodlight","hydrant","extinguisher","locker","desk","monitor","laptop","tool","utility","industrial","helmet","backpack")

def request_bytes(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}: {url}")
        return response.read()

def get_json(url: str):
    return json.loads(request_bytes(url).decode("utf-8"))

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()

def safe_rel(value: str) -> pathlib.PurePosixPath:
    value = urllib.parse.unquote(value).replace("\\", "/")
    p = pathlib.PurePosixPath(value)
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise ValueError(f"Unsafe asset-relative path: {value}")
    return p

def top_category(asset: dict) -> str:
    raw = asset.get("category", "")
    if raw:
        return raw.split("/", 1)[0]
    cats = asset.get("categories", [])
    if cats:
        return str(cats[0]).replace("_", " ").title()
    return "Other"

def score_asset(asset: dict, category: str) -> int:
    text = " ".join([
        str(asset.get("name", "")),
        str(asset.get("description", "")),
        " ".join(map(str, asset.get("tags", []))),
        str(asset.get("category", "")),
    ]).lower()
    words = KEYWORDS.get(category, ())
    score = sum(4 for w in words if w in text)
    if category == "Nature" and any(w in text for w in ("tree","flower","plant","palm","bush","grass")):
        score += 12
    if category == "Furniture" and any(w in text for w in ("chair","sofa","desk","table","cabinet","bed")):
        score += 8
    if category in ("Decor & Art", "Lighting") and any(w in text for w in ("decor","luxury","ornate","chandelier","sculpture","vase")):
        score += 5
    return score

def choose_model_file(file_tree: dict):
    for resolution in RESOLUTIONS:
        for fmt in ("gltf", "fbx"):
            group = file_tree.get(fmt, {})
            entry = group.get(resolution, {})
            if not isinstance(entry, dict):
                continue
            # Standard API shape: format -> resolution -> extension -> file metadata.
            for ext in (fmt, "glb" if fmt == "gltf" else "fbx"):
                candidate = entry.get(ext)
                if isinstance(candidate, dict) and candidate.get("url"):
                    return fmt, resolution, candidate
    # Some assets expose a direct file object under a slightly different nesting.
    found = []
    def walk(node, path=()):
        if isinstance(node, dict):
            if node.get("url") and node.get("size"):
                p = "/".join(path).lower()
                if ("gltf" in p or "fbx" in p) and any(r in p for r in RESOLUTIONS):
                    found.append((p, node))
            for k, v in node.items():
                if isinstance(v, (dict, list)):
                    walk(v, path + (str(k),))
        elif isinstance(node, list):
            for v in node:
                walk(v, path)
    walk(file_tree)
    if found:
        p, obj = sorted(found, key=lambda x: (0 if "2k" in x[0] else 1, 0 if "gltf" in x[0] else 1))[0]
        return ("gltf" if "gltf" in p else "fbx"), ("2k" if "2k" in p else "1k"), obj
    return None

def download_one(asset: dict, file_tree: dict):
    selected = choose_model_file(file_tree)
    if not selected:
        return None, "no supported GLTF/FBX file"
    fmt, resolution, main = selected
    include = main.get("include", {})
    dependencies = []
    if isinstance(include, dict):
        for rel, item in include.items():
            if isinstance(item, dict) and item.get("url"):
                dependencies.append((str(rel), item))
    total_est = int(main.get("size", 0)) + sum(int(x.get("size", 0)) for _, x in dependencies)
    if total_est <= 0 or total_est > MAX_ONE_ASSET_BYTES:
        return None, f"asset bundle size outside limit ({total_est} bytes)"
    asset_id = asset["asset_id"]
    dest = ROOT / asset_id
    dest.mkdir(parents=True, exist_ok=True)
    files = []
    items = [(pathlib.PurePosixPath(urllib.parse.urlparse(main["url"]).path).name, main)]
    items.extend((rel, item) for rel, item in dependencies)
    try:
        for rel, item in items:
            relpath = safe_rel(rel)
            target = dest.joinpath(*relpath.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            data = request_bytes(item["url"])
            if item.get("md5") and md5(data).lower() != str(item["md5"]).lower():
                raise ValueError(f"MD5 mismatch: {rel}")
            if len(data) < 64:
                raise ValueError(f"File too small: {rel}")
            target.write_bytes(data)
            files.append({
                "path": target.as_posix(),
                "bytes": len(data),
                "md5": md5(data),
                "sha256": sha256(data),
            })
        # Reject malformed glTF JSON and make sure each declared external resource exists.
        if fmt == "gltf":
            main_path = dest / pathlib.PurePosixPath(urllib.parse.urlparse(main["url"]).path).name
            doc = json.loads(main_path.read_text(encoding="utf-8"))
            missing = []
            for entry in doc.get("buffers", []) + doc.get("images", []):
                uri = entry.get("uri", "")
                if not uri or uri.startswith("data:"):
                    continue
                candidate = (main_path.parent / urllib.parse.unquote(uri)).resolve()
                if not candidate.exists():
                    candidate2 = dest / pathlib.PurePosixPath(urllib.parse.unquote(uri)).name
                    if not candidate2.exists():
                        missing.append(uri)
            if missing:
                raise ValueError("missing glTF dependencies: " + ", ".join(missing[:5]))
        return {
            "asset_id": asset_id,
            "name": asset.get("name", asset_id),
            "category": asset.get("category", top_category(asset)),
            "category_group": top_category(asset),
            "tags": asset.get("tags", []),
            "description": asset.get("description", ""),
            "authors": list(asset.get("authors", {}).keys()),
            "polycount": asset.get("polycount"),
            "dimensions_mm": asset.get("dimensions"),
            "selected_format": fmt,
            "resolution": resolution,
            "license": "CC0-1.0",
            "source": "Poly Haven",
            "source_url": f"https://polyhaven.com/a/{asset_id}",
            "files": files,
            "total_bytes": sum(x["bytes"] for x in files),
            "faction_environment_relevance": any(w in (asset_id + " " + asset.get("name", "") + " " + " ".join(asset.get("tags", []))).lower() for w in FACTION_WORDS),
        }, None
    except Exception as exc:
        # Remove partial files for this asset; never record incomplete models.
        for path in dest.rglob("*"):
            if path.is_file():
                path.unlink()
        for path in sorted(dest.rglob("*"), reverse=True):
            if path.is_dir():
                path.rmdir()
        if dest.exists():
            dest.rmdir()
        return None, str(exc)

def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    existing = {p.name.lower() for p in ROOT.iterdir() if p.is_dir()}
    # Existing Poly Haven assets in the project are retained and never downloaded again.
    raw = get_json(f"{API}/assets?type=models")
    candidates = []
    for asset_id, meta in raw.items():
        if asset_id.lower() in existing:
            continue
        category = top_category(meta)
        if category not in dict(QUOTAS):
            continue
        item = dict(meta)
        item["asset_id"] = asset_id
        item["category_group"] = category
        item["score"] = score_asset(item, category)
        candidates.append(item)

    selected = []
    used = set()
    for category, quota in QUOTAS:
        group = [x for x in candidates if x["category_group"] == category]
        group.sort(key=lambda x: (x["score"], x.get("polycount") or 0, x["asset_id"]), reverse=True)
        for item in group[:quota]:
            if len(selected) >= MAX_ASSETS:
                break
            selected.append(item)
            used.add(item["asset_id"])
    # Fill unused slots with additional relevant CC0 real-world props.
    remainder = [x for x in candidates if x["asset_id"] not in used]
    remainder.sort(key=lambda x: (x["score"], x.get("download_count") or 0), reverse=True)
    selected.extend(remainder[:max(0, MAX_ASSETS - len(selected))])

    print(f"Poly Haven models available={len(raw)} candidates_after_existing_filter={len(candidates)} selected={len(selected)}")
    records, failures, total = [], [], 0
    # Query file manifests sequentially to keep API traffic polite.
    prepared = []
    for item in selected:
        try:
            ft = get_json(f"{API}/files/{urllib.parse.quote(item['asset_id'])}")
            choice = choose_model_file(ft)
            if not choice:
                failures.append({"asset_id": item["asset_id"], "error": "no GLTF/FBX download"})
                continue
            main_file = choice[2]
            size = int(main_file.get("size", 0)) + sum(int(x.get("size", 0)) for x in (main_file.get("include", {}) or {}).values() if isinstance(x, dict))
            if size <= 0 or size > MAX_ONE_ASSET_BYTES or total + size > MAX_TOTAL_BYTES:
                failures.append({"asset_id": item["asset_id"], "error": f"size budget skipped ({size} bytes)"})
                continue
            total += size
            prepared.append((item, ft))
        except Exception as exc:
            failures.append({"asset_id": item["asset_id"], "error": str(exc)})
        time.sleep(0.08)

    print(f"Prepared {len(prepared)} model bundles, estimated bytes={total}")
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(download_one, item, ft) for item, ft in prepared]
        for future in concurrent.futures.as_completed(futures):
            record, error = future.result()
            if record:
                records.append(record)
                print(f"IMPORTED {record['asset_id']} {record['total_bytes']} bytes ({record['category_group']})")
            else:
                failures.append({"error": error})
                print(f"SKIPPED {error}")

    records.sort(key=lambda x: (x["category_group"], x["asset_id"]))
    counts = {}
    for record in records:
        counts[record["category_group"]] = counts.get(record["category_group"], 0) + 1
    manifest = {
        "schema": "wise-city-polyhaven-world-assets-v60",
        "status": "verified_download_batch",
        "source": "Poly Haven public API",
        "license": "CC0-1.0",
        "api_credit_required": "Powered by Poly Haven",
        "new_unique_models": len(records),
        "total_downloaded_bytes": sum(x["total_bytes"] for x in records),
        "category_counts": counts,
        "existing_asset_ids_skipped": sorted(existing),
        "failed_or_skipped": failures,
        "models": records,
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"V60 RESULT: {len(records)} models, {manifest['total_downloaded_bytes']} bytes; categories={counts}")
    if len(records) < MIN_NEW_ASSETS:
        raise SystemExit(f"Only {len(records)} complete models imported; minimum is {MIN_NEW_ASSETS}. Refusing success.")

if __name__ == "__main__":
    main()
