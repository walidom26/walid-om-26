extends Node

const UI_SCRIPT := preload("res://scripts/systems/player_experience_ui.gd")
const TEST_API_URL := "http://127.0.0.1:8765"

var _ui: CanvasLayer
var _api
var _events: Array[Dictionary] = []
var _started_operations: Array[String] = []
var _entered_world_count := 0

func _ready() -> void:
    call_deferred("_run")

func _run() -> void:
    await get_tree().process_frame
    _api = get_node_or_null("/root/ApiClient")
    assert(_api != null, "ApiClient autoload must be available in the project runtime")
    _api.request_finished.connect(_on_request_finished)
    _api.request_started.connect(_on_request_started)
    _ui = UI_SCRIPT.new() as CanvasLayer
    get_tree().root.add_child(_ui)
    _ui.entered_world.connect(_on_entered_world)
    await get_tree().process_frame
    assert(_api.configure_server(TEST_API_URL), "test API URL must be accepted")

    var suffix := str(Time.get_unix_time_from_system()) + str(randi() % 100000)
    var email := "runtime-" + suffix + "@test.invalid"
    var password := "StrongPass!runtime123"

    # Global account registration must not ask for or submit a character name.
    _ui.call("_show_auth")
    _set_form(email, password)
    assert(_find_line_edit(get_tree().root, "اسم مؤقت للتجربة المحلية دون حساب") == null,
        "global account screen must not request a local-preview or character name")
    _press_button("إنشاء حساب جديد")
    var registration := await _wait_for("register")
    _assert_ok(registration, "global account registration")
    assert(not _api.global_access_token.is_empty(), "registration must persist the global account token")
    assert(_api.access_token.is_empty(), "global registration must not issue a character gameplay token before server selection")

    var servers := await _wait_for("multiplayer_servers")
    _assert_ok(servers, "server directory after registration")
    assert(_find_button(get_tree().root, "دخول هذا الخادم") != null,
        "the open LEGACY server must be selectable after account registration")
    _press_button("دخول هذا الخادم")
    var characters := await _wait_for("characters")
    _assert_ok(characters, "character slots after server selection")
    var name_field := _find_line_edit(get_tree().root, "اسم الشخصية داخل السيرفر (3 إلى 24 حرفاً)")
    assert(name_field != null, "character name must be requested only after choosing a server")
    name_field.text = "Runtime Citizen"
    _press_button("إنشاء الشخصية")
    var create_request_started := false
    for _frame in range(5):
        if _started_operations.has("character_create"):
            create_request_started = true
            break
        await get_tree().process_frame
    assert(create_request_started, "Create character button must start the server request, not leave it only in the HTTP queue.")
    var created := await _wait_for("character_create")
    _assert_ok(created, "create character in selected server")
    var profile := await _wait_for("profile")
    _assert_ok(profile, "new character profile")
    var profile_data: Dictionary = profile.get("payload", {}).get("profile", {})
    assert(str(profile_data.get("display_name", "")) == "Runtime Citizen",
        "new character profile must contain the name selected inside the server")
    var onboarding := await _wait_for("onboarding_progress")
    _assert_ok(onboarding, "initial server-authoritative tutorial state")
    assert(int(onboarding.get("payload", {}).get("step", -1)) == 0,
        "new server character must start its own onboarding progress")
    var new_appearance := await _wait_for("appearance_fetch")
    _assert_ok(new_appearance, "initial appearance fetch")
    assert(not bool(_ui.get("_is_entered")), "new character must not enter before appearance is saved")
    _ui.set("_skin", "dark")
    _ui.set("_hair", "curly")
    _press_button("حفظ الشخصية والدخول إلى المدينة")
    var saved_appearance := await _wait_for("appearance_save")
    _assert_ok(saved_appearance, "save new character appearance")
    assert(_find_button(get_tree().root, "بدء اللعبة") != null,
        "new character must arrive at the player lobby after appearance save")

    # Finish the seven server-authoritative tutorial steps before entering the world.
    _press_button("بدء اللعبة")
    for _step in range(7):
        _press_button("متابعة")
        var saved_step := await _wait_for("onboarding_save")
        _assert_ok(saved_step, "persist tutorial progress")
    assert(bool(_ui.get("_is_entered")), "new character enters only after tutorial completion")
    assert(_entered_world_count == 1, "new character should emit entered_world exactly once")

    # A wrong password is rejected; a valid login returns to server selection.
    (_ui.get("_root") as Control).visible = true
    _ui.call("_show_auth")
    _set_form(email, "WrongPassword!123")
    _press_button("تسجيل الدخول")
    var rejected := await _wait_for("login")
    assert(not bool(rejected.get("success", true)), "invalid password must be rejected by the server")

    _set_form(email, password)
    _press_button("تسجيل الدخول")
    var login := await _wait_for("login")
    _assert_ok(login, "valid global account login")
    var servers_again := await _wait_for("multiplayer_servers")
    _assert_ok(servers_again, "server directory after login")
    _press_button("دخول هذا الخادم")
    var characters_again := await _wait_for("characters")
    _assert_ok(characters_again, "existing server character lookup")
    assert(_find_button(get_tree().root, "إنشاء الشخصية") == null,
        "returning account must not be offered a duplicate character in the same server")
    var selected := await _wait_for("character_select")
    _assert_ok(selected, "select existing server character")
    var profile_again := await _wait_for("profile")
    _assert_ok(profile_again, "reload existing character profile")
    assert(str(profile_again.get("payload", {}).get("profile", {}).get("display_name", "")) == "Runtime Citizen",
        "existing character must retain its saved display name")
    var onboarding_again := await _wait_for("onboarding_progress")
    _assert_ok(onboarding_again, "reload existing character tutorial state")
    assert(int(onboarding_again.get("payload", {}).get("step", -1)) == 7 and
        bool(onboarding_again.get("payload", {}).get("completed", false)),
        "returning character must restore completed tutorial state")
    var saved_appearance_again := await _wait_for("appearance_fetch")
    _assert_ok(saved_appearance_again, "persisted appearance fetch")
    assert(str(saved_appearance_again.get("payload", {}).get("skin_tone", "")) == "dark",
        "returning character must restore its saved skin tone")
    assert(str(saved_appearance_again.get("payload", {}).get("hair_style", "")) == "curly",
        "returning character must restore its saved hair style")
    assert(_find_button(get_tree().root, "بدء اللعبة") != null,
        "returning character must open the player lobby")
    _press_button("بدء اللعبة")
    assert(bool(_ui.get("_is_entered")), "returning character resumes without repeating the completed tutorial")
    assert(_entered_world_count == 2, "returning character should emit entered_world exactly once")

    # Exercise the bank app using a real character account on the same test server.
    var recipient_account := await _create_test_recipient(suffix)
    (_ui.get("_root") as Control).visible = true
    _ui.call("_open_phone_app", "bank")
    var starting_wallet := await _wait_for("v22_economy_account")
    _assert_ok(starting_wallet, "wallet refresh")
    var starting_bank := int(starting_wallet.get("payload", {}).get("bank", 0))
    assert(starting_bank >= 10, "runtime account needs enough bank balance for a small test transfer")
    var recipient_field := _find_line_edit(get_tree().root, "رقم حساب المستلم")
    var amount_field := _find_line_edit(get_tree().root, "قيمة التحويل (حد أقصى 50,000)")
    assert(recipient_field != null and amount_field != null, "bank app must expose recipient account and amount fields")
    recipient_field.text = str(recipient_account)
    amount_field.text = "10"
    _press_button("تأكيد التحويل")
    var transfer := await _wait_for("v22_transfer")
    _assert_ok(transfer, "bank app transfer")
    assert(int(transfer.get("payload", {}).get("amount", 0)) == 10,
        "server must confirm the requested transfer amount")
    var updated_wallet := await _wait_for("v22_economy_account")
    _assert_ok(updated_wallet, "wallet refresh after transfer")
    assert(int(updated_wallet.get("payload", {}).get("bank", 0)) == starting_bank - 10,
        "bank app must show the debited balance after transfer")
    var ledger := await _wait_for("v22_ledger")
    _assert_ok(ledger, "wallet ledger refresh")
    assert(not (ledger.get("payload", {}).get("items", []) as Array).is_empty(),
        "wallet app must receive transaction history")

    print("PASS: Godot account flow — global registration, four-server selection, isolated character creation/restore, server tutorial persistence and bank transfer")
    get_tree().quit(0)

func _set_form(email: String, password: String) -> void:
    var email_field := _ui.get("_email") as LineEdit
    var password_field := _ui.get("_password") as LineEdit
    email_field.text = email
    password_field.text = password

func _find_button(node: Node, button_text: String) -> Button:
    if node is Button and (node as Button).text == button_text:
        return node as Button
    for child in node.get_children():
        var found := _find_button(child, button_text)
        if found != null:
            return found
    return null

func _find_line_edit(node: Node, placeholder: String) -> LineEdit:
    if node is LineEdit and (node as LineEdit).placeholder_text == placeholder:
        return node as LineEdit
    for child in node.get_children():
        var found := _find_line_edit(child, placeholder)
        if found != null:
            return found
    return null

func _create_test_recipient(suffix: String) -> int:
    var email := "runtime-recipient-" + suffix + "@test.invalid"
    var registered := await _http_post("/auth/register", {
        "email": email,
        "password": "StrongPass!runtime123"
    })
    var global_token := str(registered.get("access_token", ""))
    assert(not global_token.is_empty(), "test recipient must receive a global account token")

    var created := await _http_post("/account/characters", {
        "server_id": "main",
        "display_name": "Runtime Recipient"
    }, PackedStringArray(["Authorization: Bearer " + global_token]))
    var account_id := int(created.get("account_id", 0))
    assert(account_id > 0, "test recipient character must return its server-scoped account ID")
    return account_id

func _http_post(path: String, payload: Dictionary, extra_headers: PackedStringArray = PackedStringArray()) -> Dictionary:
    var request := HTTPRequest.new()
    request.timeout = 20.0
    add_child(request)
    var headers := PackedStringArray(["Content-Type: application/json"])
    for header in extra_headers:
        headers.append(header)
    var started := request.request(
        TEST_API_URL + path,
        headers,
        HTTPClient.METHOD_POST,
        JSON.stringify(payload)
    )
    assert(started == OK, "HTTP request must start: " + path)
    var response: Array = await request.request_completed
    request.queue_free()
    assert(
        int(response[0]) == HTTPRequest.RESULT_SUCCESS and int(response[1]) == 200,
        "HTTP request failed for " + path + ": " + str(response[3].get_string_from_utf8())
    )
    var parsed: Variant = JSON.parse_string(response[3].get_string_from_utf8())
    assert(parsed is Dictionary, "HTTP response must be a JSON object: " + path)
    return parsed as Dictionary

func _wait_for(operation: String) -> Dictionary:
    print("WAITING_FOR_API_OPERATION: " + operation)
    for _frame in range(3000):
        for i in range(_events.size()):
            if str(_events[i].get("operation", "")) == operation:
                print("RECEIVED_API_OPERATION: " + operation)
                return _events.pop_at(i)
        await get_tree().process_frame
    push_error("timed out waiting for API operation: " + operation)
    get_tree().quit(1)
    return {}

func _assert_ok(event: Dictionary, label: String) -> void:
    assert(not event.is_empty(), "missing result for " + label)
    assert(bool(event.get("success", false)), label + " failed: " + str(event.get("payload", {})))

func _on_request_started(operation: String) -> void:
    _started_operations.append(operation)

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    _events.append({"operation":operation,"success":success,"payload":payload})

func _on_entered_world() -> void:
    _entered_world_count += 1


func _press_button(button_text: String) -> void:
    var button := _find_button(get_tree().root, button_text)
    assert(button != null, "Required button not found: " + button_text)
    button.pressed.emit()
