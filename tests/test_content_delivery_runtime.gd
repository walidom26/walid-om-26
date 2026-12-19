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
    # Export the generated private test key, then let OpenSSL emit the
    # SubjectPublicKeyInfo PEM used by the production pinning workflow.
    # Godot's PKCS#1 "RSA PUBLIC KEY" serialization is not accepted by the
    # runtime mbedTLS loader on all supported builds.
    var private_key_path := "user://content-delivery-test-private.pem"
    var public_key_path := "user://content-delivery-test-public.pem"
    var private_key_file := FileAccess.open(private_key_path, FileAccess.WRITE)
    if private_key_file == null:
        push_error("[ContentDeliveryTest] FAIL: could not write temporary RSA private key")
        quit(1)
        return
    private_key_file.store_string(signing_key.save_to_string(false))
    private_key_file.close()
    var openssl_output: Array[String] = []
    var openssl_status := OS.execute("openssl", PackedStringArray([
        "pkey", "-in", ProjectSettings.globalize_path(private_key_path),
        "-pubout", "-out", ProjectSettings.globalize_path(public_key_path)
    ]), openssl_output, true)
    DirAccess.remove_absolute(ProjectSettings.globalize_path(private_key_path))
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
    ProjectSettings.set_setting("wise_city/content_manifest_public_key_pem", public_key_pem)

    var unsigned_probe_raw := {
        "schema_version": 1,
        "game_version": "test",
        "packages": []
    }
    # Match the Variant types produced when the manifest is parsed from JSON.
    var unsigned_probe: Dictionary = JSON.parse_string(JSON.stringify(unsigned_probe_raw))
    var payload := JSON.stringify(unsigned_probe).to_utf8_buffer()
    var hash_context := HashingContext.new()
    if hash_context.start(HashingContext.HASH_SHA256) != OK:
        push_error("[ContentDeliveryTest] FAIL: could not initialize RSA test digest")
        quit(1)
        return
    hash_context.update(payload)
    var digest := hash_context.finish()
    var signature := test_crypto.sign(HashingContext.HASH_SHA256, digest, signing_key)
    var verification_key := CryptoKey.new()
    if verification_key.load_from_string(public_key_pem, true) != OK:
        push_error("[ContentDeliveryTest] FAIL: generated public-only PEM could not be reloaded")
        quit(1)
        return
    if not verification_key.is_public_only():
        push_error("[ContentDeliveryTest] FAIL: verification key retained private material")
        quit(1)
        return
    if not test_crypto.verify(HashingContext.HASH_SHA256, digest, signature, verification_key):
        push_error("[ContentDeliveryTest] FAIL: direct RSA sign/verify round-trip failed")
        quit(1)
        return
    var independent_verifier := Crypto.new()
    if not independent_verifier.verify(HashingContext.HASH_SHA256, digest, signature, verification_key):
        push_error("[ContentDeliveryTest] FAIL: independent Crypto instance rejected a valid RSA signature")
        quit(1)
        return
    var parsed_payload: Variant = JSON.parse_string(payload.get_string_from_utf8())
    if not parsed_payload is Dictionary:
        push_error("[ContentDeliveryTest] FAIL: canonical signed payload is not a JSON object")
        quit(1)
        return
    if int(parsed_payload.get("schema_version", -1)) != 1 or str(parsed_payload.get("game_version", "")) != "test":
        push_error("[ContentDeliveryTest] FAIL: canonical signed payload fields do not match the unsigned manifest")
        quit(1)
        return
    var parsed_packages: Variant = parsed_payload.get("packages")
    if not parsed_packages is Array or not parsed_packages.is_empty():
        push_error("[ContentDeliveryTest] FAIL: canonical signed payload package list does not match the unsigned manifest")
        quit(1)
        return
    var signed_probe: Dictionary = unsigned_probe.duplicate(true)
    signed_probe["signature"] = {
        "algorithm": "rsa-pkcs1v15-sha256",
        "encoding": "base64",
        "payload": Marshalls.raw_to_base64(payload),
        "value": Marshalls.raw_to_base64(signature)
    }
    var signature_probe: Dictionary = signed_probe.get("signature", {})
    var decoded_probe_payload := Marshalls.base64_to_raw(str(signature_probe.get("payload", "")))
    var decoded_probe_signature := Marshalls.base64_to_raw(str(signature_probe.get("value", "")))
    var decoded_probe_document: Variant = JSON.parse_string(decoded_probe_payload.get_string_from_utf8())
    # Reparse the unsigned fixture through Godot JSON so numeric Variant types match the manifest parsed from HTTP JSON.
    var unsigned_probe_document: Variant = JSON.parse_string(JSON.stringify(unsigned_probe))
    if not unsigned_probe_document is Dictionary:
        push_error("[ContentDeliveryTest] FAIL: unsigned manifest fixture could not be normalized through JSON")
        quit(1)
        return
    if str(signature_probe.get("algorithm", "")) != "rsa-pkcs1v15-sha256" or str(signature_probe.get("encoding", "")) != "base64":
        push_error("[ContentDeliveryTest] FAIL: signature metadata differs from the verifier contract")
        quit(1)
        return
    if decoded_probe_payload != payload or decoded_probe_signature != signature:
        push_error("[ContentDeliveryTest] FAIL: base64 round-trip changed the signed bytes")
        quit(1)
        return
    if decoded_probe_document != unsigned_probe_document:
        push_error("[ContentDeliveryTest] FAIL: decoded signed JSON differs structurally from the unsigned manifest")
        quit(1)
        return
    if str(ProjectSettings.get_setting("wise_city/content_manifest_public_key_pem", "")) != public_key_pem:
        push_error("[ContentDeliveryTest] FAIL: runtime verifier did not receive the generated public key")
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