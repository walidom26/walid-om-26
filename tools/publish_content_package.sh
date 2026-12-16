#!/usr/bin/env sh
set -eu
if [ "$#" -ne 2 ]; then
  echo "Usage: MINIO_ALIAS=local CONTENT_BUCKET=wise-city-content CDN_BASE_URL=https://cdn.example.com GAME_VERSION=0.64.0 CONTENT_SIGNING_PRIVATE_KEY=/secure/content-signing-private.pem $0 path/to/content.pck output/manifest.json" >&2
  exit 2
fi
PCK_PATH=$1
MANIFEST_PATH=$2
: "${MINIO_ALIAS:?Set MINIO_ALIAS to a configured mc alias}"
: "${CONTENT_BUCKET:?Set CONTENT_BUCKET}"
: "${CDN_BASE_URL:?Set the public HTTPS CDN base URL}"
: "${GAME_VERSION:?Set GAME_VERSION}"
: "${CONTENT_SIGNING_PRIVATE_KEY:?Set path to the offline/private signing key}"
if [ ! -s "$PCK_PATH" ]; then
  echo "Content PCK is missing or empty: $PCK_PATH" >&2
  exit 1
fi
case "$CDN_BASE_URL" in https://*) ;; *) echo "CDN_BASE_URL must use HTTPS" >&2; exit 1 ;; esac
FILE_NAME=$(basename "$PCK_PATH")
mc cp "$PCK_PATH" "$MINIO_ALIAS/$CONTENT_BUCKET/$FILE_NAME"
python3 tools/build_content_manifest.py \
  --pck "$PCK_PATH" \
  --package-id city-world \
  --cdn-base-url "$CDN_BASE_URL" \
  --game-version "$GAME_VERSION" \
  --signing-private-key "$CONTENT_SIGNING_PRIVATE_KEY" \
  --output "$MANIFEST_PATH"
mc cp "$MANIFEST_PATH" "$MINIO_ALIAS/$CONTENT_BUCKET/manifest.json"
echo "Signed PCK and manifest uploaded. Keep the private signing key offline and never store it in Git or the APK."
echo "Verify the CDN returns HTTP 206 and a correct Content-Range header for Range requests."
