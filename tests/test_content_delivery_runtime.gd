extends SceneTree
## Focused runtime checks for the content downloader's validation and file hashing.

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var downloader := root.get_node_or_null("ContentPackages")
    if downloader == null:
        push_error("[ContentDeliveryTest] ContentPackages autoload is missing")
        quit(1)
        return

    var checks := [
        [downloader._safe_package_id("city-core_v1"), true, "valid package id"],
        [downloader._safe_package_id("../city"), false, "path traversal package id"],
        [downloader._safe_package_id(""), false, "empty package id"],
        [downloader._safe_destination("user://game_data/city-core.pck"), true, "valid destination"],
        [downloader._safe_destination("user://game_data/../city.pck"), false, "parent traversal destination"],
        [downloader._safe_destination("user://game_data/sub/city.pck"), false, "nested destination"],
        [downloader._safe_destination("res://city.pck"), false, "resource-root destination"],
        [downloader._is_sha256("0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"), true, "valid SHA-256"],
        [downloader._is_sha256("xyz"), false, "malformed SHA-256"],
        [downloader.configure_manifest_url("http://example.com/manifest.json"), false, "reject insecure manifest URL"],
        [downloader.configure_manifest_url("https://example.com/manifest.json"), true, "accept HTTPS manifest URL"]
    ]
    for check in checks:
        if check[0] != check[1]:
            push_error("[ContentDeliveryTest] FAIL: " + str(check[2]))
            quit(1)
            return

    var probe_path := "user://content-delivery-hash-probe.tmp"
    var probe := FileAccess.open(probe_path, FileAccess.WRITE)
    if probe == null:
        push_error("[ContentDeliveryTest] Could not create hash probe")
        quit(1)
        return
    probe.store_string("WISE CITY content integrity probe")
    probe.close()
    var context := HashingContext.new()
    context.start(HashingContext.HASH_SHA256)
    context.update("WISE CITY content integrity probe".to_utf8_buffer())
    var expected := context.finish().hex_encode()
    var actual: String = str(downloader._sha256_file(probe_path))
    DirAccess.remove_absolute(ProjectSettings.globalize_path(probe_path))
    if actual != expected:
        push_error("[ContentDeliveryTest] FAIL: file SHA-256 does not match expected digest")
        quit(1)
        return


    var bootstrap_scene := load("res://scenes/bootstrap.tscn") as PackedScene
    if bootstrap_scene == null:
        push_error("[ContentDeliveryTest] FAIL: lightweight bootstrap scene cannot be loaded")
        quit(1)
        return
    var bootstrap_instance := bootstrap_scene.instantiate()
    if not bootstrap_instance is Control or bootstrap_instance.get_script() == null:
        push_error("[ContentDeliveryTest] FAIL: bootstrap scene does not have its Control script")
        quit(1)
        return
    bootstrap_instance.free()
    if str(ProjectSettings.get_setting("application/run/main_scene", "")) != "res://scenes/bootstrap.tscn":
        push_error("[ContentDeliveryTest] FAIL: project does not start from the lightweight bootstrap")
        quit(1)
        return
    if downloader.get("delivery_complete") != false:
        push_error("[ContentDeliveryTest] FAIL: delivery completion state is missing or has wrong default")
        quit(1)
        return

    var bootstrap_source := FileAccess.get_file_as_string("res://scripts/bootstrap.gd")
    if not bootstrap_source.contains("func _require_restart()") or not bootstrap_source.contains("get_tree().quit()"):
        push_error("[ContentDeliveryTest] FAIL: first content installation must require an explicit app restart")
        quit(1)
        return
    if not bootstrap_source.contains("if _downloaded_any:") or not bootstrap_source.contains("_restart_required = true"):
        push_error("[ContentDeliveryTest] FAIL: restart gate is not conditional on newly installed content")
        quit(1)
        return
    if not bootstrap_source.contains("سيتم استئناف التنزيل من آخر نقطة") and not bootstrap_source.contains("سيُستأنف التنزيل من آخر نقطة"):
        push_error("[ContentDeliveryTest] FAIL: bootstrap download UI must explain resumable progress")
        quit(1)
        return


    # Generate an ephemeral key pair and verify valid, tampered and unsigned manifests.
    var original_public_key: Variant = ProjectSettings.get_setting("wise_city/content_manifest_public_key_pem", "")
    var test_crypto := Crypto.new()
    var signing_key: CryptoKey = test_crypto.generate_rsa(3072)
    if signing_key == null:
        push_error("[ContentDeliveryTest] FAIL: could not generate RSA-3072 test key")
        quit(1)
        return
    # Export the generated private key only to a temporary user:// file, then
    # derive the public SPKI PEM with OpenSSL exactly as the Android build does.
    # The temporary private-key file is removed immediately after export.
    var godot_private_pem := signing_key.save_to_string(false).strip_edges()
    if not godot_private_pem.contains("PRIVATE KEY") or godot_private_pem.contains("PUBLIC KEY"):
        push_error("[ContentDeliveryTest] FAIL: Godot did not serialize the generated RSA private key")
        quit(1)
        return

    var private_key_path := "user://content-delivery-test-private.pem"
    var public_key_path := "user://content-delivery-test-spki.pem"
    var private_key_file := FileAccess.open(private_key_path, FileAccess.WRITE)
    if private_key_file == null:
        push_error("[ContentDeliveryTest] FAIL: could not write temporary RSA private key")
        quit(1)
        return
    private_key_file.store_string(godot_private_pem)
    private_key_file.close()
    var openssl_output: Array[String] = []
    var openssl_status := OS.execute("openssl", PackedStringArray([
        "pkey", "-in", ProjectSettings.globalize_path(private_key_path),
        "-pubout", "-out", ProjectSettings.globalize_path(public_key_path)
    ]), openssl_output, true)
    if openssl_status != 0 or not FileAccess.file_exists(public_key_path):
        push_error("[ContentDeliveryTest] FAIL: OpenSSL could not export the test public key")
        quit(1)
        return
    var public_key_pem := FileAccess.get_file_as_string(public_key_path).strip_edges()
    DirAccess.remove_absolute(ProjectSettings.globalize_path(public_key_path))
    if not public_key_pem.begins_with("-----BEGIN PUBLIC KEY-----") or public_key_pem.contains("PRIVATE KEY"):
        push_error("[ContentDeliveryTest] FAIL: OpenSSL did not produce a public-only SubjectPublicKeyInfo PEM")
        quit(1)
        return
    var public_key_roundtrip := CryptoKey.new()
    if public_key_roundtrip.load_from_string(public_key_pem, true) != OK or not public_key_roundtrip.is_public_only():
        push_error("[ContentDeliveryTest] FAIL: exported SPKI public key could not be reloaded as public-only")
        quit(1)
        return
    ProjectSettings.set_setting("wise_city/content_manifest_public_key_pem", public_key_pem)

    var unsigned_probe_raw := {
        "schema_version": 1,
        "game_version": "test",
        "packages": []
    }
    # Match the Variant types produced when the manifest is parsed from JSON.
    var unsigned_probe: Dictionary = JSON.parse_string(JSON.stringify(unsigned_probe_raw))
    var payload := JSON.stringify(unsigned_probe).to_utf8_buffer()
    # Use the same OpenSSL SHA-256/RSA signer as tools/create_content_manifest.py.
    # This tests the actual production wire format instead of a second signer implementation.
    var payload_path := "user://content-delivery-test-payload.json"
    var signature_path := "user://content-delivery-test-signature.bin"
    var payload_file := FileAccess.open(payload_path, FileAccess.WRITE)
    if payload_file == null:
        push_error("[ContentDeliveryTest] FAIL: could not write signed manifest payload")
        quit(1)
        return
    payload_file.store_buffer(payload)
    payload_file.close()
    var signing_output: Array[String] = []
    var signing_status := OS.execute("openssl", PackedStringArray([
        "dgst", "-sha256", "-sign", ProjectSettings.globalize_path(private_key_path),
        "-out", ProjectSettings.globalize_path(signature_path),
        ProjectSettings.globalize_path(payload_path)
    ]), signing_output, true)
    DirAccess.remove_absolute(ProjectSettings.globalize_path(private_key_path))
    DirAccess.remove_absolute(ProjectSettings.globalize_path(payload_path))
    if signing_status != 0 or not FileAccess.file_exists(signature_path):
        push_error("[ContentDeliveryTest] FAIL: OpenSSL could not sign the manifest payload")
        quit(1)
        return
    var signature := FileAccess.get_file_as_bytes(signature_path)
    DirAccess.remove_absolute(ProjectSettings.globalize_path(signature_path))
    if signature.size() != 384:
        push_error("[ContentDeliveryTest] FAIL: OpenSSL produced an unexpected RSA-3072 signature size")
        quit(1)
        return
    var signed_probe: Dictionary = unsigned_probe.duplicate(true)
    signed_probe["signature"] = {
        "algorithm": "rsa-pkcs1v15-sha256",
        "encoding": "base64",
        "payload": Marshalls.raw_to_base64(payload),
        "value": Marshalls.raw_to_base64(signature)
    }
    # Godot Crypto.sign/verify receive the SHA-256 digest, not the raw payload.
    # PackedByteArray has no sha256_buffer() method in Godot 4.7; use the
    # same HashingContext flow as the production manifest verifier.
    var payload_hash_context := HashingContext.new()
    if payload_hash_context.start(HashingContext.HASH_SHA256) != OK:
        push_error("[ContentDeliveryTest] FAIL: could not initialize SHA-256 for RSA interoperability probe")
        quit(1)
        return
    payload_hash_context.update(payload)
    var payload_digest := payload_hash_context.finish()
    if payload_digest.size() != 32:
        push_error("[ContentDeliveryTest] FAIL: RSA interoperability probe produced an invalid SHA-256 digest")
        quit(1)
        return

    # Cross-check the engine signer against the loaded public key before testing OpenSSL interoperability.
    var godot_signature := test_crypto.sign(HashingContext.HASH_SHA256, payload_digest, signing_key)
    if godot_signature.is_empty() or not test_crypto.verify(HashingContext.HASH_SHA256, payload_digest, godot_signature, public_key_roundtrip):
        push_error("[ContentDeliveryTest] FAIL: Godot-generated RSA signature did not verify with the exported public key")
        quit(1)
        return

    # Independently verify the OpenSSL-produced signature using OpenSSL itself.
    var verify_public_file := FileAccess.open(public_key_path, FileAccess.WRITE)
    var verify_payload_file := FileAccess.open(payload_path, FileAccess.WRITE)
    var verify_signature_file := FileAccess.open(signature_path, FileAccess.WRITE)
    if verify_public_file == null or verify_payload_file == null or verify_signature_file == null:
        push_error("[ContentDeliveryTest] FAIL: could not create RSA interoperability probe files")
        quit(1)
        return
    verify_public_file.store_string(public_key_pem)
    verify_payload_file.store_buffer(payload)
    verify_signature_file.store_buffer(signature)
    verify_public_file.close()
    verify_payload_file.close()
    verify_signature_file.close()
    var openssl_verify_output: Array[String] = []
    var openssl_verify_status := OS.execute("openssl", PackedStringArray([
        "dgst", "-sha256", "-verify", ProjectSettings.globalize_path(public_key_path),
        "-signature", ProjectSettings.globalize_path(signature_path), ProjectSettings.globalize_path(payload_path)
    ]), openssl_verify_output, true)
    DirAccess.remove_absolute(ProjectSettings.globalize_path(public_key_path))
    DirAccess.remove_absolute(ProjectSettings.globalize_path(payload_path))
    DirAccess.remove_absolute(ProjectSettings.globalize_path(signature_path))
    if openssl_verify_status != 0:
        push_error("[ContentDeliveryTest] FAIL: OpenSSL could not verify its own RSA signature: " + str(openssl_verify_output))
        quit(1)
        return

    if not downloader._verify_manifest_signature(signed_probe):
        push_error("[ContentDeliveryTest] FAIL: valid RSA manifest signature was not accepted")
        quit(1)
        return
    var tampered_probe: Dictionary = signed_probe.duplicate(true)
    tampered_probe["game_version"] = "tampered"
    if downloader._verify_manifest_signature(tampered_probe):
        push_error("[ContentDeliveryTest] FAIL: tampered signed manifest was accepted")
        quit(1)
        return
    if downloader._verify_manifest_signature({"schema_version": 1}):
        push_error("[ContentDeliveryTest] FAIL: unsigned manifest was accepted")
        quit(1)
        return
    ProjectSettings.set_setting("wise_city/content_manifest_public_key_pem", original_public_key)

    print("[ContentDeliveryTest] PASS: validation, RSA signature verification/rejection, streaming SHA-256, pre-world bootstrap and restart gate")
    quit(0)
