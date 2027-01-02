extends Node

signal voice_state_changed(state: String, message: String)
signal speaking_changed(account_id: int, speaking: bool)
signal world_voice_state_changed(state: String, message: String)
signal radio_state_changed(state: String, message: String)
signal phone_call_state_changed(state: String, message: String)

var _phone_room: Object
var _phone_audio_source: Object
var _phone_audio_track: Object
var phone_call_id := 0
var phone_call_connected := false
var phone_call_connecting := false
var phone_call_microphone_enabled := false

const SAMPLE_RATE := 48000
const FRAME_SAMPLES := 480
const MIC_BUS := "Mic"

var active_recruitment_id := 0
var active_room := ""
var voice_connected := false
var microphone_enabled := false
var world_voice_mode := false
var world_voice_requested := false

# Radio is an independent LiveKit room. It stays connected while the player
# uses the ordinary city voice room, so the two push-to-talk controls coexist.
var radio_voice_mode := false
var radio_voice_requested := false
var radio_voice_connected := false
var radio_microphone_enabled := false
var active_radio_channel := ""

var _room: Object
var _radio_room: Object
var _audio_source: Object
var _audio_track: Object
var _radio_audio_source: Object
var _radio_audio_track: Object
var _mic_player: AudioStreamPlayer
var _mic_capture: AudioEffectCapture
var _audio_processor: Object
var _mic_queue := PackedFloat32Array()
var _remote_audio: Array[Dictionary] = []
var _remote_positions: Dictionary = {}
var local_voice_position := Vector3.ZERO
var local_voice_interior_id := ""
var local_voice_interior_floor := -1
var _position_broadcast_elapsed := 0.0
var _speaking := false

func _ready() -> void:
    if not ApiClient.request_finished.is_connected(_on_api_request_finished):
        ApiClient.request_finished.connect(_on_api_request_finished)

func update_local_voice_position(position: Vector3, interior_id: String = "", floor_index: int = -1) -> void:
    local_voice_position = position
    local_voice_interior_id = interior_id
    local_voice_interior_floor = floor_index

func connect_private_phone_call(payload: Dictionary) -> void:
    var call_id := int(payload.get("call_id", 0))
    # Duplicate token responses must not create multiple LiveKit rooms for one call.
    if call_id > 0 and call_id == phone_call_id and (phone_call_connecting or phone_call_connected):
        return
    var token := str(payload.get("token", ""))
    var url := str(payload.get("url", ""))
    if call_id <= 0 or token.is_empty() or url.is_empty():
        phone_call_state_changed.emit("error", "بيانات غرفة المكالمة غير مكتملة.")
        return
    if OS.has_feature("android") and not OS.get_granted_permissions().has("android.permission.RECORD_AUDIO"):
        OS.request_permissions()
        phone_call_state_changed.emit("permission", "اسمح باستخدام الميكروفون ثم أعد طلب الاتصال الصوتي.")
        return
    if not _livekit_available():
        phone_call_state_changed.emit("unavailable", "إضافة Godot LiveKit غير محملة في هذه النسخة.")
        return
    if _phone_room != null:
        leave_phone_call()
    phone_call_id = call_id
    phone_call_connecting = true
    phone_call_state_changed.emit("connecting", "جارٍ الاتصال بغرفة المكالمة الخاصة...")
    _phone_room = ClassDB.instantiate("LiveKitRoom")
    if _phone_room == null:
        phone_call_connecting = false
        phone_call_id = 0
        phone_call_state_changed.emit("error", "تعذر إنشاء غرفة المكالمة.")
        return
    _phone_room.connect("connected", Callable(self, "_on_phone_room_connected").bind(_phone_room))
    _phone_room.connect("disconnected", Callable(self, "_on_phone_room_disconnected").bind(_phone_room))
    _phone_room.connect("connection_failed", Callable(self, "_on_phone_room_connection_failed").bind(_phone_room))
    _phone_room.connect("track_subscribed", Callable(self, "_on_track_subscribed").bind("phone"))
    _phone_room.connect("data_received", Callable(self, "_on_room_data_received").bind("phone"))
    var started: bool = bool(_phone_room.call("connect_to_room", url, token,
        {"auto_subscribe": true, "auto_reconnect": true}))
    if not started:
        phone_call_connecting = false
        phone_call_id = 0
        _phone_room = null
        phone_call_state_changed.emit("error", "تعذر بدء اتصال غرفة المكالمة.")

func set_phone_call_microphone(enabled: bool) -> void:
    if not phone_call_connected or _phone_audio_track == null:
        phone_call_state_changed.emit("error", "لا توجد مكالمة صوتية متصلة.")
        return
    phone_call_microphone_enabled = enabled
    _mic_queue.clear()
    if enabled:
        _ensure_microphone_playing()
        if _phone_audio_track.has_method("unmute"):
            _phone_audio_track.call("unmute")
    else:
        if _phone_audio_track.has_method("mute"):
            _phone_audio_track.call("mute")
        if not microphone_enabled and not radio_microphone_enabled and not phone_call_microphone_enabled:
            _set_speaking(false)
        _refresh_microphone_capture()
    phone_call_state_changed.emit("talking" if enabled else "connected",
        "ميكروفون المكالمة مفتوح." if enabled else "ميكروفون المكالمة مكتوم.")

func leave_phone_call() -> void:
    phone_call_microphone_enabled = false
    if _phone_audio_track != null and _phone_audio_track.has_method("mute"):
        _phone_audio_track.call("mute")
    _cleanup_remote_audio("phone")
    if _phone_room != null and _phone_room.has_method("disconnect_from_room"):
        _phone_room.call("disconnect_from_room")
    _phone_room = null
    _phone_audio_source = null
    _phone_audio_track = null
    phone_call_connected = false
    phone_call_connecting = false
    phone_call_id = 0
    _refresh_microphone_capture()
    phone_call_state_changed.emit("disconnected", "تم قطع صوت المكالمة الخاصة.")

func connect_world_voice() -> void:
    if ApiClient.access_token.is_empty():
        world_voice_state_changed.emit("error", "سجّل الدخول أولاً لاستخدام صوت المدينة.")
        return
    if voice_connected and world_voice_mode:
        return
    if OS.has_feature("android") and not OS.get_granted_permissions().has("android.permission.RECORD_AUDIO"):
        OS.request_permissions()
        world_voice_state_changed.emit("permission", "اسمح باستخدام الميكروفون ثم اضغط للتحدث مجدداً.")
        return
    if _room != null:
        leave_interview()
    world_voice_mode = true
    world_voice_state_changed.emit("connecting", "جارٍ الاتصال بقناة صوت المدينة...")
    var request_error: Error = ApiClient.fetch_world_voice_token()
    if request_error != OK:
        world_voice_mode = false
        world_voice_requested = false
        world_voice_state_changed.emit("error", "تعذر طلب قناة الصوت: " + error_string(request_error))

func set_world_push_to_talk(pressed: bool) -> void:
    world_voice_requested = pressed
    if not world_voice_mode or not voice_connected:
        # A pending token request has no room yet; do not duplicate it. If a
        # previous room disconnected, a fresh press starts a clean reconnect.
        if pressed and (not world_voice_mode or _room != null):
            connect_world_voice()
        return
    set_microphone_enabled(pressed)
    world_voice_state_changed.emit("talking" if pressed else "connected", "أنت تتحدث الآن" if pressed else "قناة المدينة متصلة — اضغط مطولاً للتحدث.")

func connect_radio_channel(channel_id: String) -> void:
    var clean := channel_id.strip_edges()
    if clean.is_empty() or ApiClient.access_token.is_empty():
        radio_state_changed.emit("error", "سجّل الدخول واختر تردداً لاسلكياً صالحاً.")
        return
    if radio_voice_connected and radio_voice_mode and active_radio_channel == clean:
        radio_state_changed.emit("connected", "اللاسلكي متصل — اضغط مطولاً للتحدث.")
        return
    if OS.has_feature("android") and not OS.get_granted_permissions().has("android.permission.RECORD_AUDIO"):
        OS.request_permissions()
        radio_state_changed.emit("permission", "اسمح باستخدام الميكروفون ثم اضغط اللاسلكي مجدداً.")
        return
    if _radio_room != null:
        leave_radio()
    radio_voice_mode = true
    active_radio_channel = clean
    radio_state_changed.emit("connecting", "جارٍ الاتصال بترددك الخاص...")
    var request_error: Error = ApiClient.fetch_radio_token(clean)
    if request_error != OK:
        radio_voice_mode = false
        radio_voice_requested = false
        radio_state_changed.emit("error", "تعذر طلب التردد: " + error_string(request_error))

func set_radio_push_to_talk(pressed: bool) -> void:
    radio_voice_requested = pressed
    if not radio_voice_mode:
        if pressed and not active_radio_channel.is_empty():
            connect_radio_channel(active_radio_channel)
        return
    if not radio_voice_connected or _radio_audio_track == null:
        # Do not open the microphone on a stale/disconnected radio session.
        # A new press reconnects; release remains a no-op and clears intent.
        if pressed and _radio_room != null and not active_radio_channel.is_empty():
            connect_radio_channel(active_radio_channel)
        return
    radio_microphone_enabled = pressed
    _mic_queue.clear()
    if pressed:
        _ensure_microphone_playing()
        if _radio_audio_track.has_method("unmute"):
            _radio_audio_track.call("unmute")
    else:
        if _radio_audio_track.has_method("mute"):
            _radio_audio_track.call("mute")
        if not microphone_enabled:
            _set_speaking(false)
        _refresh_microphone_capture()
    radio_state_changed.emit("talking" if pressed else "connected",
        "ترسل على لاسلكي جهتك الآن" if pressed else "لاسلكي جهتك جاهز — اضغط مطولاً للإرسال.")

func leave_radio() -> void:
    radio_voice_requested = false
    radio_microphone_enabled = false
    if _radio_audio_track != null and _radio_audio_track.has_method("mute"):
        _radio_audio_track.call("mute")
    _cleanup_remote_audio("radio")
    if _radio_room != null and _radio_room.has_method("disconnect_from_room"):
        _radio_room.call("disconnect_from_room")
    _radio_room = null
    _radio_audio_source = null
    _radio_audio_track = null
    radio_voice_connected = false
    radio_voice_mode = false
    active_radio_channel = ""
    _refresh_microphone_capture()
    radio_state_changed.emit("disconnected", "تم قطع اتصال اللاسلكي فقط؛ صوت المدينة يبقى متصلاً.")

func join_interview(recruitment_id: int) -> void:
    if recruitment_id <= 0:
        voice_state_changed.emit("error", "رقم المقابلة غير صالح.")
        return
    if OS.has_feature("android") and not OS.get_granted_permissions().has("android.permission.RECORD_AUDIO"):
        OS.request_permissions()
        voice_state_changed.emit("permission", "اسمح باستخدام الميكروفون ثم اضغط الانضمام مرة أخرى.")
        return
    if not _livekit_available():
        voice_state_changed.emit("unavailable", "إضافة Godot LiveKit غير موجودة في نسخة اللعبة.")
        return
    active_recruitment_id = recruitment_id
    if voice_connected and world_voice_mode:
        voice_state_changed.emit("connected" if microphone_enabled else "muted",
            "قناة صوت المدينة متصلة؛ المقابلة تستخدم الصوت المكاني المعتاد.")
        return
    voice_state_changed.emit("connecting", "جارٍ الاتصال بصوت المدينة لإجراء المقابلة قرب المسؤول...")
    connect_world_voice()

func set_microphone_enabled(enabled: bool) -> void:
    if not voice_connected or _audio_track == null:
        voice_state_changed.emit("error", "لا توجد قناة صوت المدينة متصلة.")
        return
    microphone_enabled = enabled
    _mic_queue.clear()
    if enabled:
        _ensure_microphone_playing()
        if _audio_track.has_method("unmute"):
            _audio_track.call("unmute")
        voice_state_changed.emit("connected", "ميكروفون صوت المدينة مفتوح — يمكنك التحدث.")
    else:
        if _audio_track.has_method("mute"):
            _audio_track.call("mute")
        if not radio_microphone_enabled:
            _set_speaking(false)
        _refresh_microphone_capture()
        voice_state_changed.emit("muted", "ميكروفون صوت المدينة مكتوم.")

func leave_interview() -> void:
    if world_voice_mode:
        if microphone_enabled:
            set_microphone_enabled(false)
        active_recruitment_id = 0
        return
    if microphone_enabled:
        microphone_enabled = false
        if _audio_track != null and _audio_track.has_method("mute"):
            _audio_track.call("mute")
    _cleanup_remote_audio("main")
    _remote_positions.clear()
    if _room != null and _room.has_method("disconnect_from_room"):
        _room.call("disconnect_from_room")
    _room = null
    _audio_source = null
    _audio_track = null
    voice_connected = false
    active_room = ""
    active_recruitment_id = 0
    world_voice_mode = false
    world_voice_requested = false
    _refresh_microphone_capture()
    voice_state_changed.emit("disconnected", "غادرت غرفة الصوت الحالية.")
    world_voice_state_changed.emit("disconnected", "انقطع اتصال صوت المدينة.")

func _livekit_available() -> bool:
    return ClassDB.class_exists("LiveKitRoom") and ClassDB.class_exists("LiveKitAudioSource") and ClassDB.class_exists("LiveKitLocalAudioTrack") and ClassDB.class_exists("LiveKitAudioStream")

func _process(delta: float) -> void:
    if voice_connected and world_voice_mode and _room != null:
        _position_broadcast_elapsed += delta
        if _position_broadcast_elapsed >= 0.25:
            _position_broadcast_elapsed = 0.0
            var position_packet := JSON.stringify({
                "x": local_voice_position.x,
                "y": local_voice_position.y,
                "z": local_voice_position.z,
                "interior_id": local_voice_interior_id,
                "interior_floor": local_voice_interior_floor,
            }).to_utf8_buffer()
            var local_participant: Object = _room.call("get_local_participant")
            local_participant.call("publish_data", position_packet, false, PackedStringArray(), "voice_position")
    if (microphone_enabled or radio_microphone_enabled or phone_call_microphone_enabled) and is_instance_valid(_mic_capture):
        var stereo: PackedVector2Array = _mic_capture.get_buffer(FRAME_SAMPLES)
        for sample in stereo:
            _mic_queue.append((sample.x + sample.y) * 0.5)
        while _mic_queue.size() >= FRAME_SAMPLES:
            var frame := PackedFloat32Array()
            frame.resize(FRAME_SAMPLES)
            for index in range(FRAME_SAMPLES):
                frame[index] = _mic_queue[index]
            _mic_queue = _mic_queue.slice(FRAME_SAMPLES)
            _publish_microphone_frame(frame)
    for stream_data in _remote_audio:
        var stream: Object = stream_data.get("stream")
        var playback: AudioStreamGeneratorPlayback = stream_data.get("playback")
        var remote_player: AudioStreamPlayer = stream_data.get("player")
        if stream != null and is_instance_valid(playback):
            stream.call("poll", playback)
        if is_instance_valid(remote_player):
            if str(stream_data.get("room_kind", "main")) == "main" and world_voice_mode:
                var participant_id := int(stream_data.get("participant_id", 0))
                if _remote_positions.has(participant_id):
                    var position_data: Dictionary = _remote_positions[participant_id]
                    var position_age_ms := Time.get_ticks_msec() - int(position_data.get("received_at", 0))
                    if position_age_ms > 1500:
                        remote_player.volume_db = -80.0
                        continue
                    var remote_interior_id := str(position_data.get("interior_id", ""))
                    var remote_interior_floor := int(position_data.get("interior_floor", -1))
                    var same_interior := remote_interior_id == local_voice_interior_id
                    var same_floor := local_voice_interior_id.is_empty() or remote_interior_floor == local_voice_interior_floor
                    if not same_interior or not same_floor:
                        remote_player.volume_db = -80.0
                        continue
                    var remote_position: Vector3 = position_data.get("position", Vector3.ZERO)
                    var distance := local_voice_position.distance_to(remote_position)
                    var normalized := clampf(distance / 35.0, 0.0, 1.0)
                    remote_player.volume_db = -80.0 if distance >= 35.0 else lerpf(0.0, -36.0, normalized)
                else:
                    remote_player.volume_db = -80.0
            else:
                remote_player.volume_db = 0.0

func _on_api_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    var is_world_voice := operation == "world_voice_token"
    var is_radio_voice := operation == "radio_token"
    var is_phone_call := operation == "v86_phone_call_audio_token"
    if not is_world_voice and not is_radio_voice and not is_phone_call:
        return
    if not success:
        var failure_message := str(payload.get("detail", "تعذر الحصول على رمز الصوت."))
        if is_world_voice:
            world_voice_mode = false
            world_voice_requested = false
            microphone_enabled = false
            _mic_queue.clear()
            _refresh_microphone_capture()
            world_voice_state_changed.emit("error", failure_message)
        elif is_radio_voice:
            radio_voice_mode = false
            radio_voice_requested = false
            radio_microphone_enabled = false
            _mic_queue.clear()
            _refresh_microphone_capture()
            radio_state_changed.emit("error", failure_message)
        elif is_phone_call:
            phone_call_state_changed.emit("error", failure_message)
        return
    if is_radio_voice:
        # Ignore an outdated token response if the player switched channel or left.
        if not radio_voice_mode or str(payload.get("channel_id", "")) != active_radio_channel:
            return
        _open_radio_room(payload)
        return
    if is_phone_call:
        connect_private_phone_call(payload)
        return
    world_voice_mode = is_world_voice
    if is_world_voice:
        world_voice_state_changed.emit("connecting", "تم إصدار رمز صوت المدينة؛ جارٍ فتح القناة...")
    _open_main_room(payload)

func _open_main_room(payload: Dictionary) -> void:
    if not _livekit_available():
        voice_state_changed.emit("unavailable", "إضافة Godot LiveKit غير محملة؛ لم يتم الادعاء بوجود اتصال صوتي.")
        return
    active_room = str(payload.get("room", ""))
    _room = ClassDB.instantiate("LiveKitRoom")
    if _room == null:
        voice_state_changed.emit("error", "تعذر إنشاء غرفة LiveKit.")
        return
    _room.connect("connected", Callable(self, "_on_room_connected").bind(_room))
    _room.connect("disconnected", Callable(self, "_on_room_disconnected").bind(_room))
    _room.connect("connection_failed", Callable(self, "_on_room_connection_failed").bind(_room))
    _room.connect("track_subscribed", Callable(self, "_on_track_subscribed").bind("main"))
    _room.connect("data_received", Callable(self, "_on_room_data_received").bind("main"))
    var started: bool = bool(_room.call("connect_to_room", str(payload.get("url", "")),
        str(payload.get("token", "")), {"auto_subscribe": true, "auto_reconnect": true}))
    if not started:
        voice_state_changed.emit("error", "تعذر بدء اتصال LiveKit.")

func _open_radio_room(payload: Dictionary) -> void:
    if not _livekit_available():
        radio_state_changed.emit("unavailable", "إضافة Godot LiveKit غير محملة؛ اللاسلكي غير متاح في هذه النسخة.")
        return
    _radio_room = ClassDB.instantiate("LiveKitRoom")
    if _radio_room == null:
        radio_state_changed.emit("error", "تعذر إنشاء غرفة اللاسلكي.")
        return
    _radio_room.connect("connected", Callable(self, "_on_radio_room_connected").bind(_radio_room))
    _radio_room.connect("disconnected", Callable(self, "_on_radio_room_disconnected").bind(_radio_room))
    _radio_room.connect("connection_failed", Callable(self, "_on_radio_room_connection_failed").bind(_radio_room))
    _radio_room.connect("track_subscribed", Callable(self, "_on_track_subscribed").bind("radio"))
    _radio_room.connect("data_received", Callable(self, "_on_room_data_received").bind("radio"))
    var started: bool = bool(_radio_room.call("connect_to_room", str(payload.get("url", "")),
        str(payload.get("token", "")), {"auto_subscribe": true, "auto_reconnect": true}))
    if not started:
        radio_state_changed.emit("error", "تعذر بدء اتصال غرفة اللاسلكي.")

func _on_room_connected(room: Object) -> void:
    if room != _room:
        return
    _audio_source = ClassDB.class_call_static("LiveKitAudioSource", "create", SAMPLE_RATE, 1, 200)
    if _audio_source == null:
        voice_state_changed.emit("error", "تعذر إنشاء مصدر ميكروفون صوت المدينة.")
        _room.call("disconnect_from_room")
        return
    var track_name := "world_microphone" if world_voice_mode else "interview_microphone"
    _audio_track = ClassDB.class_call_static("LiveKitLocalAudioTrack", "create", track_name, _audio_source)
    if _audio_track == null or not _setup_microphone_capture():
        voice_connected = false
        voice_state_changed.emit("error", "تعذر تجهيز التقاط الميكروفون؛ لن تُعتمد المقابلة.")
        _room.call("disconnect_from_room")
        return
    if _audio_track.has_method("mute"):
        _audio_track.call("mute")
    voice_connected = true
    var local_participant: Object = _room.call("get_local_participant")
    local_participant.call("publish_track", _audio_track, {})
    if world_voice_mode:
        world_voice_state_changed.emit("connected", "صوت المدينة متصل — يعمل بالتزامن مع لاسلكي جهتك.")
        voice_state_changed.emit("connected", "صوت القرب متصل. تحدث مع المسؤول الموجود بجانبك.")
        if world_voice_requested:
            set_microphone_enabled(true)
    else:
        voice_state_changed.emit("connected", "اتصلت بغرفة المقابلة. اضغط فتح الميكروفون للتحدث.")

func _on_phone_room_connected(room: Object) -> void:
    if room != _phone_room:
        return
    _phone_audio_source = ClassDB.class_call_static("LiveKitAudioSource", "create", SAMPLE_RATE, 1, 200)
    _phone_audio_track = ClassDB.class_call_static("LiveKitLocalAudioTrack", "create",
        "private_phone_microphone", _phone_audio_source) if _phone_audio_source != null else null
    if _phone_audio_track == null or not _setup_microphone_capture():
        phone_call_state_changed.emit("error", "تعذر تجهيز ميكروفون المكالمة.")
        room.call("disconnect_from_room")
        return
    if _phone_audio_track.has_method("mute"):
        _phone_audio_track.call("mute")
    phone_call_connected = true
    phone_call_connecting = false
    var local_participant: Object = room.call("get_local_participant")
    local_participant.call("publish_track", _phone_audio_track, {})
    phone_call_state_changed.emit("connected", "اتصلت بغرفة المكالمة الخاصة. الميكروفون مكتوم حتى تفتحه.")

func _on_phone_room_disconnected(room: Object) -> void:
    if room != _phone_room:
        return
    phone_call_connected = false
    phone_call_connecting = false
    phone_call_microphone_enabled = false
    _mic_queue.clear()
    _cleanup_remote_audio("phone")
    if _phone_audio_track != null and _phone_audio_track.has_method("mute"):
        _phone_audio_track.call("mute")
    if not microphone_enabled and not radio_microphone_enabled and not phone_call_microphone_enabled:
        _set_speaking(false)
    _refresh_microphone_capture()
    phone_call_state_changed.emit("disconnected", "انقطع اتصال صوت المكالمة.")

func _on_phone_room_connection_failed(error: String, room: Object) -> void:
    if room != _phone_room:
        return
    phone_call_connected = false
    phone_call_connecting = false
    phone_call_microphone_enabled = false
    _mic_queue.clear()
    _cleanup_remote_audio("phone")
    if _phone_audio_track != null and _phone_audio_track.has_method("mute"):
        _phone_audio_track.call("mute")
    _refresh_microphone_capture()
    phone_call_state_changed.emit("error", "فشل اتصال المكالمة: " + error)

func _on_radio_room_connected(room: Object) -> void:
    if room != _radio_room:
        return
    _radio_audio_source = ClassDB.class_call_static("LiveKitAudioSource", "create", SAMPLE_RATE, 1, 200)
    _radio_audio_track = ClassDB.class_call_static("LiveKitLocalAudioTrack", "create", "radio_microphone", _radio_audio_source) if _radio_audio_source != null else null
    if _radio_audio_track == null or not _setup_microphone_capture():
        radio_state_changed.emit("error", "تعذر تجهيز ميكروفون اللاسلكي.")
        _radio_room.call("disconnect_from_room")
        return
    if _radio_audio_track.has_method("mute"):
        _radio_audio_track.call("mute")
    radio_voice_connected = true
    var local_participant: Object = _radio_room.call("get_local_participant")
    local_participant.call("publish_track", _radio_audio_track, {})
    radio_state_changed.emit("connected", "لاسلكي جهتك متصل — صوت المدينة يبقى مستقلاً.")
    if radio_voice_requested:
        set_radio_push_to_talk(true)

func _setup_microphone_capture() -> bool:
    if is_instance_valid(_mic_capture) and is_instance_valid(_mic_player):
        return true
    var bus_index := AudioServer.get_bus_index(MIC_BUS)
    if bus_index < 0 or AudioServer.get_bus_effect_count(bus_index) == 0:
        return false
    _mic_capture = AudioServer.get_bus_effect(bus_index, 0) as AudioEffectCapture
    if _mic_capture == null:
        return false
    _mic_player = AudioStreamPlayer.new()
    _mic_player.name = "LiveKitMicrophoneInput"
    _mic_player.stream = AudioStreamMicrophone.new()
    _mic_player.bus = MIC_BUS
    add_child(_mic_player)
    if ClassDB.class_exists("LiveKitAudioProcessingModule"):
        _audio_processor = ClassDB.class_call_static("LiveKitAudioProcessingModule", "create",
            {"noise_suppression": true, "high_pass_filter": true, "auto_gain_control": true})
    return true

func _ensure_microphone_playing() -> void:
    if is_instance_valid(_mic_player) and not _mic_player.playing:
        _mic_player.play()

func _refresh_microphone_capture() -> void:
    if microphone_enabled or radio_microphone_enabled or phone_call_microphone_enabled:
        _ensure_microphone_playing()
    elif is_instance_valid(_mic_player):
        _mic_player.stop()

func _publish_microphone_frame(frame: PackedFloat32Array) -> void:
    var rms := 0.0
    for sample in frame:
        rms += sample * sample
    rms = sqrt(rms / float(frame.size()))
    var now_speaking := rms > 0.012
    if now_speaking != _speaking:
        _set_speaking(now_speaking)
    var outgoing := frame
    if _audio_processor != null:
        outgoing = _audio_processor.call("process_stream", frame, SAMPLE_RATE, 1)
        if outgoing.is_empty():
            return
    if microphone_enabled and voice_connected and _audio_source != null:
        _audio_source.call("capture_frame", outgoing, SAMPLE_RATE, 1, outgoing.size())
    if radio_microphone_enabled and radio_voice_connected and _radio_audio_source != null:
        _radio_audio_source.call("capture_frame", outgoing, SAMPLE_RATE, 1, outgoing.size())
    if phone_call_microphone_enabled and phone_call_connected and _phone_audio_source != null:
        _phone_audio_source.call("capture_frame", outgoing, SAMPLE_RATE, 1, outgoing.size())

func _set_speaking(speaking: bool) -> void:
    if _speaking == speaking:
        return
    _speaking = speaking
    var data := JSON.stringify({"speaking": speaking}).to_utf8_buffer()
    if _room != null and voice_connected and (microphone_enabled or not speaking):
        var local_participant: Object = _room.call("get_local_participant")
        local_participant.call("publish_data", data, true, PackedStringArray(), "voice_activity")
    if _radio_room != null and radio_voice_connected and (radio_microphone_enabled or not speaking):
        var radio_participant: Object = _radio_room.call("get_local_participant")
        radio_participant.call("publish_data", data, true, PackedStringArray(), "voice_activity")
    if _phone_room != null and phone_call_connected and (phone_call_microphone_enabled or not speaking):
        var phone_participant: Object = _phone_room.call("get_local_participant")
        phone_participant.call("publish_data", data, true, PackedStringArray(), "voice_activity")

func _on_room_data_received(data: PackedByteArray, participant: Object, _kind: int, topic: String, room_kind: String) -> void:
    var account_id := int(participant.call("get_identity"))
    var parsed: Variant = JSON.parse_string(data.get_string_from_utf8())
    if not parsed is Dictionary:
        return
    if topic == "voice_activity":
        speaking_changed.emit(account_id, bool(parsed.get("speaking", false)))
    elif topic == "voice_position" and room_kind == "main":
        _remote_positions[account_id] = {
            "position": Vector3(
                float(parsed.get("x", 0.0)),
                float(parsed.get("y", 0.0)),
                float(parsed.get("z", 0.0))
            ),
            "received_at": Time.get_ticks_msec(),
            "interior_id": str(parsed.get("interior_id", "")),
            "interior_floor": int(parsed.get("interior_floor", -1)),
        }

func _on_track_subscribed(track: Object, _publication: Object, participant: Object, room_kind: String) -> void:
    if int(track.call("get_kind")) != 1 or not ClassDB.class_exists("LiveKitAudioStream"):
        return
    var audio_stream: Object = ClassDB.class_call_static("LiveKitAudioStream", "from_track", track)
    if audio_stream == null:
        return
    var generator := AudioStreamGenerator.new()
    generator.mix_rate = int(audio_stream.call("get_sample_rate"))
    generator.buffer_length = 0.25
    var player := AudioStreamPlayer.new()
    var audio_prefix := "RadioAudio_" if room_kind == "radio" else ("PhoneCallAudio_" if room_kind == "phone" else "WorldAudio_")
    player.name = audio_prefix + str(participant.call("get_identity"))
    player.stream = generator
    add_child(player)
    player.play()
    var playback := player.get_stream_playback() as AudioStreamGeneratorPlayback
    _remote_audio.append({"stream": audio_stream, "player": player, "playback": playback, "room_kind": room_kind, "participant_id": int(participant.call("get_identity"))})

func _cleanup_remote_audio(room_kind: String) -> void:
    var keep: Array[Dictionary] = []
    for stream_data in _remote_audio:
        if str(stream_data.get("room_kind", "main")) != room_kind:
            keep.append(stream_data)
            continue
        var stream: Object = stream_data.get("stream")
        var player: AudioStreamPlayer = stream_data.get("player")
        if stream != null and stream.has_method("close"):
            stream.call("close")
        if is_instance_valid(player):
            player.stop()
            player.queue_free()
    _remote_audio = keep

func _on_room_disconnected(room: Object) -> void:
    if room != _room:
        return
    voice_connected = false
    microphone_enabled = false
    if world_voice_mode:
        world_voice_requested = false
    _mic_queue.clear()
    _cleanup_remote_audio("main")
    if _audio_track != null and _audio_track.has_method("mute"):
        _audio_track.call("mute")
    if not radio_microphone_enabled:
        _set_speaking(false)
    _refresh_microphone_capture()
    voice_state_changed.emit("disconnected", "انقطع اتصال غرفة الصوت الحالية.")
    if world_voice_mode:
        world_voice_state_changed.emit("disconnected", "انقطع اتصال صوت المدينة.")

func _on_room_connection_failed(error: String, room: Object) -> void:
    if room != _room:
        return
    var was_world_voice := world_voice_mode
    voice_connected = false
    microphone_enabled = false
    world_voice_requested = false
    world_voice_mode = false
    _mic_queue.clear()
    _cleanup_remote_audio("main")
    if _audio_track != null and _audio_track.has_method("mute"):
        _audio_track.call("mute")
    _refresh_microphone_capture()
    voice_state_changed.emit("error", "فشل اتصال LiveKit: " + error)
    if was_world_voice:
        world_voice_state_changed.emit("error", "فشل اتصال صوت المدينة: " + error)

func _on_radio_room_disconnected(room: Object) -> void:
    if room != _radio_room:
        return
    radio_voice_connected = false
    radio_microphone_enabled = false
    radio_voice_requested = false
    radio_voice_mode = false
    _mic_queue.clear()
    _cleanup_remote_audio("radio")
    if _radio_audio_track != null and _radio_audio_track.has_method("mute"):
        _radio_audio_track.call("mute")
    if not microphone_enabled:
        _set_speaking(false)
    _refresh_microphone_capture()
    radio_state_changed.emit("disconnected", "انقطع اتصال اللاسلكي.")

func _on_radio_room_connection_failed(error: String, room: Object) -> void:
    if room != _radio_room:
        return
    radio_voice_connected = false
    radio_microphone_enabled = false
    radio_voice_requested = false
    radio_voice_mode = false
    _mic_queue.clear()
    _cleanup_remote_audio("radio")
    if _radio_audio_track != null and _radio_audio_track.has_method("mute"):
        _radio_audio_track.call("mute")
    _refresh_microphone_capture()
    radio_state_changed.emit("error", "فشل اتصال اللاسلكي: " + error)
