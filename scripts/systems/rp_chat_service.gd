extends Node
## RP command adapter over the existing server chat endpoint.
## Local channels are proximity-limited only when the backend deployment enforces that policy.

signal rp_action_accepted(kind: String, text: String)
signal chat_request_rejected(reason: String)

var _pending_actions: Array[Dictionary] = []

func _ready() -> void:
    if not ApiClient.request_finished.is_connected(_on_request_finished):
        ApiClient.request_finished.connect(_on_request_finished)

func submit_message(channel: String, raw_text: String, recipient_account_id: int = 0) -> Error:
    var prepared := prepare_message(raw_text)
    if prepared.is_empty():
        chat_request_rejected.emit("اكتب رسالة أو أمراً تمثيلياً صالحاً.")
        return ERR_INVALID_PARAMETER
    var server_channel := channel
    if channel == "local":
        server_channel = "nearby"
    var err: Error = ApiClient.send_chat(server_channel, str(prepared["wire_message"]), recipient_account_id)
    if err != OK:
        chat_request_rejected.emit("تعذر إرسال الرسالة إلى الخادم.")
        return err
    _pending_actions.append({"kind":str(prepared["kind"]),"text":str(prepared["text"])})
    return OK

func prepare_message(raw_text: String) -> Dictionary:
    var clean := raw_text.strip_edges()
    if clean.is_empty() or clean.length() > 350:
        return {}
    var split_at := clean.find(" ")
    var command := clean if split_at < 0 else clean.substr(0, split_at).to_lower()
    var body := "" if split_at < 0 else clean.substr(split_at + 1).strip_edges()
    match command:
        "/me":
            if body.is_empty(): return {}
            return {"kind":"me","text":body,"wire_message":"[RP:ME] " + body}
        "/do":
            if body.is_empty(): return {}
            return {"kind":"do","text":body,"wire_message":"[RP:DO] " + body}
        "/try":
            if body.is_empty(): return {}
            return {"kind":"try","text":body,"wire_message":"[RP:TRY] " + body}
        _:
            return {"kind":"chat","text":clean,"wire_message":clean}

func decode_message(raw_text: String) -> Dictionary:
    var clean := raw_text.strip_edges()
    for prefix in ["[RP:ME] ", "[RP:DO] ", "[RP:TRY] "]:
        if clean.begins_with(prefix):
            return {"kind":prefix.trim_prefix("[RP:").trim_suffix("] ").to_lower(),"text":clean.trim_prefix(prefix)}
    return {"kind":"chat","text":clean}

func show_overhead(target: Node3D, kind: String, text: String) -> void:
    if not is_instance_valid(target) or text.strip_edges().is_empty():
        return
    var label := Label3D.new()
    label.name = "RPAction_" + kind
    label.text = "【 " + _display_text(kind, text).substr(0, 120) + " 】"
    label.font_size = 27
    label.outline_size = 8
    label.outline_modulate = Color("#101820")
    label.pixel_size = 0.006
    label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    label.no_depth_test = true
    label.modulate = _color_for(kind)
    label.position = Vector3(0.0, 2.45, 0.0)
    target.add_child(label)
    var tween := create_tween()
    tween.tween_interval(3.0)
    tween.tween_property(label, "modulate:a", 0.0, 2.0)
    tween.finished.connect(label.queue_free)

func _display_text(kind: String, text: String) -> String:
    match kind:
        "me": return "* " + text
        "do": return "( " + text + " )"
        "try": return "يحاول: " + text
        _: return text

func _color_for(kind: String) -> Color:
    match kind:
        "me": return Color("#8ED8FF")
        "do": return Color("#FFD66B")
        "try": return Color("#9BE7A5")
        _: return Color.WHITE

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation != "chat_send":
        return
    if not success:
        _pending_actions.clear()
        chat_request_rejected.emit(str(payload.get("detail", "رفض الخادم الرسالة.")))
        return
    if _pending_actions.is_empty():
        return
    var action: Dictionary = _pending_actions.pop_front()
    if str(action.get("kind", "chat")) != "chat":
        rp_action_accepted.emit(str(action["kind"]), str(action["text"]))
