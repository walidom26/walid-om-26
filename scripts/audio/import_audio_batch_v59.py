#!/usr/bin/env python3
"""Download and verify selected CC0 vehicle/racing/emergency audio from OpenGameArt."""
from __future__ import annotations
import hashlib, json, pathlib, urllib.request, urllib.error

ROOT = pathlib.Path("assets/audio/library")
DEST = ROOT / "vehicles-emergency-v59"
DEST.mkdir(parents=True, exist_ok=True)

SOURCES = [
    {"name":"racing_engine_loop_0.wav","url":"https://opengameart.org/sites/default/files/loop_0.wav","kind":"wav","creator":"domasx2","page":"https://opengameart.org/content/racing-car-engine-sound-loops","license":"CC0-1.0","role":"racing_engine_loop","note":"Pitch variant; source author notes loops are quiet."},
    {"name":"racing_engine_loop_1.wav","url":"https://opengameart.org/sites/default/files/loop_1.wav","kind":"wav","creator":"domasx2","page":"https://opengameart.org/content/racing-car-engine-sound-loops","license":"CC0-1.0","role":"racing_engine_loop","note":"Pitch variant; source author notes loops are quiet."},
    {"name":"racing_engine_loop_2.wav","url":"https://opengameart.org/sites/default/files/loop_2.wav","kind":"wav","creator":"domasx2","page":"https://opengameart.org/content/racing-car-engine-sound-loops","license":"CC0-1.0","role":"racing_engine_loop","note":"Pitch variant; source author notes loops are quiet."},
    {"name":"racing_engine_loop_3.wav","url":"https://opengameart.org/sites/default/files/loop_3.wav","kind":"wav","creator":"domasx2","page":"https://opengameart.org/content/racing-car-engine-sound-loops","license":"CC0-1.0","role":"racing_engine_loop","note":"Pitch variant; source author notes loops are quiet."},
    {"name":"racing_engine_loop_4.wav","url":"https://opengameart.org/sites/default/files/loop_4.wav","kind":"wav","creator":"domasx2","page":"https://opengameart.org/content/racing-car-engine-sound-loops","license":"CC0-1.0","role":"racing_engine_loop","note":"Pitch variant; source author notes loops are quiet."},
    {"name":"racing_engine_loop_5.wav","url":"https://opengameart.org/sites/default/files/loop_5.wav","kind":"wav","creator":"domasx2","page":"https://opengameart.org/content/racing-car-engine-sound-loops","license":"CC0-1.0","role":"racing_engine_loop","note":"Pitch variant; source author notes loops are quiet."},
    {"name":"car_engine_start_01.wav","url":"https://opengameart.org/sites/default/files/generic_car_startengine.wav","kind":"wav","creator":"looneybits","page":"https://opengameart.org/content/car-engine-start-01","license":"CC0-1.0","role":"vehicle_engine_start"},
    {"name":"car_engine_start_02.wav","url":"https://opengameart.org/sites/default/files/generic_car_startengine_1.wav","kind":"wav","creator":"looneybits","page":"https://opengameart.org/content/car-engine-start-01","license":"CC0-1.0","role":"vehicle_engine_start"},
    {"name":"car_engine_start_03.wav","url":"https://opengameart.org/sites/default/files/engine_start_up_01.wav","kind":"wav","creator":"looneybits","page":"https://opengameart.org/content/car-engine-start-up-02","license":"CC0-1.0","role":"vehicle_engine_start"},
    {"name":"car_signal.wav","url":"https://opengameart.org/sites/default/files/car2.wav","kind":"wav","creator":"Yaroslav_Novikov","page":"https://opengameart.org/content/car-signal","license":"CC0-1.0","role":"vehicle_signal"},
    {"name":"flood_warning_siren.ogg","url":"https://opengameart.org/sites/default/files/storm_3_siren.ogg","kind":"ogg","creator":"TinyWorlds","page":"https://opengameart.org/content/storm-siren","license":"CC0-1.0","role":"environmental_emergency_siren","note":"Flood-warning siren mixed with storm/rain; not a police siren."},
    {"name":"alarm_alert.wav","url":"https://opengameart.org/sites/default/files/alarm.wav","kind":"wav","creator":"Frenchyboy","page":"https://opengameart.org/content/alarm-2","license":"CC0-1.0","role":"alarm_alert"}
]

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def load_hashes(path: pathlib.Path) -> set[str]:
    if not path.exists():
        return set()
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        return {x.get("sha256") for x in obj.get("files", []) if x.get("sha256")}
    except Exception:
        return set()

known = load_hashes(ROOT / "audio_manifest_v56.json")
known |= load_hashes(ROOT / "audio_manifest_v57.json")
records, failures, duplicates = [], [], []
for item in SOURCES:
    req = urllib.request.Request(item["url"], headers={"User-Agent":"WISE-CITY-RP-CC0-asset-import/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=45) as response:
            data = response.read()
            status = response.status
            content_type = response.headers.get("Content-Type", "")
        if status != 200 or len(data) < 1024:
            raise ValueError(f"bad response status={status}, bytes={len(data)}")
        if item["kind"] == "wav" and data[:4] != b"RIFF":
            raise ValueError(f"not a RIFF/WAV file (content-type={content_type})")
        if item["kind"] == "ogg" and data[:4] != b"OggS":
            raise ValueError(f"not an OGG file (content-type={content_type})")
        digest = sha256(data)
        if digest in known:
            duplicates.append(item["name"])
            continue
        target = DEST / item["name"]
        target.write_bytes(data)
        record = {k:v for k,v in item.items() if k not in ("url","kind")}
        record.update({"path":target.as_posix(),"bytes":len(data),"sha256":digest,"source":"OpenGameArt.org"})
        records.append(record)
        known.add(digest)
        print(f"OK {item['name']} {len(data)} bytes sha256={digest}")
    except Exception as exc:
        failures.append({"name":item["name"],"url":item["url"],"error":str(exc)})
        print(f"FAILED {item['name']}: {exc}")

manifest = {
    "schema":"wise-city-audio-library-v59",
    "status":"verified_download_batch",
    "license":"CC0-1.0",
    "new_unique_audio_files":len(records),
    "duplicate_files_skipped":len(duplicates),
    "failed_downloads":failures,
    "duplicates":duplicates,
    "files":records
}
(ROOT / "audio_manifest_v59.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(f"V59: {len(records)} new verified files, {len(duplicates)} duplicates, {len(failures)} failures.")
if len(records) < 4:
    raise SystemExit("Insufficient verified audio downloads; refusing a successful batch.")
