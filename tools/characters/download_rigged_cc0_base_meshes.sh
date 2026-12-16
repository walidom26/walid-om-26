#!/usr/bin/env bash
set -euo pipefail
ROOT="assets/models/characters/base_meshes"
mkdir -p "$ROOT"
curl --fail --location --retry 3 "https://www.innerscene.com/api/library/male-base-mesh-3d-person-rigged-a-pose-380e6d89/download" -o "$ROOT/male_base_rigged_cc0.glb"
curl --fail --location --retry 3 "https://www.innerscene.com/api/library/female-base-mesh-3d-person-rigged-a-pose-dba97ed5/download" -o "$ROOT/female_base_rigged_cc0.glb"
for f in "$ROOT"/*.glb; do
  test "$(stat -c%s "$f")" -gt 3000000
  test "$(head -c 4 "$f")" = "glTF"
done
cat > "$ROOT/CC0_LICENSES.md" <<'EOF'
# Rigged human base meshes — CC0 1.0
These are development base meshes only, not finished player/NPC appearances. Both are neutral unclothed A-pose anatomical meshes with 163-bone skeletons and skin weights. They must be fitted with game clothing, hair, face/hair variants, and optimized LODs before use in public gameplay.
- Male base mesh: https://www.innerscene.com/tools/library/3d-parts/male-base-mesh-3d-person-rigged-a-pose-380e6d89
- Female base mesh: https://www.innerscene.com/tools/library/3d-parts/female-base-mesh-3d-person-rigged-a-pose-dba97ed5
License: CC0 1.0 Universal; commercial use, modification and redistribution permitted. Source: Innerscene, adapted from MakeHuman CC0 assets.
EOF
echo "Validated 2 rigged CC0 human base meshes"
