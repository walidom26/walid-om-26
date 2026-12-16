# CC0 asset expansion — WISE CITY RP

This batch adds 24 distinct, checksum-locked GLB models from the Mint free 3D model library:
- 13 architectural exteriors for downtown, rich quarter, old town and airport
- 11 furniture models for police, army and Republican Guard interiors

All selected models are dedicated under CC0-1.0. The project retains a per-model source URL, source object ID, SHA-256 digest, expected byte count and target path in `asset_manifest.json`. The acquisition tool validates GLB v2 headers, exact byte counts and SHA-256 before writing any model.

Medical equipment is intentionally not duplicated here: the project's existing `assets/models/external/mint_cc0/medical` pack already contains the CC0 hospital bed, stethoscope, syringe, wheelchair and microscope.

The imported building models are static exteriors. They do not claim to contain walkable interiors, openable doors, or interactive services; those remain connected to the existing WISE CITY RP interior and faction systems.

Sources:
- Mint catalogue: https://github.com/mintdotgg/free-3d-models
- Mint asset license: https://github.com/mintdotgg/free-3d-models/blob/main/LICENSE
- CC0 1.0: https://creativecommons.org/publicdomain/zero/1.0/

## أثاث CC0 للديكورات الداخلية

أُضيفت حزمة مستقلة من 11 نموذج أثاث CC0 (أسرة، خزائن، مقاعد، طاولات ومكاتب ورفوف) في `assets/models/external/cc0_mint/furniture/`. يحتوي `asset_manifest.json` على الأحجام وبصمات SHA-256 لكل ملف، ويختبر `tests/test_cc0_furniture_manifest.py` سلامة ملفات GLB والترخيص قبل الدمج.
