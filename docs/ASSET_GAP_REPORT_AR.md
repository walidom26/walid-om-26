# WISE CITY RP — Asset Gap Report (2026-12-03)

Scope: recursive Git tree inspection of `asset-production-v1` (6,412 tracked paths, not counting ignored/untracked files). Counts below are structural counts, not proof of visual quality or in-game use. Godot `.import` sidecars are not counted as models.

## Verified asset footprint

| Category | Observed in repository | Assessment |
|---|---:|---|
| GLB files | 682 | Large inventory; still requires visual deduplication, import checks, LOD and mobile profiling |
| Building models under `assets/models/buildings` | 5 GLB | Insufficient by itself for a varied multi-district city; other building packs exist in user_pack and need a visual/integration audit |
| City prop models under `assets/models/props` | 22 GLB | Basic street furniture exists; many gameplay-specific props remain to be audited |
| Character models under `assets/models/characters` | 4 GLB | Includes male/female base rigs and citizen model; not a complete diverse character roster |
| Civilian people pack | 12 GLB | Useful NPC variety, but does not provide a full clothing customization system |
| Dedicated clothing folder | 0 files | Missing: clothing/outfit meshes and modular wearable sets |
| Dedicated animation folder before importer | 0 files | Missing: imported reusable animation library |
| Interior furniture pack | 26 GLB | A starter set; faction-specific furnishing and complete room sets still need coverage |
| PBR textures under `assets/textures/pbr` | 12 image maps | Four material families at three maps each; not enough for the whole city |
| Audio | 4 files | Basic vehicle/world loops only; missing broad UI, footsteps, faction, traffic and environment coverage |

## New verified acquisition path

A pinned CC0 GLB animation pack from KinemIQ is now wired into the Android build workflow through `tools/fetch_cc0_animations.py`. The importer:

- downloads the exact v1.0 GLB archive;
- verifies its SHA-256 digest before extraction;
- rejects unsafe archive paths and malformed GLB files;
- extracts only GLB/GLTF payloads;
- writes a CC0 licence/provenance file and a per-file SHA-256 manifest.

The pack is 35 humanoid animations on one 66-bone skeleton, according to its source README. The animation files are acquired during CI build; they are not yet checked into Git LFS. The manifest deliberately marks gameplay binding as pending until the existing player and NPC rigs are tested against this skeleton.

## Remaining asset work — required before visual sign-off

1. **Characters and clothing:** expand diverse realistic civilian and faction character bodies; create modular police, army, Republican Guard, EMS, mechanic and civilian outfits; validate skinning, cloth clipping, materials and shared skeleton compatibility.
2. **Animation integration:** map idle, walk, run, sprint, turn, stop, sit, enter/exit vehicle, repair, medical treatment, police interaction and faction actions to the actual state machines. Do not claim this complete merely because GLB files were downloaded.
3. **Buildings and interiors:** unique, non-repeated architecture for residential, commercial, civic, industrial and landmark districts; complete usable interiors for faction HQs, hospital, dealerships, mechanic/taxi and player properties.
4. **Vehicles:** keep the 35-model core catalogue and 27 user-pack manifest under one deduplicated ownership/visual manifest; verify every vehicle has interior/exterior materials, wheel/door lights, collision, damage states and LODs. Avoid counting aliases as new vehicles.
5. **PBR:** expand road asphalt/markings, sidewalks, concrete, plaster, brick, glass, painted metal, chrome, rubber, leather, cloth, wood, tiles, terrain and vegetation material sets. Each material must have correctly paired maps and sane roughness/metallic settings.
6. **Props:** add unique traffic lights/signs, parking meters, benches, bins, barriers, bollards, bus stops, shop fixtures, office equipment, medical/police/army equipment, dealership displays and apartment furnishings.
7. **Audio:** engine classes, gear shifts, tire surfaces, collisions, doors, footsteps, clothing movement, UI feedback, radio, sirens, hospital/police interiors and district ambience.
8. **Integration and mobile performance:** every asset must have a licence record, stable resource path, scene/catalogue reference, collision/scale check, texture budget and Android import/runtime test.

## Integration policy

- No placeholder cubes, low-poly filler, duplicated buildings renamed as unique assets, or fabricated asset counts.
- No OneState proprietary assets, maps, logos or source code.
- Prefer original assets or CC0; accept CC BY only with source and attribution files stored beside the assets.
- Imported assets are not marked complete until used in a real Godot scene or gameplay flow and tested on Android.
- The 682 GLB count must not be used as a quality score: geometry, texture, rig, licence, uniqueness, runtime use and mobile performance are separate gates.

## Current status

**ASSET PHASE: INCOMPLETE.** The repository has a substantial starter library and the CC0 animation acquisition pipeline is now prepared, but dedicated clothing, animation state-machine binding, broad PBR coverage, full building/interior coverage, audio breadth and Android visual validation remain open.
