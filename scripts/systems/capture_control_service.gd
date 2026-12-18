extends Node
## Server-authoritative capture progress and timed territory rewards.
## Player identity, authentication and faction membership must be verified by the trusted game server
## before calling player_enter_zone or request_supply_crate_claim.

signal capture_progress_changed(zone_id: String, progress: float, team_key: String, contested: bool)
signal capture_contested(zone_id: String, contested: bool, team_keys: Array)
signal capture_completed(zone_id: String, team_key: String, reward: Dictionary)
signal capture_reward_distribution_requested(zone_id: String, team_key: String, owner_kind: String, participant_account_ids: Array, capture_event_id: String, reward: Dictionary)
signal capture_owner_presentation_changed(zone_id: String, owner_kind: String, public_label: String, faction_id: String, gang_id: String, gang_name: String, gang_tag: String, gang_color: String, gang_logo: String)
signal global_announcement_requested(message: String, payload: Dictionary)
signal reward_requested(team_key: String, zone_id: String, reward: Dictionary)
signal perk_unlocked(team_key: String, perk_id: String, duration_seconds: int, value: float)
signal supply_crate_state_changed(crate_id: String, available: bool)

const DECAY_INTERVAL_SECONDS := 3.0
const DECAY_PERCENT := 1.0
const CAPTURE_RATE_PERCENT := 1.0
const MIN_CAPTURE_PARTICIPATION_SECONDS := 5.0
const CAPTURE_FACTIONS := ["gang", "police", "army", "republican_guard", "ems"]

var _zones: Dictionary = {}
var _pending_owner_states: Dictionary = {}
var _supply_crates: Dictionary = {}
var _active_perks: Dictionary = {}


func _ready() -> void:
	if not multiplayer.peer_connected.is_connected(_on_capture_peer_connected):
		multiplayer.peer_connected.connect(_on_capture_peer_connected)


func _on_capture_peer_connected(peer_id: int) -> void:
	if not _is_authority():
		return
	for zone_id in _zones.keys():
		var state: Dictionary = _zones[zone_id]
		var team_key := str(state.get("owner_team", ""))
		if team_key.is_empty():
			continue
		var metadata: Dictionary = state.get("team_metadata", {}).get(team_key, {})
		rpc_id(peer_id, "_receive_capture_owner_state", str(zone_id), team_key, metadata.duplicate(true))


func _is_authority() -> bool:
	if multiplayer.multiplayer_peer == null:
		return true
	return multiplayer.is_server()


func register_zone(config: Dictionary) -> void:
	var zone_id := str(config.get("id", "")).strip_edges().to_lower()
	if zone_id.is_empty() or _zones.has(zone_id):
		return
	var reward: Dictionary = config.get("reward", {}).duplicate(true)
	_zones[zone_id] = {
		"config": config.duplicate(true),
		"players": {},
		"progress": 0.0,
		"progress_team": "",
		"owner_team": "",
		"contested": false,
		"capture_accumulator": 0.0,
		"decay_accumulator": 0.0,
		"street_control": {},
		"participants": {},
		"participant_seconds": {},
		"account_by_peer": {},
		"team_metadata": {},
		"capture_sequence": 0,
		"last_capture_event_id": "",
		"reward": reward
	}
	if _pending_owner_states.has(zone_id):
		var pending_state: Dictionary = _pending_owner_states[zone_id]
		_pending_owner_states.erase(zone_id)
		_apply_owner_state(zone_id, str(pending_state.get("team_key", "")),
			pending_state.get("owner_metadata", {}), _is_authority())


func bind_zone_area(area: Area3D, zone_id: String) -> void:
	# Public capture points are a separate system from gang-owned neighborhood territories.
	if area == null or not _zones.has(zone_id):
		return
	if area.is_in_group("gang_territory") or area.is_in_group("capture_territory"):
		push_warning("[CaptureControlService] Refusing to bind a gang territory as a public capture point: " + zone_id)
		return
	if not area.is_in_group("onestate_capture_points") and not area.is_in_group("public_capture_points"):
		push_warning("[CaptureControlService] Area is not registered as a public capture point: " + zone_id)
		return
	var entered := Callable(self, "_on_zone_body_entered").bind(zone_id)
	var exited := Callable(self, "_on_zone_body_exited").bind(zone_id)
	if not area.body_entered.is_connected(entered):
		area.body_entered.connect(entered)
	if not area.body_exited.is_connected(exited):
		area.body_exited.connect(exited)


func _on_zone_body_entered(body: Node3D, zone_id: String) -> void:
	if not _is_authority() or body == null:
		return
	var player_id := int(body.get_meta("peer_id", body.get_multiplayer_authority()))
	var faction_id := str(body.get_meta("faction_id", ""))
	var gang_id := str(body.get_meta("gang_id", ""))
	var authenticated := bool(body.get_meta("authenticated", false))
	var account_id := int(body.get_meta("account_id", 0))
	player_enter_zone(
		zone_id, player_id, faction_id, gang_id, authenticated, account_id,
		str(body.get_meta("gang_name", "")), str(body.get_meta("gang_tag", "")),
		str(body.get_meta("gang_color", "")), str(body.get_meta("gang_logo", "")))


func _on_zone_body_exited(body: Node3D, zone_id: String) -> void:
	if not _is_authority() or body == null:
		return
	var player_id := int(body.get_meta("peer_id", body.get_multiplayer_authority()))
	player_exit_zone(zone_id, player_id)


func player_enter_zone(zone_id: String, player_id: int, faction_id: String,
		gang_id: String = "", authenticated: bool = false, account_id: int = 0,
		gang_name: String = "", gang_tag: String = "", gang_color: String = "",
		gang_logo: String = "") -> bool:
	if not _is_authority() or not _zones.has(zone_id) or player_id <= 0 or not authenticated:
		return false
	var faction := faction_id.strip_edges().to_lower()
	if faction not in CAPTURE_FACTIONS:
		return false
	var team_key := ""
	if faction == "gang":
		if gang_id.strip_edges().is_empty():
			return false
		team_key = "gang:" + gang_id.strip_edges().to_lower()
	else:
		team_key = faction
	var state: Dictionary = _zones[zone_id]
	state["players"][player_id] = team_key
	if account_id > 0:
		state["account_by_peer"][player_id] = account_id
	state["team_metadata"][team_key] = {
		"faction_id": faction if faction != "gang" else "",
		"gang_id": gang_id.strip_edges(),
		"gang_name": gang_name.strip_edges(),
		"gang_tag": gang_tag.strip_edges(),
		"gang_color": gang_color.strip_edges(),
		"gang_logo": gang_logo.strip_edges()
	}
	# Participation time is accumulated only while the authenticated player is inside the active zone.
	# A brief touch of the capture ring does not qualify for a government payout.
	if account_id > 0:
		var participant_seconds: Dictionary = state["participant_seconds"]
		if not participant_seconds.has(team_key):
			participant_seconds[team_key] = {}
		if not participant_seconds[team_key].has(account_id):
			participant_seconds[team_key][account_id] = 0.0
		state["participant_seconds"] = participant_seconds
	return true


func player_exit_zone(zone_id: String, player_id: int) -> void:
	if not _is_authority() or not _zones.has(zone_id):
		return
	_zones[zone_id]["players"].erase(player_id)


func set_street_control(zone_id: String, team_key: String, street_id: String, controlled: bool) -> bool:
	if not _is_authority() or not _zones.has(zone_id) or team_key.strip_edges().is_empty() or street_id.strip_edges().is_empty():
		return false
	var config: Dictionary = _zones[zone_id]["config"]
	var allowed_control_ids: Array = config.get("control_ids", [])
	if allowed_control_ids.is_empty() or street_id not in allowed_control_ids:
		return false
	var controls: Dictionary = _zones[zone_id]["street_control"]
	if not controls.has(team_key):
		controls[team_key] = {}
	if controlled:
		controls[team_key][street_id] = true
	else:
		controls[team_key].erase(street_id)
	_zones[zone_id]["street_control"] = controls
	return true


func apply_authoritative_state(zones: Array) -> void:
	if not _is_authority():
		return
	for entry in zones:
		if not entry is Dictionary:
			continue
		var zone_id := str(entry.get("zone_id", "")).strip_edges().to_lower()
		var team_key := str(entry.get("owner_key", "")).strip_edges()
		if zone_id.is_empty() or team_key.is_empty():
			continue
		_apply_owner_state(zone_id, team_key, entry.get("owner_metadata", {}), true)


func _apply_owner_state(zone_id: String, team_key: String, owner_metadata: Dictionary, replicate: bool) -> void:
	if not _zones.has(zone_id):
		_pending_owner_states[zone_id] = {"team_key":team_key,"owner_metadata":owner_metadata.duplicate(true)}
		return
	var state: Dictionary = _zones[zone_id]
	state["progress"] = 100.0
	state["progress_team"] = team_key
	state["owner_team"] = team_key
	state["contested"] = false
	state["participants"] = {}
	state["participant_seconds"] = {}
	state["team_metadata"][team_key] = owner_metadata.duplicate(true)
	_zones[zone_id] = state
	capture_progress_changed.emit(zone_id, 100.0, team_key, false)
	var presentation := get_owner_presentation(zone_id)
	capture_owner_presentation_changed.emit(
		zone_id, str(presentation.get("owner_kind", "")), str(presentation.get("public_label", "")),
		str(presentation.get("faction_id", "")), str(presentation.get("gang_id", "")),
		str(presentation.get("gang_name", "")), str(presentation.get("gang_tag", "")),
		str(presentation.get("gang_color", "")), str(presentation.get("gang_logo", "")))
	if replicate and _is_authority():
		rpc("_receive_capture_owner_state", zone_id, team_key, owner_metadata.duplicate(true))


@rpc("authority", "call_remote", "reliable")
func _receive_capture_owner_state(zone_id: String, team_key: String, owner_metadata: Dictionary) -> void:
	if _is_authority():
		return
	_apply_owner_state(zone_id, team_key, owner_metadata, false)


func get_owner_presentation(zone_id: String) -> Dictionary:
	if not _zones.has(zone_id):
		return {}
	var state: Dictionary = _zones[zone_id]
	var owner_team := str(state["owner_team"])
	if owner_team.is_empty():
		return {"owner_kind": "neutral", "public_label": "منطقة مفتوحة"}
	var metadata: Dictionary = state["team_metadata"].get(owner_team, {})
	if owner_team.begins_with("gang:"):
		var gang_id := str(metadata.get("gang_id", owner_team.trim_prefix("gang:")))
		var gang_name := str(metadata.get("gang_name", ""))
		return {
			"owner_kind": "gang",
			"public_label": gang_name if not gang_name.is_empty() else gang_id,
			"gang_id": gang_id,
			"gang_name": gang_name,
			"gang_tag": str(metadata.get("gang_tag", "")),
			"gang_color": str(metadata.get("gang_color", "")),
			"gang_logo": str(metadata.get("gang_logo", ""))
		}
	return {
		"owner_kind": "government",
		"public_label": "تحت سيطرة الدولة",
		"faction_id": owner_team
	}


func get_zone_state(zone_id: String) -> Dictionary:
	if not _zones.has(zone_id):
		return {}
	var state: Dictionary = _zones[zone_id]
	return {
		"progress": float(state["progress"]),
		"progress_team": str(state["progress_team"]),
		"owner_team": str(state["owner_team"]),
		"contested": bool(state["contested"]),
		"present_players": (state["players"] as Dictionary).size(),
		"owner_presentation": get_owner_presentation(zone_id)
	}


func _process(delta: float) -> void:
	if not _is_authority():
		return
	for zone_id in _zones.keys():
		_step_zone(str(zone_id), maxf(delta, 0.0))
	_step_supply_crates(maxf(delta, 0.0))


func _step_zone(zone_id: String, delta: float) -> void:
	var state: Dictionary = _zones[zone_id]
	var players: Dictionary = state["players"]
	var present_teams: Dictionary = {}
	for team_key in players.values():
		present_teams[str(team_key)] = true
	var team_count := present_teams.size()
	if team_count > 1:
		var was_contested := bool(state["contested"])
		state["contested"] = true
		state["capture_accumulator"] = 0.0
		state["decay_accumulator"] = 0.0
		if not was_contested:
			capture_contested.emit(zone_id, true, present_teams.keys())
			_publish_capture_state(zone_id, state)
		return
	if bool(state["contested"]):
		state["contested"] = false
		capture_contested.emit(zone_id, false, present_teams.keys())
		_publish_capture_state(zone_id, state)
	if team_count == 1:
		var active_team := str(present_teams.keys()[0])
		var participant_seconds: Dictionary = state["participant_seconds"]
		if not participant_seconds.has(active_team):
			participant_seconds[active_team] = {}
		for peer_id in players.keys():
			if str(players[peer_id]) != active_team:
				continue
			var account_id := int(state["account_by_peer"].get(int(peer_id), 0))
			if account_id > 0:
				participant_seconds[active_team][account_id] = float(participant_seconds[active_team].get(account_id, 0.0)) + delta
		state["participant_seconds"] = participant_seconds
		if str(state["progress_team"]).is_empty():
			state["progress_team"] = active_team
			state["participants"] = {}
			state["participant_seconds"] = {}
			var active_participants: Dictionary = {}
			for peer_id in players.keys():
				if str(players[peer_id]) == active_team:
					var account_id := int(state["account_by_peer"].get(int(peer_id), 0))
					if account_id > 0:
						active_participants[account_id] = true
			var participant_map: Dictionary = state["participants"]
			participant_map[active_team] = active_participants
			state["participants"] = participant_map
		if str(state["progress_team"]) != active_team:
			_apply_decay(zone_id, state, delta)
			if float(state["progress"]) <= 0.0:
				state["progress_team"] = active_team
				state["capture_accumulator"] = 0.0
				var takeover_participants: Dictionary = {}
				for peer_id in players.keys():
					if str(players[peer_id]) == active_team:
						var account_id := int(state["account_by_peer"].get(int(peer_id), 0))
						if account_id > 0:
							takeover_participants[account_id] = true
				state["participants"] = {active_team: takeover_participants}
				state["participant_seconds"] = {}
			return
		if str(state["owner_team"]) == active_team and float(state["progress"]) >= 100.0:
			return
		var previous_progress := float(state["progress"])
		var config: Dictionary = state["config"]
		var interval := maxf(float(config.get("interval", 1.0)), 0.1)
		var rate_multiplier := _capture_rate_multiplier(state, active_team, config)
		state["capture_accumulator"] = float(state["capture_accumulator"]) + delta
		while float(state["capture_accumulator"]) >= interval and float(state["progress"]) < 100.0:
			state["capture_accumulator"] = float(state["capture_accumulator"]) - interval
			state["progress"] = minf(100.0, float(state["progress"]) + CAPTURE_RATE_PERCENT * rate_multiplier)
			if float(state["progress"]) >= 100.0:
				_complete_capture(zone_id, active_team, state)
				break
		state["decay_accumulator"] = 0.0
		if not is_equal_approx(previous_progress, float(state["progress"])):
			_publish_capture_state(zone_id, state)
		return
	if not str(state["owner_team"]).is_empty() and float(state["progress"]) >= 100.0:
		return
	if float(state["progress"]) > 0.0:
		_apply_decay(zone_id, state, delta)
	else:
		state["progress_team"] = ""
		state["capture_accumulator"] = 0.0
		state["participants"] = {}
		state["participant_seconds"] = {}


func _capture_rate_multiplier(state: Dictionary, team_key: String, config: Dictionary) -> float:
	var required := int(config.get("bonus_streets", 3))
	var controls: Dictionary = state["street_control"]
	var team_controls: Dictionary = controls.get(team_key, {})
	var controlled_count := team_controls.size()
	if required > 0 and controlled_count >= required:
		return maxf(float(config.get("bonus_rate", 1.0)), 1.0)
	return 1.0


func _apply_decay(zone_id: String, state: Dictionary, delta: float) -> void:
	var previous_progress := float(state["progress"])
	state["decay_accumulator"] = float(state["decay_accumulator"]) + delta
	while float(state["decay_accumulator"]) >= DECAY_INTERVAL_SECONDS and float(state["progress"]) > 0.0:
		state["decay_accumulator"] = float(state["decay_accumulator"]) - DECAY_INTERVAL_SECONDS
		state["progress"] = maxf(0.0, float(state["progress"]) - DECAY_PERCENT)
	if float(state["progress"]) <= 0.0:
		state["progress"] = 0.0
		state["progress_team"] = ""
		state["capture_accumulator"] = 0.0
	if not is_equal_approx(previous_progress, float(state["progress"])):
		_publish_capture_state(zone_id, state)


func _publish_capture_state(zone_id: String, state: Dictionary) -> void:
	var progress := float(state["progress"])
	var team_key := str(state["progress_team"])
	var contested := bool(state["contested"])
	capture_progress_changed.emit(zone_id, progress, team_key, contested)
	if multiplayer.multiplayer_peer != null and multiplayer.is_server():
		var owner_team := str(state["owner_team"])
		var owner_metadata: Dictionary = state["team_metadata"].get(owner_team, {})
		_receive_capture_state.rpc(zone_id, progress, team_key, contested, owner_team, owner_metadata)


@rpc("authority", "call_remote", "unreliable")
func _receive_capture_state(zone_id: String, progress: float, team_key: String,
		contested: bool, owner_team: String, owner_metadata: Dictionary) -> void:
	if _is_authority() or not _zones.has(zone_id):
		return
	var state: Dictionary = _zones[zone_id]
	var was_contested := bool(state["contested"])
	state["progress"] = clampf(progress, 0.0, 100.0)
	state["progress_team"] = team_key
	state["contested"] = contested
	state["owner_team"] = owner_team
	if not owner_team.is_empty():
		state["team_metadata"][owner_team] = owner_metadata.duplicate(true)
	if was_contested != contested:
		capture_contested.emit(zone_id, contested, [team_key] if not team_key.is_empty() else [])
	capture_progress_changed.emit(zone_id, float(state["progress"]), team_key, contested)


func _complete_capture(zone_id: String, team_key: String, state: Dictionary) -> void:
	state["progress"] = 100.0
	state["progress_team"] = team_key
	if str(state.get("last_capture_event_id", "")) != "":
		if str(state["owner_team"]) == team_key and float(state["progress"]) >= 100.0:
			return
	state["owner_team"] = team_key
	state["capture_accumulator"] = 0.0
	state["capture_sequence"] = int(state.get("capture_sequence", 0)) + 1
	var capture_nonce := Crypto.new().generate_random_bytes(16).hex_encode()
	var capture_event_id := "%s:%d:%s" % [zone_id, int(state["capture_sequence"]), capture_nonce]
	state["last_capture_event_id"] = capture_event_id
	var reward: Dictionary = (state["reward"] as Dictionary).duplicate(true)
	var owner_kind := "gang" if team_key.begins_with("gang:") else "government"
	var participant_ids: Array = []
	var participant_seconds: Dictionary = state["participant_seconds"].get(team_key, {})
	for account_id in participant_seconds.keys():
		if float(participant_seconds[account_id]) >= MIN_CAPTURE_PARTICIPATION_SECONDS:
			participant_ids.append(int(account_id))
	participant_ids.sort()
	if owner_kind == "government":
		capture_reward_distribution_requested.emit(zone_id, team_key, owner_kind, participant_ids, capture_event_id, reward)
	elif owner_kind == "gang":
		capture_reward_distribution_requested.emit(zone_id, team_key, owner_kind, [], capture_event_id, reward)
	# The trusted dedicated server forwards the completion event; the backend revalidates it.
	if multiplayer.multiplayer_peer != null and multiplayer.is_server() and is_instance_valid(ApiClient):
		var gang_id := int(state["team_metadata"].get(team_key, {}).get("gang_id", team_key.trim_prefix("gang:"))) if owner_kind == "gang" else 0
		var reward_error: Error = ApiClient.v65_server_capture_complete(zone_id, owner_kind, team_key, gang_id, participant_ids, capture_event_id)
		if reward_error != OK:
			push_warning("[CaptureControlService] Capture reward event could not be sent: " + error_string(reward_error))
	var presentation := get_owner_presentation(zone_id)
	capture_owner_presentation_changed.emit(
		zone_id, owner_kind, str(presentation.get("public_label", "")),
		str(presentation.get("faction_id", "")), str(presentation.get("gang_id", "")),
		str(presentation.get("gang_name", "")), str(presentation.get("gang_tag", "")),
		str(presentation.get("gang_color", "")), str(presentation.get("gang_logo", "")))
	reward_requested.emit(team_key, zone_id, reward)
	capture_completed.emit(zone_id, team_key, reward)
	var owner_metadata: Dictionary = state["team_metadata"].get(team_key, {})
	if multiplayer.multiplayer_peer != null and multiplayer.is_server():
		_receive_capture_complete.rpc(zone_id, team_key, reward, owner_metadata)
	global_announcement_requested.emit(
		"تمت السيطرة على %s بواسطة %s" % [str(state["config"].get("name", zone_id)), str(presentation.get("public_label", "تحت سيطرة الدولة"))],
		{"zone_id": zone_id, "team_key": team_key, "owner": presentation})
	_emit_reward_perks(team_key, zone_id, reward)


@rpc("authority", "call_remote", "reliable")
func _receive_capture_complete(zone_id: String, team_key: String, reward: Dictionary, owner_metadata: Dictionary) -> void:
	if _is_authority():
		return
	if _zones.has(zone_id):
		var state: Dictionary = _zones[zone_id]
		state["progress"] = 100.0
		state["progress_team"] = team_key
		state["owner_team"] = team_key
		state["team_metadata"][team_key] = owner_metadata.duplicate(true)
		state["contested"] = false
		capture_progress_changed.emit(zone_id, 100.0, team_key, false)
		var presentation := get_owner_presentation(zone_id)
		capture_owner_presentation_changed.emit(
			zone_id, str(presentation.get("owner_kind", "")), str(presentation.get("public_label", "")),
			str(presentation.get("faction_id", "")), str(presentation.get("gang_id", "")),
			str(presentation.get("gang_name", "")), str(presentation.get("gang_tag", "")),
			str(presentation.get("gang_color", "")), str(presentation.get("gang_logo", "")))
		global_announcement_requested.emit(
			"تمت السيطرة على %s بواسطة %s" % [zone_id, str(presentation.get("public_label", "تحت سيطرة الدولة"))],
			{"zone_id": zone_id, "team_key": team_key, "owner": presentation})
	capture_completed.emit(zone_id, team_key, reward.duplicate(true))


func _emit_reward_perks(team_key: String, zone_id: String, reward: Dictionary) -> void:
	if int(reward.get("shop_seconds", 0)) > 0:
		grant_timed_perk(team_key, "special_shop:" + zone_id, int(reward["shop_seconds"]))
		perk_unlocked.emit(team_key, "special_shop:" + zone_id, int(reward["shop_seconds"]), 1.0)
	if int(reward.get("trade_seconds", 0)) > 0:
		grant_timed_perk(team_key, "special_trade:" + zone_id, int(reward["trade_seconds"]))
		perk_unlocked.emit(team_key, "special_trade:" + zone_id, int(reward["trade_seconds"]), 1.0)
	if int(reward.get("mission_seconds", 0)) > 0:
		grant_timed_perk(team_key, "special_missions:" + zone_id, int(reward["mission_seconds"]))
		perk_unlocked.emit(team_key, "special_missions:" + zone_id, int(reward["mission_seconds"]), 1.0)
	if int(reward.get("shop_discount_percent", 0)) > 0:
		grant_timed_perk(team_key, "weapon_shop_discount", int(reward.get("shop_seconds", 0)))
		perk_unlocked.emit(team_key, "weapon_shop_discount", int(reward.get("shop_seconds", 0)), float(reward["shop_discount_percent"]))
	if int(reward.get("buff_seconds", 0)) > 0:
		if reward.has("buff_percent"):
			grant_timed_perk(team_key, str(reward.get("buff_id", "capture_buff")), int(reward["buff_seconds"]))
			perk_unlocked.emit(team_key, str(reward.get("buff_id", "capture_buff")), int(reward["buff_seconds"]), float(reward["buff_percent"]))
		if reward.has("movement_percent"):
			grant_timed_perk(team_key, "movement_speed", int(reward["buff_seconds"]))
			perk_unlocked.emit(team_key, "movement_speed", int(reward["buff_seconds"]), float(reward["movement_percent"]))


func register_supply_crate(crate_id: String, crate_node: Node3D, respawn_seconds: float = 300.0) -> void:
	if crate_id.is_empty() or crate_node == null:
		return
	_supply_crates[crate_id] = {
		"node": crate_node,
		"available": true,
		"remaining": 0.0,
		"respawn_seconds": maxf(respawn_seconds, 1.0)
	}


func request_supply_crate_claim(crate_id: String, player_id: int, authenticated: bool) -> bool:
	if not _is_authority() or player_id <= 0 or not authenticated or not _supply_crates.has(crate_id):
		return false
	var crate: Dictionary = _supply_crates[crate_id]
	if not bool(crate["available"]):
		return false
	crate["available"] = false
	crate["remaining"] = float(crate["respawn_seconds"])
	var node := crate["node"] as Node3D
	if is_instance_valid(node):
		node.visible = false
	supply_crate_state_changed.emit(crate_id, false)
	return true


func _step_supply_crates(delta: float) -> void:
	for crate_id in _supply_crates.keys():
		var crate: Dictionary = _supply_crates[crate_id]
		if bool(crate["available"]):
			continue
		crate["remaining"] = maxf(0.0, float(crate["remaining"]) - delta)
		if float(crate["remaining"]) <= 0.0:
			crate["available"] = true
			var node := crate["node"] as Node3D
			if is_instance_valid(node):
				node.visible = true
			supply_crate_state_changed.emit(str(crate_id), true)


func is_perk_active(team_key: String, perk_id: String) -> bool:
	var key := team_key + "|" + perk_id
	if not _active_perks.has(key):
		return false
	return float(_active_perks[key]) > Time.get_unix_time_from_system()


func grant_timed_perk(team_key: String, perk_id: String, duration_seconds: int) -> void:
	if not _is_authority() or team_key.is_empty() or perk_id.is_empty() or duration_seconds <= 0:
		return
	_active_perks[team_key + "|" + perk_id] = Time.get_unix_time_from_system() + duration_seconds
