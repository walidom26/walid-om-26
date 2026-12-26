extends Node
## Resumable, SHA-256-verified content package downloader.
## The stable manifest URL points at the latest verified GitHub content release.
## Each large PCK is delivered as resumable, SHA-256-verified release chunks.

signal manifest_loaded(package_count: int)
signal download_progress(package_id: String, received: int, total: int)
signal package_installed(package_id: String, destination: String)
signal download_failed(package_id: String, reason: String)

const CHUNK_BYTES := 4 * 1024 * 1024
const MAX_RETRIES := 3
const DATA_ROOT := "user://game_data/"
const MANIFEST_URL_SETTING := "wise_city/content_manifest_url"
const MANIFEST_PUBLIC_KEY_SETTING := "wise_city/content_manifest_public_key_pem"
const DEFAULT_MANIFEST_URL := "https://github.com/walidom26/walid-om-26/releases/latest/download/wise-city-content-manifest.json"
const MANIFEST_CACHE_PATH := "user://game_data/wise-city-content-manifest.json"

var manifest_url := ""
var packages: Dictionary = {}
var _active_package := ""
var _cancel_requested := false
var scene_reloaded_after_mount := false
var delivery_complete := false

func _ready() -> void:
    manifest_url = str(ProjectSettings.get_setting(MANIFEST_URL_SETTING, DEFAULT_MANIFEST_URL)).strip_edges()
    if manifest_url.is_empty():
        manifest_url = DEFAULT_MANIFEST_URL

func configure_manifest_url(url: String) -> bool:
    var candidate := url.strip_edges()
    if not candidate.begins_with("https://"):
        return false
    manifest_url = candidate
    return true

func load_manifest() -> bool:
    var raw_manifest := ""
    var fetched_online := false
    if manifest_url.begins_with("https://"):
        var request := HTTPRequest.new()
        request.timeout = 30.0
        add_child(request)
        var error := request.request(manifest_url, PackedStringArray([
            "Accept: application/json",
            "Cache-Control: no-cache"
        ]))
        if error == OK:
            var response: Array = await request.request_completed
            if response[0] == HTTPRequest.RESULT_SUCCESS and int(response[1]) == 200:
                raw_manifest = response[3].get_string_from_utf8()
                fetched_online = not raw_manifest.is_empty()
        request.queue_free()

    if raw_manifest.is_empty() and FileAccess.file_exists(MANIFEST_CACHE_PATH):
        raw_manifest = FileAccess.get_file_as_string(MANIFEST_CACHE_PATH)
    if raw_manifest.is_empty():
        return false

    var parsed: Variant = JSON.parse_string(raw_manifest)
    var client_version := str(ProjectSettings.get_setting("application/config/version", "")).strip_edges()
    var online_version := str(parsed.get("game_version", "")).strip_edges() if parsed is Dictionary else ""
    if (not parsed is Dictionary or online_version != client_version) and fetched_online and FileAccess.file_exists(MANIFEST_CACHE_PATH):
        raw_manifest = FileAccess.get_file_as_string(MANIFEST_CACHE_PATH)
        parsed = JSON.parse_string(raw_manifest)
        fetched_online = false
    if not parsed is Dictionary:
        return false
    var schema_version := int(parsed.get("schema_version", 0))
    if not schema_version in [1, 2]:
        return false
    # Authenticate the complete manifest before trusting any package URL, path, or digest.
    if not _verify_manifest_signature(parsed):
        push_error("Content manifest signature is missing, invalid, or not trusted by this build.")
        return false
    var manifest_version := str(parsed.get("game_version", "")).strip_edges()
    if client_version.is_empty() or manifest_version != client_version:
        push_error("No compatible cached content release exists for this installed WISE CITY RP launcher.")
        return false
    var manifest_packages: Variant = parsed.get("packages", null)
    if not manifest_packages is Array or manifest_packages.is_empty():
        return false
    var validated: Dictionary = {}
    for entry in manifest_packages:
        if not entry is Dictionary:
            return false
        var package_id := str(entry.get("id", ""))
        var url := str(entry.get("url", ""))
        var destination := str(entry.get("path", ""))
        var size := int(entry.get("size", -1))
        var digest := str(entry.get("sha256", "")).to_lower()
        if not _safe_package_id(package_id) or validated.has(package_id):
            return false
        if not _safe_destination(destination) or not destination.to_lower().ends_with(".pck"):
            return false
        if size <= 0 or not _is_sha256(digest):
            return false
        var package_record := {
            "id": package_id,
            "path": destination,
            "size": size,
            "sha256": digest
        }
        if schema_version == 1:
            if not url.begins_with("https://"):
                return false
            package_record["url"] = url
        else:
            var raw_chunks: Variant = entry.get("chunks", null)
            if not raw_chunks is Array or raw_chunks.is_empty():
                return false
            var chunks: Array[Dictionary] = []
            var chunk_total := 0
            for raw_chunk in raw_chunks:
                if not raw_chunk is Dictionary:
                    return false
                var chunk_url := str(raw_chunk.get("url", ""))
                var chunk_size := int(raw_chunk.get("size", -1))
                var chunk_digest := str(raw_chunk.get("sha256", "")).to_lower()
                if not chunk_url.begins_with("https://") or chunk_size <= 0 or not _is_sha256(chunk_digest):
                    return false
                chunks.append({"url": chunk_url, "size": chunk_size, "sha256": chunk_digest})
                chunk_total += chunk_size
            if chunk_total != size:
                return false
            package_record["chunks"] = chunks
        validated[package_id] = package_record

    packages = validated
    if fetched_online:
        var cache_absolute := ProjectSettings.globalize_path(MANIFEST_CACHE_PATH)
        DirAccess.make_dir_recursive_absolute(cache_absolute.get_base_dir())
        var cache := FileAccess.open(MANIFEST_CACHE_PATH, FileAccess.WRITE)
        if cache != null:
            cache.store_string(raw_manifest)
            cache.close()
    manifest_loaded.emit(packages.size())
    return true


func _canonical_manifest_value(value: Variant) -> Variant:
    if value is Dictionary:
        var keys: Array = value.keys()
        keys.sort()
        var canonical: Dictionary = {}
        for key in keys:
            canonical[key] = _canonical_manifest_value(value[key])
        return canonical
    if value is Array:
        var canonical_array: Array = []
        for item in value:
            canonical_array.append(_canonical_manifest_value(item))
        return canonical_array
    return value


func _verify_manifest_signature(manifest: Dictionary) -> bool:
    var signature_block: Variant = manifest.get("signature", null)
    if not signature_block is Dictionary:
        return false
    if str(signature_block.get("algorithm", "")) != "rsa-pkcs1v15-sha256":
        return false
    if str(signature_block.get("encoding", "")) != "base64":
        return false
    var public_key_pem := str(ProjectSettings.get_setting(MANIFEST_PUBLIC_KEY_SETTING, "")).strip_edges()
    # Godot/OpenSSL may serialize an RSA public key as SubjectPublicKeyInfo
    # (PUBLIC KEY) or PKCS#1 (RSA PUBLIC KEY). Both are public-only PEM formats.
    var generic_public_pem := public_key_pem.begins_with("-----BEGIN PUBLIC KEY-----") and public_key_pem.contains("-----END PUBLIC KEY-----")
    var rsa_public_pem := public_key_pem.begins_with("-----BEGIN RSA PUBLIC KEY-----") and public_key_pem.contains("-----END RSA PUBLIC KEY-----")
    if (not generic_public_pem and not rsa_public_pem) or public_key_pem.contains("PRIVATE KEY"):
        return false
    var payload := Marshalls.base64_to_raw(str(signature_block.get("payload", "")))
    var signature := Marshalls.base64_to_raw(str(signature_block.get("value", "")))
    if payload.is_empty() or signature.is_empty():
        return false
    var signed_value: Variant = JSON.parse_string(payload.get_string_from_utf8())
    if not signed_value is Dictionary:
        push_error("Content manifest signature payload is not a JSON object.")
        return false
    var unsigned_manifest := manifest.duplicate(true)
    unsigned_manifest.erase("signature")
    if JSON.stringify(_canonical_manifest_value(signed_value)) != JSON.stringify(_canonical_manifest_value(unsigned_manifest)):
        # A mismatch is an expected rejection for tampered or stale manifests.
        # Do not emit ERROR here: callers deliberately probe hostile input and
        # the downloader must fail closed without treating rejection as a crash.
        return false
    var public_key := CryptoKey.new()
    var public_key_error := public_key.load_from_string(public_key_pem, true)
    if public_key_error != OK:
        push_error("Content manifest trusted public key could not be parsed (error %d)." % public_key_error)
        return false
    var hash_context := HashingContext.new()
    if hash_context.start(HashingContext.HASH_SHA256) != OK:
        return false
    hash_context.update(payload)
    var digest := hash_context.finish()
    var verifier := Crypto.new()
    var signature_valid := verifier.verify(HashingContext.HASH_SHA256, digest, signature, public_key)
    if not signature_valid:
        push_error("Content manifest RSA-SHA256 signature does not match its signed payload.")
    return signature_valid

func cancel_download() -> void:
    _cancel_requested = true

func download_package(package_id: String) -> bool:
    if _active_package != "" or not packages.has(package_id):
        return false
    _active_package = package_id
    _cancel_requested = false
    var package: Dictionary = packages[package_id]
    var ok := false
    if package.has("chunks"):
        ok = await _download_chunked_package(package)
    else:
        ok = await _download_and_verify(package)
    _active_package = ""
    if not ok:
        var reason := "Download cancelled or transfer/verification failed."
        download_failed.emit(package_id, reason)
        return false
    package_installed.emit(package_id, str(package["path"]))
    return true

func _download_chunked_package(package: Dictionary) -> bool:
    var chunks: Array = package["chunks"]
    var destination := str(package["path"])
    var assembled_part := destination + ".part"
    var absolute_part := ProjectSettings.globalize_path(assembled_part)
    var absolute_destination := ProjectSettings.globalize_path(destination)
    var mkdir_error := DirAccess.make_dir_recursive_absolute(absolute_destination.get_base_dir())
    if mkdir_error != OK and mkdir_error != ERR_ALREADY_EXISTS:
        return false

    var package_total := int(package["size"])
    var received_total := _file_length(assembled_part) if FileAccess.file_exists(assembled_part) else 0
    if received_total > package_total:
        DirAccess.remove_absolute(absolute_part)
        received_total = 0

    var chunk_start := 0
    for chunk in chunks:
        if _cancel_requested:
            return false
        var chunk_size := int(chunk["size"])
        var chunk_end := chunk_start + chunk_size
        if received_total < chunk_start:
            DirAccess.remove_absolute(absolute_part)
            return false

        var received_in_chunk := clampi(received_total - chunk_start, 0, chunk_size)
        if received_total >= chunk_end:
            if _sha256_file_range(assembled_part, chunk_start, chunk_size) != str(chunk["sha256"]):
                DirAccess.remove_absolute(absolute_part)
                return false
        else:
            while received_in_chunk < chunk_size:
                if _cancel_requested:
                    return false
                var end_byte := mini(received_in_chunk + CHUNK_BYTES - 1, chunk_size - 1)
                var headers := PackedStringArray([
                    "Accept: application/octet-stream",
                    "Range: bytes=%d-%d" % [received_in_chunk, end_byte]
                ])
                var body: PackedByteArray = await _request_chunk(str(chunk["url"]), headers, received_in_chunk, end_byte, chunk_size)
                if body.is_empty():
                    return false
                var output := FileAccess.open(assembled_part, FileAccess.READ_WRITE) if FileAccess.file_exists(assembled_part) else FileAccess.open(assembled_part, FileAccess.WRITE)
                if output == null:
                    return false
                output.seek_end()
                output.store_buffer(body)
                output.close()
                received_in_chunk += body.size()
                received_total += body.size()
                if received_in_chunk > chunk_size or received_total > package_total:
                    DirAccess.remove_absolute(absolute_part)
                    return false
                download_progress.emit(str(package["id"]), received_total, package_total)
            if _sha256_file_range(assembled_part, chunk_start, chunk_size) != str(chunk["sha256"]):
                DirAccess.remove_absolute(absolute_part)
                return false

        chunk_start = chunk_end
        download_progress.emit(str(package["id"]), received_total, package_total)

    if received_total != package_total or _sha256_file(assembled_part) != str(package["sha256"]):
        DirAccess.remove_absolute(absolute_part)
        return false
    if FileAccess.file_exists(destination):
        DirAccess.remove_absolute(absolute_destination)
    if DirAccess.rename_absolute(absolute_part, absolute_destination) != OK:
        return false
    return mount_verified_package(destination, str(package["sha256"]))

func _sha256_file_range(path: String, start_byte: int, byte_count: int) -> String:
    var file := FileAccess.open(path, FileAccess.READ)
    if file == null:
        return ""
    if start_byte < 0 or byte_count <= 0 or start_byte + byte_count > file.get_length():
        file.close()
        return ""
    var context := HashingContext.new()
    if context.start(HashingContext.HASH_SHA256) != OK:
        file.close()
        return ""
    file.seek(start_byte)
    var remaining := byte_count
    while remaining > 0:
        var block := file.get_buffer(mini(1024 * 1024, remaining))
        if block.is_empty():
            file.close()
            return ""
        context.update(block)
        remaining -= block.size()
    file.close()
    return context.finish().hex_encode()

func _download_and_verify(package: Dictionary) -> bool:
    var destination := str(package["path"])
    var part_path := destination + ".part"
    var absolute_part := ProjectSettings.globalize_path(part_path)
    var absolute_destination := ProjectSettings.globalize_path(destination)
    var parent := absolute_destination.get_base_dir()
    var mkdir_error := DirAccess.make_dir_recursive_absolute(parent)
    if mkdir_error != OK and mkdir_error != ERR_ALREADY_EXISTS:
        return false

    var received := _file_length(part_path) if FileAccess.file_exists(part_path) else 0
    var total := int(package["size"])
    if received > total:
        DirAccess.remove_absolute(absolute_part)
        received = 0

    while received < total:
        if _cancel_requested:
            return false
        var end_byte := mini(received + CHUNK_BYTES - 1, total - 1)
        var headers := PackedStringArray([
            "Accept: application/octet-stream",
            "Range: bytes=%d-%d" % [received, end_byte]
        ])
        var chunk: PackedByteArray = await _request_chunk(str(package["url"]), headers, received, end_byte, total)
        if chunk.is_empty():
            return false
        var file := FileAccess.open(part_path, FileAccess.READ_WRITE) if FileAccess.file_exists(part_path) else FileAccess.open(part_path, FileAccess.WRITE)
        if file == null:
            return false
        file.seek_end()
        file.store_buffer(chunk)
        file.close()
        received += chunk.size()
        if received > total:
            DirAccess.remove_absolute(absolute_part)
            return false
        download_progress.emit(str(package["id"]), received, total)

    if _sha256_file(part_path) != str(package["sha256"]):
        DirAccess.remove_absolute(absolute_part)
        return false
    if FileAccess.file_exists(destination):
        DirAccess.remove_absolute(absolute_destination)
    if DirAccess.rename_absolute(absolute_part, absolute_destination) != OK:
        return false
    return mount_verified_package(destination, str(package["sha256"]))

func mount_verified_package(path: String, expected_sha256: String) -> bool:
    if not _safe_destination(path) or not path.to_lower().ends_with(".pck"):
        return false
    if not _is_sha256(expected_sha256) or _sha256_file(path) != expected_sha256.to_lower():
        return false
    return ProjectSettings.load_resource_pack(path, true)

func _request_chunk(url: String, headers: PackedStringArray, start_byte: int, end_byte: int, total: int) -> PackedByteArray:
    for attempt in range(MAX_RETRIES):
        if _cancel_requested:
            return PackedByteArray()
        var request := HTTPRequest.new()
        request.timeout = 60.0
        request.body_size_limit = CHUNK_BYTES + 1024
        add_child(request)
        var error := request.request(url, headers)
        if error != OK:
            request.queue_free()
            await get_tree().create_timer(1.0 * (attempt + 1)).timeout
            continue
        var response: Array = await request.request_completed
        request.queue_free()
        var code := int(response[1])
        var body: PackedByteArray = response[3]
        var expected_length := end_byte - start_byte + 1
        var valid_range := false
        for header in response[2]:
            var normalized := str(header).strip_edges().to_lower()
            if normalized.begins_with("content-range:"):
                valid_range = normalized.replace("content-range:", "").strip_edges() == "bytes %d-%d/%d" % [start_byte, end_byte, total]
                break
        if response[0] == HTTPRequest.RESULT_SUCCESS and code == 206 and valid_range and body.size() == expected_length:
            return body
        await get_tree().create_timer(1.0 * (attempt + 1)).timeout
    return PackedByteArray()

func _file_length(path: String) -> int:
    var file := FileAccess.open(path, FileAccess.READ)
    if file == null:
        return 0
    var length := file.get_length()
    file.close()
    return int(length)

func _sha256_file(path: String) -> String:
    var file := FileAccess.open(path, FileAccess.READ)
    if file == null:
        return ""
    var context := HashingContext.new()
    if context.start(HashingContext.HASH_SHA256) != OK:
        file.close()
        return ""
    while not file.eof_reached():
        var block := file.get_buffer(1024 * 1024)
        if block.is_empty():
            break
        context.update(block)
    file.close()
    return context.finish().hex_encode()

func _safe_package_id(value: String) -> bool:
    if value.is_empty() or value.length() > 64:
        return false
    for character in value:
        if not "abcdefghijklmnopqrstuvwxyz0123456789-_".contains(character.to_lower()):
            return false
    return true

func _safe_destination(path: String) -> bool:
    if not path.begins_with(DATA_ROOT) or path.contains("..") or path.contains("\\"):
        return false
    var filename := path.trim_prefix(DATA_ROOT)
    if filename.is_empty() or filename.contains("/") or filename.contains(":"):
        return false
    return true

func _is_sha256(value: String) -> bool:
    if value.length() != 64:
        return false
    for character in value:
        if not "0123456789abcdef".contains(character):
            return false
    return true
