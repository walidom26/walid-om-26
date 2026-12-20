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
    var previous := target.get_node_or_null("RPChatBubble")
    if is_instance_valid(previous):
        target.remove_child(previous)
        previous.queue_free()

    var lines := _wrap_bubble_text(_display_text(kind, text), 38)
    var bubble_text := "\\n".join(lines)
    var longest := 1
    for line in lines:
        longest = maxi(longest, line.length())
    var bubble_width := clampf(0.42 + float(longest) * 0.025, 0.58, 1.38)
    var bubble_height := 0.18 + float(lines.size()) * 0.115

    var bubble := Node3D.new()
    bubble.name = "RPChatBubble"
    target.add_child(bubble)

    var border_mesh := MeshInstance3D.new()
    var border_quad := QuadMesh.new()
    border_quad.size = Vector2(bubble_width, bubble_height)
    border_mesh.mesh = border_quad
    var border_material := StandardMaterial3D.new()
    border_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    border_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    border_material.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
    border_material.no_depth_test = true
    border_material.albedo_color = Color("#C9A85C", 0.96)
    border_mesh.material_override = border_material
    border_mesh.position = Vector3(0.0, 2.48, 0.0)
    bubble.add_child(border_mesh)

    var fill_mesh := MeshInstance3D.new()
    var fill_quad := QuadMesh.new()
    fill_quad.size = Vector2(maxf(0.1, bubble_width - 0.025), maxf(0.1, bubble_height - 0.025))
    fill_mesh.mesh = fill_quad
    var fill_material := StandardMaterial3D.new()
    fill_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    fill_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    fill_material.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
    fill_material.no_depth_test = true
    fill_material.albedo_color = Color("#101B28", 0.94)
    fill_mesh.material_override = fill_material
    fill_mesh.position = Vector3(0.0, 2.48, 0.002)
    bubble.add_child(fill_mesh)

    var label := Label3D.new()
    label.name = "SpeechText"
    label.text = bubble_text
    label.width = bubble_width / 0.0025
    label.font_size = 27
    label.outline_size = 6
    label.outline_modulate = Color("#07111D", 1.0)
    label.pixel_size = 0.0025
    label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    label.no_depth_test = true
    label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
    label.text_direction = TextServer.DIRECTION_AUTO
    label.language = "ar"
    label.modulate = Color("#F5F1E8", 1.0)
    label.position = Vector3(0.0, 2.48, 0.008)
    bubble.add_child(label)

    var tween := create_tween()
    tween.tween_interval(3.5)
    tween.set_parallel(true)
    tween.tween_property(label, "modulate:a", 0.0, 1.5)
    tween.tween_property(border_material, "albedo_color:a", 0.0, 1.5)
    tween.tween_property(fill_material, "albedo_color:a", 0.0, 1.5)
    tween.chain().tween_callback(bubble.queue_free)

func _wrap_bubble_text(value: String, max_chars: int) -> PackedStringArray:
    var result := PackedStringArray()
    var current := ""
    for word in value.split(" ", false):
        if current.is_empty():
            current = word
        elif current.length() + word.length() + 1 <= max_chars:
            current += " " + word
        else:
            result.append(current)
            current = word
    if not current.is_empty():
        result.append(current)
    if result.is_empty():
        result.append(value.substr(0, max_chars))
    if result.size() > 3:
        result.resize(3)
        result[2] = result[2].substr(0, max_chars - 1) + "…"
    return result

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
