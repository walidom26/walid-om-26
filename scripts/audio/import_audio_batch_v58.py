#!/usr/bin/env python3
"""Fetch CC0 emergency sirens and racing SFX with HTTP, file and hash checks."""
from __future__ import annotations
import hashlib, json, pathlib, time, urllib.request, urllib.error

ROOT=pathlib.Path("assets/audio/library/sfxmint-v58")
ROOT.mkdir(parents=True,exist_ok=True)
SIREN_IDS=[17,16,18,6,8,20,30,31,24,27,26,36,25,33,29,34,35,32,28,15,12,13,22,2,19,10,23,21,11,14,9]
SIREN_NAMES={
17:"ambulance-yelp-emergency-17",16:"alarm-style-emergency-16",18:"police-wail-emergency-18",
6:"fire-truck-emergency-06",8:"distant-emergency-08",20:"police-two-tone-20",
30:"police-wind-up-30",31:"police-yelp-31",24:"base-alarm-24",27:"alarm-bell-27",
26:"lab-alarm-26",36:"two-tone-ambulance-36",25:"factory-alarm-25",
33:"arriving-ambulance-33",29:"police-drive-by-29",34:"inside-ambulance-34",
35:"city-traffic-ambulance-35",32:"approaching-ambulance-32",28:"distant-police-28",
15:"air-raid-rising-15",12:"ambulance-yelp-12",13:"short-burst-emergency-13",
22:"police-wail-emergency-22",2:"police-wail-emergency-02",19:"police-wail-emergency-19",
10:"alarm-style-emergency-10",23:"short-burst-emergency-23",21:"alarm-style-emergency-21",
11:"air-raid-rising-11",14:"distant-emergency-14",9:"short-burst-emergency-09"}
RACING={
"countdown":"ui-countdown-04","race-start":"feedback-start-04","engine-ignition":"car-engine-start-01",
"engine-rev":"car-revving-01","race-throttle":"race-car-01","acceleration":"car-acceleration-01",
"turbo":"turbo-blow-off-01","tire-screech":"mechanical-tire-screech-02","pass-by":"car-pass-by-01",
"hard-brake":"car-slowing-to-a-stop-01","crash":"car-crash-01","horn":"mechanical-horn-04",
"police-siren":"mechanical-siren-02","crowd-applause":"crowd-applause-01","podium-fanfare":"trumpet-fanfare-04"}
SOURCES=[]
for sid in SIREN_IDS:
    slug=f"mechanical-siren-{sid:02d}"
    SOURCES.append({"name":SIREN_NAMES[sid],"url":f"https://sfxmint.com/dl/{slug}.mp3",
                    "category":"emergency-sirens","source_page":"https://sfxmint.com/sounds/mechanical-siren",
                    "license":"CC0-1.0"})
for name,slug in RACING.items():
    SOURCES.append({"name":name,"url":f"https://sfxmint.com/dl/{slug}.mp3",
                    "category":"racing-vehicles","source_page":"https://sfxmint.com/sets/racing-game",
                    "license":"CC0-1.0"})

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()

def download_with_retry(request, *, attempts=4):
    last_error = None
    for attempt in range(attempts):
        try:
            return urllib.request.urlopen(request, timeout=40)
        except urllib.error.HTTPError as error:
            last_error = error
            if error.code not in (429, 500, 502, 503, 504) or attempt + 1 >= attempts:
                raise
            retry_after = error.headers.get("Retry-After", "").strip()
            try:
                delay = max(1, min(45, int(retry_after)))
            except (TypeError, ValueError):
                delay = min(45, 3 * (2 ** attempt))
            time.sleep(delay)
    raise last_error


records=[]; failures=[]; hashes=set()
for item in SOURCES:
    filename=item["name"]+".mp3"; dest=ROOT/filename
    req=urllib.request.Request(item["url"],headers={"User-Agent":"WISE-CITY-RP-audio-import/58"})
    try:
        with download_with_retry(req) as response:
            data=response.read()
            ctype=response.headers.get("Content-Type","").lower()
            final_url=response.geturl()
        if len(data)<1024 or data[:3]==b"<!-" or b"<html" in data[:512].lower():
            raise ValueError("Response is not a valid audio file")
        if not (data[:3]==b"ID3" or data[:2]==b"\xff\xfb" or data[:4]==b"\xff\xf3\x90" or
                data[:4]==b"OggS" or "audio" in ctype or "octet-stream" in ctype):
            raise ValueError("Unexpected file signature/content type: "+ctype)
        digest=hashlib.sha256(data).hexdigest()
        if digest in hashes:
            continue
        hashes.add(digest); dest.write_bytes(data)
        records.append({**item,"path":dest.as_posix(),"bytes":len(data),"sha256":digest,
                        "content_type":ctype,"downloaded_url":final_url})
    except Exception as e:
        failures.append({"name":item["name"],"url":item["url"],"error":str(e)})
    time.sleep(1.5)
manifest={"schema":"wise-city-audio-v58","license":"CC0-1.0",
          "source":"SFXMint CC0 audio pages and pack",
          "requested_files":len(SOURCES),"downloaded_unique_files":len(records),
          "failed_files":failures,"files":records,
          "note":"Audio files are CC0. Siren source files are AI-generated/procedurally synthesized per source disclosures; racing pack files use the source pack's CC0 license."}
(ROOT.parent/"audio_manifest_v58.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(f"V58: {len(records)} unique audio files downloaded; {len(failures)} failures.")
for f in failures: print("FAILED",f["name"],f["error"])
if len(records)<20: raise SystemExit("Too few valid downloads; refusing success.")

# Run identifier: V58 PR import workflow enabled on base branch.
