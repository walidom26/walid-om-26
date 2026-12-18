extends SceneTree

var _failures: Array[String] = []
var _checks := 0


func _initialize() -> void:
    call_deferred("_run")


func _run() -> void:
    var packed := load("res://scenes/main.tscn") as PackedScene
    if packed == null:
        _fail("تعذر تحميل المشهد الرئيسي")
        _finish()
        return

    var game := packed.instantiate()
    root.add_child(game)
    await process_frame
    await physics_frame
    await process_frame

    var local_player := game.get_node_or_null("LocalPlayer") as CharacterBody3D
    _check(local_player != null, "إنشاء لاعب محلي صالح للكاميرا")
    if local_player != null:
        var camera_pivot := local_player.get_node_or_null("CameraPivot") as Node3D
        var camera_arm := camera_pivot.get_node_or_null("CameraSpringArm") as SpringArm3D if camera_pivot != null else null
        var follow_camera := camera_arm.get_node_or_null("FollowCamera") as Camera3D if camera_arm != null else null
        _check(camera_arm != null and follow_camera != null,
            "كاميرا اللاعب مثبتة على ذراع تتبع قابل للاصطدام")
        if camera_arm != null:
            _check((camera_arm.collision_mask & 1) != 0 and camera_arm.shape is SphereShape3D,
                "ذراع الكاميرا يفحص اصطدام الجدران والأجسام بهامش آمن")
            _check(camera_arm.spring_length >= 4.0 and camera_arm.spring_length <= 11.0,
                "مسافة الكاميرا محصورة ضمن مجال تكبير مناسب للهاتف")
            var camera_wall := StaticBody3D.new()
            camera_wall.name = "CameraCollisionRegressionWall"
            var wall_shape := CollisionShape3D.new()
            var wall_box := BoxShape3D.new()
            wall_box.size = Vector3(4.0, 4.0, 0.5)
            wall_shape.shape = wall_box
            camera_wall.add_child(wall_shape)
            root.add_child(camera_wall)
            camera_wall.global_position = local_player.global_position + Vector3(0.0, 2.7, 3.0)
            await physics_frame
            await physics_frame
            _check(camera_arm.get_hit_length() < camera_arm.spring_length - 0.5,
                "ذراع الكاميرا يتوقف فعلياً أمام جدار بدلاً من اختراقه")
            camera_wall.queue_free()
            await physics_frame

    var expansion := game.get_node_or_null("WorldExpansion")
    if expansion == null:
        _fail("طبقة WorldExpansion غير موجودة في المشهد")
        _finish()
        return

    var summary: Dictionary = expansion.call("get_world_summary")
    _check(str(summary.get("world_mode", "")) == "single_continuous_city",
        "تشغيل خريطة واحدة متصلة بدلاً من خرائط القطاعات")
    _check(int(summary.get("neighborhoods", 0)) == 25,
        "إنشاء 25 حياً داخل شبكة حضرية واحدة")
    var onestate_points := get_nodes_in_group("onestate_capture_points")
    var onestate_point_ids := {}
    var expected_capture_radii := {"mountain":45.0,"city":37.5,"port":50.0}
    var capture_zones_have_correct_geometry := true
    for point in onestate_points:
        var zone_id := str(point.get_meta("capture_zone_id", ""))
        var point_id := str(point.get_meta("control_point_id", ""))
        onestate_point_ids[zone_id] = true
        _check(point.is_in_group("public_capture_points")
            and not point.is_in_group("gang_territory")
            and not point.is_in_group("capture_territory")
            and str(point.get_meta("capture_system", "")) == "public_faction_capture"
            and str(point.get_meta("territory_system", "")) == "independent_from_gang_territories"
            and bool(point.get_meta("fixed_world_location", false))
            and bool(point.get_meta("open_to_all_eligible_factions", false)),
            "نقطة %s عامة وثابتة ومستقلة تماماً عن مناطق نفوذ العصابات" % zone_id)
        var expected_radius := float(expected_capture_radii.get(zone_id, -1.0))
        var expected_intervals := {"mountain":2.0,"city":1.5,"port":1.0}
        var expected_cash := {"mountain":15000,"city":10000,"port":20000}
        var expected_influence := {"mountain":5,"city":3,"port":7}
        var reward_config: Dictionary = point.get_meta("reward_config", {})
        var shape := point.get_node_or_null("CaptureCylinder") as CollisionShape3D
        var cylinder := shape.shape as CylinderShape3D if shape != null else null
        var boundary := point.get_node_or_null("CaptureCircleBoundary_" + zone_id)
        var ring_node := boundary.get_node_or_null("CaptureRadiusRing") as MeshInstance3D if boundary != null else null
        var ring := ring_node.mesh as TorusMesh if ring_node != null else null
        if (expected_radius <= 0.0 or cylinder == null or ring == null
            or not is_equal_approx(cylinder.radius, expected_radius)
            or not is_equal_approx(ring.outer_radius, expected_radius)
            or str(point.get_meta("capture_mode", "")) != "server_authoritative_faction_control"
            or str(point.get_meta("combat_policy", "")) != "pvp_when_contested"
            or str(point.get_meta("combat_state_authority", "")) != "server_required"
            or not point.monitoring):
            capture_zones_have_correct_geometry = false
        _check(is_equal_approx(float(point.get_meta("capture_diameter_m", 0.0)), expected_radius * 2.0),
            "قطر دائرة %s مضبوط بالمتر" % zone_id)
        _check(is_equal_approx(float(point.get_meta("capture_interval_seconds", 0.0)), float(expected_intervals.get(zone_id, -1.0)))
            and int(reward_config.get("cash", 0)) == int(expected_cash.get(zone_id, -1))
            and int(reward_config.get("influence", 0)) == int(expected_influence.get(zone_id, -1)),
            "سرعة الاستيلاء ومكافأة المال والنفوذ صحيحة لمنطقة %s" % zone_id)
        if zone_id == "mountain":
            _check(int(reward_config.get("buff_percent", 0)) == 10
                and int(reward_config.get("buff_seconds", 0)) == 1200,
                "مكافأة الجبل تتضمن زيادة قوة 10% لمدة 20 دقيقة")
        elif zone_id == "city":
            _check(int(reward_config.get("shop_discount_percent", 0)) == 10
                and int(reward_config.get("shop_seconds", 0)) == 3600
                and int(reward_config.get("mission_seconds", 0)) == 1800,
                "مكافأة المدينة تتضمن خصم متجر ومهمات خاصة بالمدد المطلوبة")
        elif zone_id == "port":
            _check(int(reward_config.get("trade_seconds", 0)) == 3600
                and int(reward_config.get("movement_percent", 0)) == 15
                and int(reward_config.get("buff_seconds", 0)) == 1200,
                "مكافأة الميناء تتضمن تجارة خاصة وسرعة حركة 15%")
    _check(onestate_points.size() == 3 and onestate_point_ids.size() == 3
        and onestate_point_ids.has("mountain") and onestate_point_ids.has("city") and onestate_point_ids.has("port"),
        "ثلاث ساحات استيلاء مستقلة: الجبل والمدينة والميناء")
    _check(capture_zones_have_correct_geometry,
        "دوائر الاستيلاء الثلاث لها حدود Torus وتصادم أسطواني مطابق للشعاع الدقيق")
    var mountain_cover := get_nodes_in_group("wise_city_capture_mountain_cover")
    var mountain_primary := 0
    var mountain_secondary := 0
    for cover in mountain_cover:
        if str(cover.get_meta("cover_class", "")) == "primary":
            mountain_primary += 1
        elif str(cover.get_meta("cover_class", "")) == "secondary":
            mountain_secondary += 1
    _check(mountain_primary == 8 and mountain_secondary == 12,
        "تغطية الجبل: 8 صخور رئيسية و12 صخرة ثانوية")
    _check(get_nodes_in_group("wise_city_capture_mountain_terrain").size() == 1
        and get_nodes_in_group("wise_city_capture_supply_crates").size() == 1,
        "تضاريس الجبل وصندوق الذخيرة ذي إعادة الظهور مسجلان")
    var mountain_hills := get_nodes_in_group("wise_city_capture_mountain_terrain")
    _check(mountain_hills.size() == 1 and is_equal_approx(float(mountain_hills[0].get_meta("height_m", 0.0)), 45.0),
        "ارتفاع جبل الاستيلاء مضبوط على 45 متراً ضمن المجال المطلوب")
    var ascent_routes := get_nodes_in_group("wise_city_capture_mountain_routes")
    var route_names := {}
    for route_step in ascent_routes:
        route_names[str(route_step.get_meta("ascent_route", ""))] = true
    _check(ascent_routes.size() == 30 and route_names.size() == 3,
        "الجبل يضم ثلاثة مسارات صعود منفصلة بعشر درجات لكل مسار")
    _check(get_nodes_in_group("wise_city_capture_watchtowers").size() == 1
        and get_nodes_in_group("wise_city_capture_abandoned_tents").size() == 1
        and get_nodes_in_group("wise_city_capture_sniper_spots").size() == 1,
        "برج مراقبة خشبي وخيمة مهجورة ونقطة قنص مرتفعة")
    _check(get_nodes_in_group("wise_city_capture_climbable_buildings").size() == 3
        and get_nodes_in_group("wise_city_capture_wrecked_vehicles").size() == 8,
        "المدينة تضم ثلاثة مبانٍ قابلة للصعود وثماني مركبات محطمة")
    var wreck_visual_count := 0
    var wreck_collision_valid := true
    for wreck in get_nodes_in_group("wise_city_capture_wrecked_vehicles"):
        if wreck.get_node_or_null("VehicleVisual") != null:
            wreck_visual_count += 1
        var wreck_shape := wreck.get_node_or_null("VehicleCollision") as CollisionShape3D
        if wreck_shape == null or not (wreck_shape.shape is BoxShape3D):
            wreck_collision_valid = false
    _check(wreck_visual_count >= 6 and wreck_collision_valid,
        "معظم سيارات الحطام تستخدم موديلات GLB الأصلية مع تصادم مركبات فعلي")
    _check(get_nodes_in_group("wise_city_capture_city_cover").size() == 26,
        "المدينة تضم 26 نقطة تغطية موزعة بين السيارات والحواجز والعناصر الثانوية")
    _check(get_nodes_in_group("wise_city_capture_control_streets").size() == 3,
        "ثلاثة شوارع رئيسية قابلة لتسجيل السيطرة عليها في المدينة")
    _check(get_nodes_in_group("wise_city_capture_city_barriers").size() == 6,
        "المدينة تضم ستة حواجز طرق ذات تصادم فعلي")
    _check(get_nodes_in_group("wise_city_capture_port_containers").size() == 45
        and get_nodes_in_group("wise_city_capture_control_lanes").size() == 3
        and get_nodes_in_group("wise_city_capture_heavy_trucks").size() == 2,
        "الميناء يضم 45 حاوية وثلاثة ممرات سيطرة وشاحنتين")
    _check(get_nodes_in_group("wise_city_capture_port_cranes").size() == 1
        and is_equal_approx(float(get_nodes_in_group("wise_city_capture_port_cranes")[0].get_meta("height_m", 0.0)), 20.0),
        "رافعة الميناء بارتفاع 20 متراً")
    _check(get_nodes_in_group("wise_city_capture_taverns").size() == 1
        and get_nodes_in_group("wise_city_capture_narrow_alleys").size() == 1,
        "حانة وزقاق خلفي ضيق داخل ساحة استيلاء المدينة")
    _check(get_nodes_in_group("wise_city_capture_cover").size() == 91,
        "إجمالي التغطية المادية: 20 جبلاً و26 مدينة و45 حاوية ميناء")
    _check(int(summary.get("capture_zone_boundaries", 0)) == 3,
        "كل منطقة استيلاء لها حد دائري مرئي مستقل")

    var capture_service := root.get_node_or_null("CaptureControlService")
    _check(capture_service != null, "خدمة الاستيلاء الخادمية مسجلة كـ Autoload")
    if capture_service != null:
        _check(capture_service.has_method("bind_zone_area"),
            "مناطق الاستيلاء مربوطة بأحداث دخول وخروج اللاعبين على الخادم")
        var mountain_area: Area3D = null
        for point in onestate_points:
            if str(point.get_meta("capture_zone_id", "")) == "mountain":
                mountain_area = point as Area3D
        if mountain_area != null:
            var capture_probe := CharacterBody3D.new()
            capture_probe.name = "CaptureAuthenticatedPlayerProbe"
            capture_probe.collision_layer = 1
            capture_probe.collision_mask = 1
            capture_probe.set_meta("peer_id", 9501)
            capture_probe.set_meta("faction_id", "gang")
            capture_probe.set_meta("gang_id", "probe_team")
            capture_probe.set_meta("authenticated", true)
            var probe_shape := CollisionShape3D.new()
            var probe_sphere := SphereShape3D.new()
            probe_sphere.radius = 0.6
            probe_shape.shape = probe_sphere
            capture_probe.add_child(probe_shape)
            root.add_child(capture_probe)
            capture_probe.global_position = mountain_area.global_position
            await physics_frame
            var probe_state: Dictionary = capture_service.call("get_zone_state", "mountain")
            _check(int(probe_state.get("present_players", 0)) == 1,
                "دخول جسم لاعب موثّق يضيفه تلقائياً إلى فريق الاستيلاء")
            capture_probe.queue_free()
            await physics_frame
            probe_state = capture_service.call("get_zone_state", "mountain")
            _check(int(probe_state.get("present_players", 1)) == 0,
                "خروج جسم اللاعب يزيله من قائمة المتواجدين تلقائياً")
        _check(capture_service.call("player_enter_zone", "mountain", 9101, "gang", "test_alpha", true),
            "السماح لفريق موثّق بدخول منطق الاستيلاء")
        capture_service.call("_process", 2.0)
        var mountain_state: Dictionary = capture_service.call("get_zone_state", "mountain")
        _check(float(mountain_state.get("progress", 0.0)) >= 1.0
            and str(mountain_state.get("progress_team", "")) == "gang:test_alpha",
            "شريط الجبل يتقدم 1% كل ثانيتين")
        var before_contest := float(mountain_state.get("progress", 0.0))
        capture_service.call("player_enter_zone", "mountain", 9102, "gang", "test_beta", true)
        capture_service.call("_process", 2.0)
        mountain_state = capture_service.call("get_zone_state", "mountain")
        _check(bool(mountain_state.get("contested", false))
            and is_equal_approx(float(mountain_state.get("progress", 0.0)), before_contest),
            "دخول فريق منافس يوقف التقدم ويفعّل حالة القتال المتنازع")
        capture_service.call("player_exit_zone", "mountain", 9102)
        capture_service.call("player_exit_zone", "mountain", 9101)
        capture_service.call("_process", 3.0)
        mountain_state = capture_service.call("get_zone_state", "mountain")
        _check(float(mountain_state.get("progress", 100.0)) < before_contest,
            "خروج الفريق المسيطر يخفض الشريط 1% كل ثلاث ثوانٍ")

        capture_service.call("set_street_control", "city", "gang:test_city", "city_street_01", true)
        capture_service.call("set_street_control", "city", "gang:test_city", "city_street_02", true)
        capture_service.call("set_street_control", "city", "gang:test_city", "city_street_03", true)
        _check(not capture_service.call("set_street_control", "city", "gang:test_city", "port_lane_01", true),
            "رفض احتساب ممر الميناء ضمن شوارع استيلاء المدينة")
        _check(not capture_service.call("set_street_control", "city", "gang:test_city", "fake_street", true),
            "رفض معرّفات الشوارع غير الموجودة في الخريطة")
        capture_service.call("player_enter_zone", "city", 9201, "gang", "test_city", true)
        capture_service.call("_process", 1.5)
        var city_state: Dictionary = capture_service.call("get_zone_state", "city")
        _check(is_equal_approx(float(city_state.get("progress", 0.0)), 1.2),
            "السيطرة على ثلاثة شوارع ترفع سرعة المدينة 20%")
        capture_service.call("player_exit_zone", "city", 9201)

        capture_service.call("set_street_control", "port", "gang:test_port", "port_lane_01", true)
        capture_service.call("set_street_control", "port", "gang:test_port", "port_lane_02", true)
        capture_service.call("set_street_control", "port", "gang:test_port", "port_lane_03", true)
        capture_service.call("player_enter_zone", "port", 9301, "gang", "test_port", true)
        capture_service.call("_process", 1.0)
        var port_state: Dictionary = capture_service.call("get_zone_state", "port")
        _check(is_equal_approx(float(port_state.get("progress", 0.0)), 1.3),
            "السيطرة على ثلاثة ممرات ترفع سرعة الميناء 30%")
        for capture_tick in range(80):
            capture_service.call("_process", 1.0)
        port_state = capture_service.call("get_zone_state", "port")
        _check(str(port_state.get("owner_team", "")) == "gang:test_port"
            and capture_service.call("is_perk_active", "gang:test_port", "special_trade:port"),
            "إكمال الاستيلاء يثبت ملكية الفريق ويفتح التجارة الخاصة لمدة ساعة")
        capture_service.call("player_exit_zone", "port", 9301)

        var supply_crates := get_nodes_in_group("wise_city_capture_supply_crates")
        if supply_crates.size() == 1:
            var crate_id := str(supply_crates[0].get_meta("crate_id", ""))
            _check(capture_service.call("request_supply_crate_claim", crate_id, 9401, true),
                "صندوق الذخيرة يُحجز مرة واحدة بطلب خادمي موثّق")
            capture_service.call("_process", 300.0)
            _check(bool(supply_crates[0].visible),
                "صندوق الذخيرة يعود بعد 300 ثانية")

    var capture_points_clear_of_gang_hqs := true
    for point in onestate_points:
        for hq in get_nodes_in_group("gang_headquarters"):
            if point.global_position.distance_to(hq.global_position) < 200.0:
                capture_points_clear_of_gang_hqs = false
    _check(capture_points_clear_of_gang_hqs,
        "نقاط الاستيلاء الثلاث لا تتداخل مع مقرات العصابات")

    var gang_territories_for_separation := get_nodes_in_group("gang_territory")
    var control_points_are_separate := true
    for point in onestate_points:
        if point.is_in_group("gang_territory") or point.is_in_group("capture_territory"):
            control_points_are_separate = false
    for territory in gang_territories_for_separation:
        if territory.is_in_group("onestate_capture_points"):
            control_points_are_separate = false
    _check(gang_territories_for_separation.size() == 3 and control_points_are_separate,
        "مناطق العصابات تبقى منفصلة تماماً عن نقاط الاستيلاء الثلاث")

    var mainland: Vector2 = summary.get("mainland_size_m", Vector2.ZERO)
    _check(is_equal_approx(mainland.x, 6800.0) and is_equal_approx(mainland.y, 7000.0),
        "مساحة البر الرئيسي 6.8 × 7 كم مع سواحل مائية منفصلة")
    _check(is_equal_approx(float(summary.get("world_east_west_span_m", 0.0)), 9000.0),
        "امتداد العالم شرقاً وغرباً 9 كم")
    _check(is_equal_approx(float(summary.get("world_bounds_area_km2", 0.0)), 76.5),
        "مساحة حدود العالم 76.5 كم²")
    _check(int(summary.get("sidewalk_segments", 0)) >= 1000,
        "أرصفة حضرية متصلة مع شرائط حواف حجرية على الشوارع الرئيسية (%d مقطعاً)" % int(summary.get("sidewalk_segments", 0)))

    _check(int(summary.get("coastal_terrain_patches", 0)) == 6
        and int(summary.get("coastal_terrain_collisions", 0)) == 6
        and int(summary.get("coastal_terrain_triangles", 0)) >= 2000,
        "ستة قطاعات تضاريس ساحلية منحوتة مع تصادم فعلي ومثلثات ثلاثية الأبعاد")
    var coastal_terrain := get_nodes_in_group("wise_city_coastal_terrain")
    var coastal_collision := get_nodes_in_group("wise_city_coastal_terrain_collision")
    _check(coastal_terrain.size() == 6 and coastal_collision.size() == 6,
        "كل تضاريس ساحلية مرئية لها جسم تصادم مستقل")

    var mountain_towers := get_nodes_in_group("wise_city_mountain_watchtowers")
    var mountain_targets := get_nodes_in_group("wise_city_military_training_targets")
    var mountain_ranges := get_nodes_in_group("wise_city_military_training_range")
    _check(mountain_towers.size() == 4 and int(summary.get("mountain_watchtowers", 0)) == 4,
        "أربعة أبراج مراقبة عسكرية مرتفعة ومصنفة ضمن منشآت الجبال (%d)" % mountain_towers.size())
    _check(mountain_targets.size() == 3 and int(summary.get("mountain_training_targets", 0)) == 3,
        "ثلاثة أهداف تدريبية مستقلة مع تصادم فعلي (%d)" % mountain_targets.size())
    _check(mountain_ranges.size() == 1 and str(mountain_ranges[0].get_meta("faction_access", "")) == "Army",
        "ميدان تدريب جبلي مستقل ومقيد لفصيل الجيش")
    var mountain_road_length := 0.0
    for route in summary.get("roads", []):
        if str(route.get("name", "")) == "طريق القاعدة العسكرية الجبلي":
            mountain_road_length += float(route.get("length", 0.0))
    _check(mountain_road_length > 1000.0 and int(summary.get("mountain_road_guardrail_segments", 0)) >= 10,
        "طريق عسكري جبلي متعرج يتجاوز كيلومتراً مع حواجز جانبية مزدوجة")
    _check(int(summary.get("mountain_road_guardrail_posts", 0)) >= 40,
        "دعامات معدنية متكررة لحواجز طريق القاعدة العسكرية")

    var traffic_junctions := get_nodes_in_group("wise_city_traffic_signal_junctions")
    var traffic_heads := get_nodes_in_group("wise_city_traffic_signal_heads")
    var traffic_signs := get_nodes_in_group("wise_city_traffic_direction_signs")
    _check(traffic_junctions.size() == 9 and int(summary.get("traffic_signal_junctions", 0)) == 9,
        "تجهيز التقاطعات التسعة المركزية بمنظومة إشارات مرورية")
    _check(traffic_heads.size() == 36 and int(summary.get("traffic_signal_heads", 0)) == 36,
        "36 رأس إشارة مرورية موزعة على زوايا التقاطعات")
    var traffic_phase_contract_valid := true
    for junction in traffic_junctions:
        var phases: Array = junction.get_meta("phase_order", [])
        var durations: Array = junction.get_meta("phase_durations_seconds", [])
        if phases.size() != 6 or durations.size() != 6 or str(junction.get_meta("control_mode", "")) != "server_authoritative_cycle":
            traffic_phase_contract_valid = false
    _check(traffic_phase_contract_valid,
        "كل تقاطع يحمل مخطط دورة إشارة سداسي المراحل جاهزاً للتحكم السلطوي من الخادم")
    _check(traffic_signs.size() == 18 and int(summary.get("traffic_direction_signs", 0)) == 18,
        "18 لوحة توجيه طريق مع وجهات عربية ظاهرة (%d)" % traffic_signs.size())
    var traffic_sign_labels_valid := true
    for direction_sign in traffic_signs:
        if not bool(direction_sign.get_meta("has_arabic_destination_label", false)):
            traffic_sign_labels_valid = false
    _check(traffic_sign_labels_valid,
        "لوحات التوجيه مرتبطة بعناوين وجهات عربية وليس زخرفة فارغة")

    var stop_line_junctions := get_nodes_in_group("wise_city_traffic_stop_line_junctions")
    var stop_line_contract_valid := stop_line_junctions.size() == 9
        and int(summary.get("traffic_stop_line_junctions", 0)) == 9
    for stop_junction in stop_line_junctions:
        if int(stop_junction.get_meta("approach_count", 0)) != 4:
            stop_line_contract_valid = false
        if str(stop_junction.get_meta("marking_style", "")) != "high_visibility_solid_stop_bar":
            stop_line_contract_valid = false
    var reflective_studs := expansion.get_node_or_null("TrafficStopLineReflectiveStuds") as MultiMeshInstance3D
    var reflective_studs_valid := reflective_studs != null
        and reflective_studs.multimesh != null
        and reflective_studs.multimesh.instance_count == 288
    var stop_bar_visual := expansion.get_node_or_null("TrafficStopBars") as MeshInstance3D
    var stop_bar_mesh_valid := stop_bar_visual != null and stop_bar_visual.mesh != null
        and stop_bar_visual.mesh.get_surface_count() == 1
    _check(stop_line_contract_valid and reflective_studs_valid and stop_bar_mesh_valid,
        "36 خط توقف مرئي فعلياً و288 عاكساً طريقياً مجمعة عند مداخل التقاطعات التسعة")

    var transit_stops := get_nodes_in_group("wise_city_transit_stops")
    _check(transit_stops.size() == 8 and int(summary.get("transit_stops", 0)) == 8,
        "ثماني محطات نقل حضرية موزعة على محاور المدينة (%d)" % transit_stops.size())
    var transit_routes := {}
    var transit_stop_assets_valid := true
    for transit_stop in transit_stops:
        var route_id := str(transit_stop.get_meta("route_id", ""))
        transit_routes[route_id] = true
        var route_board := transit_stop.get_node_or_null("TransitRouteBoard") as MeshInstance3D
        var route_label := transit_stop.get_node_or_null("TransitRouteBoardLabel") as Label3D
        if route_id.is_empty() or route_board == null or route_label == null:
            transit_stop_assets_valid = false
        if str(transit_stop.get_meta("asset_license", "")) != "CC0 1.0":
            transit_stop_assets_valid = false
        if not str(transit_stop.get_meta("asset_source", "")).ends_with("models/props/bus_shelter.glb"):
            transit_stop_assets_valid = false
        if not is_equal_approx(float(transit_stop.get_meta("road_offset_m", 0.0)), 11.55):
            transit_stop_assets_valid = false
    _check(transit_routes.size() == 2 and transit_stop_assets_valid
        and int(summary.get("transit_routes", 0)) == 2,
        "محطتا خطين حضريين بلوحات مسارات عربية وأصول مأوى مرخصة ومثبتة على الأرصفة")
    var public_realm_districts := get_nodes_in_group("wise_city_public_realm_districts")
    var district_furniture := get_nodes_in_group("wise_city_district_furniture")
    _check(public_realm_districts.size() == 5
        and int(summary.get("public_realm_districts", 0)) == 5,
        "خمسة فضاءات عامة موزعة بين الساحة المدنية والحي الطبي والشرطة والميناء والملاهي")
    var district_furniture_valid := district_furniture.size() == 20
        and int(summary.get("district_furniture", 0)) == 20
    var furnished_districts := {}
    for furniture in district_furniture:
        var district_id := str(furniture.get_meta("district_id", ""))
        furnished_districts[district_id] = true
        if str(furniture.get_meta("asset_license", "")) != "CC0 1.0":
            district_furniture_valid = false
        if not str(furniture.get_meta("asset_source", "")).contains("/models/props/"):
            district_furniture_valid = false
    _check(district_furniture_valid and furnished_districts.size() == 5,
        "20 قطعة أثاث حضري مرخصة موزعة على خمسة أحياء مع التحقق من مصدر كل أصل")

    var sidewalk_body := expansion.get_node_or_null("ConnectedPedestrianSidewalkNetwork") as StaticBody3D
    _check(sidewalk_body != null and int(summary.get("sidewalk_collision_triangles", 0)) >= 2000,
        "شبكة الأرصفة لها تصادم مشاة فعلي منفصل عن تصادم الطريق")

    var premium_world_detail := get_nodes_in_group("wise_city_polyhaven_world_detail")
    _check(premium_world_detail.size() >= 20,
        "تحميل 20 أصلاً بيئياً فاخراً على الأقل من مكتبة Poly Haven CC0 (%d)" % premium_world_detail.size())
    var premium_asset_sources := {}
    var premium_asset_provenance_valid := true
    for detail_asset in premium_world_detail:
        var source_path := str(detail_asset.get_meta("city_asset_source", ""))
        premium_asset_sources[source_path] = true
        if not source_path.begins_with("assets/models/external/polyhaven/"):
            premium_asset_provenance_valid = false
    _check(premium_asset_sources.size() >= 10 and premium_asset_provenance_valid,
        "تنوع الأصول البيئية الفاخرة والتحقق من مسارات مصدرها المرخص")

    var premium_crosswalks := get_nodes_in_group("wise_city_crosswalks")
    _check(premium_crosswalks.size() == 9,
        "تسعة تقاطعات مركزية مجهزة بمعابر مشاة واضحة (%d/9)" % premium_crosswalks.size())
    var crosswalk_stripes_valid := true
    for crossing in premium_crosswalks:
        if str(crossing.get_meta("crossing_style", "")) != "high_visibility_zebra" or int(crossing.get_meta("stripe_count", 0)) != 28 or not is_equal_approx(float(crossing.get_meta("stripe_span_m", 0.0)), 19.0):
            crosswalk_stripes_valid = false
    _check(crosswalk_stripes_valid,
        "كل تقاطع يضم 28 شريط عبور ومساحات انتقال حجرية عند زوايا التقاطعات")

    var tactile_studs := expansion.get_node_or_null("CrosswalkTactileWarningStuds") as MultiMeshInstance3D
    var safety_bollards := expansion.get_node_or_null("CrosswalkSafetyBollards") as MultiMeshInstance3D
    _check(tactile_studs != null and tactile_studs.multimesh != null
        and tactile_studs.multimesh.instance_count == 864
        and int(summary.get("crosswalk_tactile_studs", 0)) == 864,
        "864 نتوءاً ملموساً للتحذير الأرضي موزعة على بلاطات عبور المشاة")
    _check(safety_bollards != null and safety_bollards.multimesh != null
        and safety_bollards.multimesh.instance_count == 36
        and int(summary.get("crosswalk_safety_bollards", 0)) == 36,
        "36 حاجز حماية معدني عاكس عند زوايا المعابر بعيداً عن مسارات العبور")
    var bollard_collision := expansion.get_node_or_null("CrosswalkSafetyBollardCollision") as StaticBody3D
    _check(bollard_collision != null and bollard_collision.is_in_group("wise_city_crosswalk_safety_collision")
        and bollard_collision.get_child_count() == 36
        and int(summary.get("crosswalk_safety_collision_shapes", 0)) == 36,
        "أجسام تصادم فعلية للحواجز الستة والثلاثين لحماية المشاة والمركبات")

    _check(expansion.get_node_or_null("OpenOcean") != null,
        "وجود البحر المفتوح حول اليابسة والجزر")
    _check(expansion.get_node_or_null("ContinuousMetroMainland") != null,
        "وجود كتلة المدينة الرئيسية المتصلة")
    _check(expansion.get_node_or_null("EasternAirportIsland") != null,
        "وجود جزيرة المطار المنفصلة")
    _check(expansion.get_node_or_null("WesternPortReclaimedCoast") != null,
        "وجود منطقة الميناء المستصلحة على الساحل الغربي المقابل")
    _check(expansion.get_node_or_null("AmusementIsland") != null,
        "وجود جزيرة الملاهي المنفصلة عن البر الرئيسي")
    _check(expansion.get_node_or_null("RepublicanGuardIsland") != null,
        "وجود جزيرة مستقلة ومؤمنة للحرس الجمهوري")
    _check(is_equal_approx(float(summary.get("guard_island_water_gap_m", 0.0)), 275.0),
        "فاصل مائي 275 متراً بين البر الرئيسي وجزيرة الحرس الجمهوري")

    _check(expansion.get_node_or_null("WISEVehicleMarketPlaza") != null,
        "ساحة سوق سيارات مفتوحة قابلة لوصول المركبات")
    var city_entries := get_nodes_in_group("wise_city_entry_markers")
    _check(city_entries.size() >= 35,
        "شعارات دخول مضيئة موزعة على مداخل المباني القابلة للدخول (%d)" % city_entries.size())
    var amusement_theatre_entry_exists := false
    for entry_marker in city_entries:
        if str(entry_marker.get("zone_id")) == "CityEntry_amusement_theatre":
            amusement_theatre_entry_exists = true
    _check(amusement_theatre_entry_exists,
        "مسرح جزيرة الملاهي له شعار دخول مستقل")
    var parking_markers := get_nodes_in_group("wise_city_parking_markers")
    _check(parking_markers.size() >= 35,
        "مواقف شخصية متفرقة مرتبطة بشعارات إخراج المركبات (%d)" % parking_markers.size())
    var amusement_theatre_parking_exists := false
    var downtown_theatre_parking_exists := false
    for theatre_parking_marker in parking_markers:
        if str(theatre_parking_marker.get("zone_id")) == "Parking_theatre_front":
            amusement_theatre_parking_exists = true
        if str(theatre_parking_marker.get("zone_id")) == "Parking_downtown_theatre_front":
            downtown_theatre_parking_exists = true
    _check(amusement_theatre_parking_exists and downtown_theatre_parking_exists,
        "مواقف المسرح على جزيرة الملاهي والمسرح وسط المدينة موجودة")
    var city_parking_ids := {}
    for parking_marker in parking_markers:
        city_parking_ids[str(parking_marker.get("zone_id"))] = true
        _check(bool(parking_marker.get("parking_style")),
            "كل موقف يعرض إطار الموقف والشعار الدائري")
    _check(city_parking_ids.size() == parking_markers.size(),
        "معرّفات المواقف فريدة ولا توجد علامات مكررة")
    var faction_garage_markers := get_nodes_in_group("wise_city_faction_garage_markers")
    _check(faction_garage_markers.size() >= 4,
        "شعارات مرائب الشرطة والجيش والحرس والإسعاف")
    var market_logos := get_nodes_in_group("wise_city_market_showroom_markers")
    _check(market_logos.size() == 5,
        "خمسة شعارات مضيئة منفصلة لفئات سوق السيارات")
    var market_logo_positions_clear := true
    for market_logo in market_logos:
        if not is_equal_approx(market_logo.global_position.z, -180.0):
            market_logo_positions_clear = false
    _check(market_logo_positions_clear,
        "شعارات المعارض الخمسة داخل ساحة القيادة المفتوحة لا خلف مبنى السوق")
    _check(is_equal_approx(float(summary.get("airport_water_gap_m", 0.0)), 300.0),
        "فاصل مائي 300 متر بين البر الرئيسي وجزيرة المطار")
    _check(is_equal_approx(float(summary.get("port_water_gap_m", 0.0)), 500.0),
        "فاصل مائي 500 متر بين البر الرئيسي وجزيرة الميناء")
    _check(is_equal_approx(float(summary.get("amusement_water_gap_m", 0.0)), 25.0),
        "فاصل مائي 25 متراً بين البر الرئيسي وجزيرة الملاهي")

    var routes: Array = summary.get("roads", [])
    var port_bridge_length := 0.0
    for segment in routes:
        if str(segment.get("name", "")) == "جسر الوصول إلى الميناء":
            port_bridge_length += float(segment.get("length", 0.0))
    _check(absf(port_bridge_length - 500.0) < 1.0,
        "جسر الوصول إلى الميناء يعبر الفاصل المائي بطول 500 م (%.1f م)" % port_bridge_length)
    _check(routes.size() >= 300,
        "شبكة شوارع حضرية واسعة ومتصلة (%d مقطعاً)" % routes.size())
    var airport_connector_length := 0.0
    var amusement_access_length := 0.0
    var bar_driveway_length := 0.0
    for segment in routes:
        if str(segment.get("name", "")) == "وصلة الطريق إلى جسر المطار":
            airport_connector_length += float(segment.get("length", 0.0))
        if str(segment.get("name", "")) == "طريق جزيرة الملاهي الداخلي":
            amusement_access_length += float(segment.get("length", 0.0))
        if str(segment.get("name", "")) == "وصلة مدخل الحانة":
            bar_driveway_length += float(segment.get("length", 0.0))
    _check(absf(airport_connector_length - 40.0) < 0.1,
        "وصلة جسر المطار متصلة بالشريان الرئيسي (%0.1f م)" % airport_connector_length)
    _check(absf(amusement_access_length - 525.0) < 0.1,
        "شبكة الطريق الداخلي تصل من جسر جزيرة الملاهي إلى مرافقها (%0.1f م)" % amusement_access_length)
    _check(absf(bar_driveway_length - 150.0) < 0.1,
        "للحانة وصلة طريق مستقلة من الطريق الداخلي (%0.1f م)" % bar_driveway_length)
    var market_driveway_length := 0.0
    for segment in routes:
        if str(segment.get("name", "")) == "طريق دخول سوق السيارات":
            market_driveway_length += float(segment.get("length", 0.0))
    _check(absf(market_driveway_length - 30.0) < 0.1,
        "طريق دخول مستقل يربط سوق السيارات بالشريان الشمالي (%0.1f م)" % market_driveway_length)

    _check(int(summary.get("road_triangles", 0)) >= 1000,
        "توليد أسطح الطرق كشبكة مثلثات قابلة للتصادم")

    var bridge_segments := 0
    var bridge_length := 0.0
    for segment in routes:
        if str(segment.get("name", "")) == "جسر المطار البحري الطويل":
            bridge_segments += 1
            bridge_length += float(segment.get("length", 0.0))
    _check(bridge_segments == 6 and absf(bridge_length - 990.0) < 1.0,
        "جسر المطار البحري بطول 990 م في ستة مقاطع (%d، %.1f م)" % [bridge_segments, bridge_length])
    _check(int(summary.get("airport_bridge_guardrail_segments", 0)) == 90,
        "حاجزا حماية مزدوجان متصلان على جانبي الجسر (%d مقطعاً)" % int(summary.get("airport_bridge_guardrail_segments", 0)))
    _check(int(summary.get("airport_bridge_guardrail_posts", 0)) == 92,
        "دعامات حماية موزعة على طرفي الجسر (%d دعامة)" % int(summary.get("airport_bridge_guardrail_posts", 0)))
    _check(str(summary.get("port_side", "")) == "west_opposite_airport",
        "الميناء الصناعي على الساحل المقابل للمطار")
    var amusement_bridge_segments := 0
    var amusement_bridge_length := 0.0
    for segment in routes:
        if str(segment.get("name", "")) == "جسر جزيرة الملاهي":
            amusement_bridge_segments += 1
            amusement_bridge_length += float(segment.get("length", 0.0))
    _check(amusement_bridge_segments == 4 and absf(amusement_bridge_length - 275.0) < 1.0,
        "جسر جزيرة الملاهي متصل بطول 275 م (%d، %.1f م)" % [amusement_bridge_segments, amusement_bridge_length])
    var guard_bridge_segments := 0
    var guard_bridge_length := 0.0
    for segment in routes:
        if str(segment.get("name", "")) == "جسر الحرس الجمهوري الفاخر":
            guard_bridge_segments += 1
            guard_bridge_length += float(segment.get("length", 0.0))
    _check(guard_bridge_segments == 5 and absf(guard_bridge_length - 275.0) < 1.0,
        "جسر الحرس الجمهوري الفاخر متصل بطول 275 م (%d، %.1f م)" % [guard_bridge_segments, guard_bridge_length])

    var gang_zones := get_nodes_in_group("gang_territory")
    _check(gang_zones.size() == 3,
        "وجود ثلاث مناطق استيلاء فقط داخل المدينة المتصلة (%d)" % gang_zones.size())
    var capture_centers := {}
    for zone in gang_zones:
        capture_centers[str(zone.get_meta("zone_id", ""))] = zone.position
    var harbor_center: Vector3 = capture_centers.get("harbor_yard", Vector3.ZERO)
    var mountain_center: Vector3 = capture_centers.get("desert_relay", Vector3.ZERO)
    var city_center: Vector3 = capture_centers.get("north_market", Vector3.ZERO)
    _check(capture_centers.has("harbor_yard") and harbor_center.distance_to(Vector3(-4200,0,0)) < 1.0,
        "ساحة الاستيلاء الأولى داخل جزيرة الميناء")
    _check(capture_centers.has("desert_relay") and mountain_center.distance_to(Vector3(0,0,-3200)) < 1.0,
        "ساحة الاستيلاء الثانية داخل المنطقة الجبلية الشمالية")
    _check(capture_centers.has("north_market") and city_center.distance_to(Vector3.ZERO) < 1.0,
        "ساحة الاستيلاء الثالثة داخل المدينة")
    var capture_boundaries := get_nodes_in_group("capture_territory_boundary")
    _check(capture_boundaries.size() == 3,
        "ظهور حدود مربعة مرئية لمناطق الاستيلاء الثلاث (%d)" % capture_boundaries.size())
    var complete_square_boundaries := 0
    for capture_boundary in capture_boundaries:
        if capture_boundary.get_child_count() == 4 and str(capture_boundary.get_meta("boundary_shape", "")) == "square":
            complete_square_boundaries += 1
    _check(complete_square_boundaries == 3,
        "كل منطقة استيلاء لها أربعة أضلاع مرئية (%d/3)" % complete_square_boundaries)
    var correct_capture_sizes := 0
    for boundary in capture_boundaries:
        if is_equal_approx(float(boundary.get_meta("world_width", 0.0)), 240.0) and is_equal_approx(float(boundary.get_meta("world_depth", 0.0)), 240.0):
            correct_capture_sizes += 1
    _check(correct_capture_sizes == 3,
        "مناطق السيطرة الثلاث مربعات فعلية بقياس 240 × 240 م (%d/3)" % correct_capture_sizes)
    var gang_headquarters := get_nodes_in_group("gang_headquarters")
    _check(gang_headquarters.size() == 6,
        "إنشاء ستة مقرات عصابات رئيسية (%d/6)" % gang_headquarters.size())
    var gang_safehouses := get_nodes_in_group("gang_safehouses")
    _check(gang_safehouses.size() == 4,
        "أربع منشآت إضافية مصنفة كمخابئ لا كمقرات رئيسية (%d/4)" % gang_safehouses.size())
    var gang_hq_assets := {}
    for hq in gang_headquarters:
        gang_hq_assets[str(hq.get_meta("city_asset_source", ""))] = true
    _check(gang_hq_assets.size() == 6,
        "المقرات الرئيسية الست تستخدم ستة نماذج مبانٍ مختلفة (%d/6)" % gang_hq_assets.size())
    var gang_hq_ids := {}
    var gang_hq_positions: Array[Vector3] = []
    for hq in gang_headquarters:
        gang_hq_ids[str(hq.get_meta("venue_id", ""))] = true
        gang_hq_positions.append(hq.global_position)
    var gang_hq_plots_separated := true
    for i in range(gang_hq_positions.size()):
        for j in range(i + 1, gang_hq_positions.size()):
            if gang_hq_positions[i].distance_to(gang_hq_positions[j]) < 50.0:
                gang_hq_plots_separated = false
    _check(gang_hq_ids.size() == 6 and gang_hq_plots_separated,
        "معرّفات المقرات الرئيسية الست فريدة وقطعها غير متداخلة")
    for hq in gang_headquarters:
        _check(int(hq.get_meta("room_capacity", 0)) == 6
            and int(hq.get_meta("headquarters_id", 0)) >= 1
            and int(hq.get_meta("headquarters_id", 0)) <= 6,
            "كل مقر رئيسي يعلن ست غرف خاصة ويطابق رقم المقر المخصص")

    var hq_parking := get_nodes_in_group("gang_headquarters_parking")
    var parking_ids := {}
    for parking in hq_parking:
        parking_ids[str(parking.get_meta("venue_id", ""))] = true
        _check(int(parking.get_meta("parking_spaces", 0)) == 3,
            "كل مقر عصابة يملك موقفاً خارجياً بثلاثة أماكن")
    _check(hq_parking.size() == 6 and parking_ids.size() == 6,
        "ستة مواقف سيارات مستقلة مرتبطة بالمقرات الرئيسية الست")

    var gang_activity_npcs := get_nodes_in_group("gang_activity_npcs")
    _check(gang_activity_npcs.size() == 18,
        "توزيع 18 مظهراً مرخصاً لحراس مواقع أنشطة العصابات الثلاثة (%d/18)" % gang_activity_npcs.size())
    var diamond_buyers := get_nodes_in_group("gang_raw_diamond_buyers")
    _check(diamond_buyers.size() == 1,
        "وجود تاجر ألماس خام واحد في موقع التهريب الخطير (%d/1)" % diamond_buyers.size())

    var civic_landmarks := get_nodes_in_group("wise_city_civic_landmarks")
    var civic_ids := {}
    for landmark in civic_landmarks:
        civic_ids[str(landmark.get_meta("landmark_id", ""))] = true
    _check(civic_landmarks.size() >= 6 and civic_ids.has("city_hall")
        and civic_ids.has("hospital") and civic_ids.has("police_hq")
        and civic_ids.has("army_hq") and civic_ids.has("republican_guard_hq")
        and civic_ids.has("ems_clinic"),
        "البلدية والمستشفى والشرطة والجيش والحرس والعيادة موجودة كمبانٍ مستقلة")
    var guard_hq_island_positioned := false
    for landmark in civic_landmarks:
        if str(landmark.get_meta("landmark_id", "")) == "republican_guard_hq":
            guard_hq_island_positioned = landmark.global_position.distance_to(Vector3(2750,0,-4075)) < 1.0
    _check(guard_hq_island_positioned,
        "مقر الحرس الجمهوري موضوع فعلياً داخل جزيرته وليس بجانب القاعدة العسكرية")
    var retail := get_nodes_in_group("wise_city_commercial_venues")
    var weapon_count := 0
    var pharmacy_count := 0
    var clothing_count := 0
    var lounge_found := false
    for venue in retail:
        var venue_id := str(venue.get_meta("venue_id", ""))
        if venue_id.begins_with("weapon_shop_"): weapon_count += 1
        if venue_id.begins_with("pharmacy_"): pharmacy_count += 1
        if venue_id.begins_with("clothing_shop_"): clothing_count += 1
        if venue_id == "night_lounge":
            lounge_found = true
            _check(venue.global_position.distance_to(Vector3(1900,0,3885)) < 1.0,
                "الحانة انتقلت فعلياً إلى جزيرة الملاهي")
    _check(weapon_count == 3 and pharmacy_count == 4 and clothing_count == 3,
        "ثلاثة متاجر أسلحة وأربع صيدليات وثلاثة متاجر ملابس")
    _check(lounge_found, "وجود الحانة ضمن منشآت جزيرة الملاهي")
    var fuel_stations := get_nodes_in_group("wise_city_fuel_stations")
    var service_garages := get_nodes_in_group("wise_city_service_garages")
    var premium_station_count := 0
    var tuning_garages := 0
    var repair_garages := 0
    for station in fuel_stations:
        if bool(station.get_meta("has_tuning_garage", false)) and bool(station.get_meta("has_repair_garage", false)):
            premium_station_count += 1
    for garage in service_garages:
        if str(garage.get_meta("garage_service", "")) == "vehicle_tuning": tuning_garages += 1
        if str(garage.get_meta("garage_service", "")) == "vehicle_repair": repair_garages += 1
    _check(fuel_stations.size() == 9 and premium_station_count == 4,
        "أربع محطات متكاملة وخمس محطات وقود عادية")
    _check(service_garages.size() == 8 and tuning_garages == 4 and repair_garages == 4,
        "كل محطة متكاملة تضم كراج تعديل وكراج تصليح منفصلين");
    var garage_pairs_by_station := {}
    var garages_have_signs_and_collisions := true
    for garage in service_garages:
        var station_id := str(garage.get_meta("station_id", ""))
        if not garage_pairs_by_station.has(station_id):
            garage_pairs_by_station[station_id] = {"vehicle_tuning":0,"vehicle_repair":0}
        var service := str(garage.get_meta("garage_service", ""))
        var station_pair: Dictionary = garage_pairs_by_station[station_id]
        station_pair[service] = int(station_pair.get(service, 0)) + 1
        garage_pairs_by_station[station_id] = station_pair
        if garage.get_node_or_null("VenueSign") == null or garage.get_node_or_null("CityBuildingCollision") == null:
            garages_have_signs_and_collisions = false
    var every_station_has_two_distinct_garages := garage_pairs_by_station.size() == 4
    for pair in garage_pairs_by_station.values():
        if int(pair.get("vehicle_tuning", 0)) != 1 or int(pair.get("vehicle_repair", 0)) != 1:
            every_station_has_two_distinct_garages = false
    _check(every_station_has_two_distinct_garages and garages_have_signs_and_collisions,
        "لكل محطة متكاملة كراج تعديل وكراج تصليح مستقلان ولافتتان واضحتان وتصادم مبانٍ فعلي")
    var forecourt_count := 0
    for station in fuel_stations:
        if expansion.get_node_or_null("FuelStationForecourt_" + str(station.get_meta("station_id", ""))) != null:
            forecourt_count += 1
    _check(forecourt_count == 9, "تسع ساحات إسفلتية لمحطات الوقود")


    var building_nodes := get_nodes_in_group("wise_metro_buildings")
    _check(building_nodes.size() >= 500,
        "تحميل 500 مبنى حضري فعلي على الأقل موزع على المدينة (%d)" % building_nodes.size())
    _check(float(summary.get("city_block_spacing_m", 0.0)) == 250.0
        and int(summary.get("city_reserved_site_count", 0)) >= 50,
        "تخطيط مباني على شبكة بلوكات 250 متراً مع حجز قطع المعالم والحدائق")
    var city_min_x := 999999.0
    var city_max_x := -999999.0
    var city_min_z := 999999.0
    var city_max_z := -999999.0
    for building in building_nodes:
        city_min_x = minf(city_min_x, building.global_position.x)
        city_max_x = maxf(city_max_x, building.global_position.x)
        city_min_z = minf(city_min_z, building.global_position.z)
        city_max_z = maxf(city_max_z, building.global_position.z)
    _check(city_min_x < -2500.0 and city_max_x > 2800.0
        and city_min_z < -2500.0 and city_max_z > 2500.0,
        "المباني موزعة على كامل الامتداد الحضري بدل تجمعها حول 25 نقطة فقط")

    var road_collision := expansion.get_node_or_null("ConnectedDriveableRoadNetwork")
    _check(road_collision is StaticBody3D and (road_collision as StaticBody3D).collision_layer == (1 << 19),
        "وجود جسم تصادم authoritative لشبكة الطرق")

    var sidewalk_space: PhysicsDirectSpaceState3D = game.get_world_3d().direct_space_state
    var sidewalk_query := PhysicsRayQueryParameters3D.create(Vector3(100.0, 6.0, 12.0), Vector3(100.0, -1.0, 12.0))
    sidewalk_query.collision_mask = 1
    var sidewalk_hit: Dictionary = sidewalk_space.intersect_ray(sidewalk_query)
    _check(not sidewalk_hit.is_empty() and sidewalk_hit.get("collider") == sidewalk_body,
        "اختبار تصادم مشاة مباشر فوق الرصيف بمحور وسط المدينة")
    var coastal_query := PhysicsRayQueryParameters3D.create(Vector3(-1600.0, 12.0, -3415.0), Vector3(-1600.0, -1.0, -3415.0))
    coastal_query.collision_mask = 1
    var coastal_hit: Dictionary = sidewalk_space.intersect_ray(coastal_query)
    _check(not coastal_hit.is_empty() and coastal_hit.get("collider") is StaticBody3D
        and str((coastal_hit.get("collider") as Node).name) == "NorthwestCoastalDunesCollision",
        "اختبار تصادم فعلي على سطح الكثبان الساحلية الشمالية الغربية")

    if road_collision is StaticBody3D:
        var space: PhysicsDirectSpaceState3D = game.get_world_3d().direct_space_state
        var bridge_surface_hits := 0
        for x in [2760.0, 2900.0, 3100.0, 3300.0, 3600.0]:
            var deck_y := float(expansion.call("_airport_bridge_height", x))
            var query := PhysicsRayQueryParameters3D.create(
                Vector3(x, deck_y + 15.0, 7.0),
                Vector3(x, deck_y - 2.0, 7.0))
            query.collision_mask = 1 << 19
            var hit: Dictionary = space.intersect_ray(query)
            if not hit.is_empty() and hit.get("collider") == road_collision:
                bridge_surface_hits += 1
        _check(bridge_surface_hits == 5,
            "اختبار تصادم سطح الجسر في خمسة مواقع (%d/5)" % bridge_surface_hits)

    var civic_vehicle_lots := get_nodes_in_group("wise_city_civic_vehicle_parking")
    var civic_access_zones := get_nodes_in_group("wise_city_civic_vehicle_access_zones")
    var civic_lot_ids := {}
    var civic_lots_valid := true
    for lot in civic_vehicle_lots:
        var landmark_id := str(lot.get_meta("landmark_id", ""))
        civic_lot_ids[landmark_id] = true
        if (int(lot.get_meta("parking_spaces", 0)) != 6
            or lot.get_node_or_null("CivicParkingAsphalt") == null
            or lot.get_node_or_null("CivicParkingCollision/ParkingSurfaceShape") == null
            or lot.get_node_or_null("CivicVehicleAccessArea/VehicleAccessVolume") == null):
            civic_lots_valid = false
        var bay_dividers := 0
        for child in lot.get_children():
            if str(child.name).begins_with("ParkingBayDivider_"):
                bay_dividers += 1
        if bay_dividers != 8:
            civic_lots_valid = false
    var civic_access_ids := {}
    var civic_access_valid := true
    for access_zone in civic_access_zones:
        civic_access_ids[str(access_zone.get_meta("landmark_id", ""))] = true
        if (not (access_zone is Area3D)
            or str(access_zone.get_meta("authority", "")) != "server_required"
            or str(access_zone.get_meta("authorization_state", "")) != "not_connected"):
            civic_access_valid = false
    _check(civic_vehicle_lots.size() >= 6 and civic_lot_ids.size() == civic_vehicle_lots.size()
        and civic_vehicle_lots.size() == civic_landmarks.size(),
        "مواقف حكومية وفصائلية مستقلة مرتبطة بكل معلم مدني (%d)" % civic_vehicle_lots.size())
    _check(civic_lots_valid,
        "كل موقف حكومي يضم ستة أماكن مرسومة وسطحاً إسفلتياً وتصادماً فعلياً ومنطقة وصول للمركبات")
    _check(civic_access_valid and civic_access_ids.size() == civic_vehicle_lots.size(),
        "مناطق وصول المركبات الحكومية موسومة بصلاحية خادمية صريحة دون ادعاء فتح آلي")

    var commercial_parking := get_nodes_in_group("wise_city_commercial_parking")
    var commercial_parking_ids := {}
    var commercial_parking_geometry_valid := true
    for lot in commercial_parking:
        var venue_id := str(lot.get_meta("venue_id", ""))
        commercial_parking_ids[venue_id] = true
        if (int(lot.get_meta("parking_spaces", 0)) != 6
            or lot.get_node_or_null("CommercialParkingAsphalt") == null
            or lot.get_node_or_null("CommercialParkingCollision/ParkingSurfaceShape") == null
            or lot.get_node_or_null("ParkingBayEndLine") == null):
            commercial_parking_geometry_valid = false
        var divider_count := 0
        for child in lot.get_children():
            if str(child.name).begins_with("ParkingBayDivider_"):
                divider_count += 1
        if divider_count != 7:
            commercial_parking_geometry_valid = false
    _check(commercial_parking.size() == 20 and commercial_parking_ids.size() == 20,
        "عشرون موقفاً تجارياً مستقلاً بمعرّفات منشآت فريدة (%d)" % commercial_parking.size())
    _check(commercial_parking_geometry_valid,
        "كل موقف يضم سطح إسفلت وتصادماً فعلياً وستة أماكن محددة بخطوط وعتبات جانبية")

    var commercial_entrances := get_nodes_in_group("wise_city_commercial_entrances")
    var commercial_entry_areas := get_nodes_in_group("wise_city_building_entry_areas")
    var entrance_ids := {}
    var entrances_have_visuals_and_volumes := true
    for portal in commercial_entrances:
        var venue_id := str(portal.get_meta("venue_id", ""))
        entrance_ids[venue_id] = true
        if (portal.get_node_or_null("BrushedGoldDoorJamb") == null
            or portal.get_node_or_null("GoldPortalHeader") == null
            or portal.get_node_or_null("TintedGlassEntranceDoor") == null
            or portal.get_node_or_null("IlluminatedEntranceThreshold") == null
            or portal.get_node_or_null("CommercialEntryInteractionArea/PlayerAccessVolume") == null):
            entrances_have_visuals_and_volumes = false
    var entry_area_ids := {}
    for entry_area in commercial_entry_areas:
        entry_area_ids[str(entry_area.get_meta("venue_id", ""))] = true
        _check(entry_area is Area3D and entry_area.monitoring,
            "منطقة دخول تجارية قابلة للرصد لكل منشأة")
    _check(commercial_entrances.size() >= 20 and entrance_ids.size() == commercial_entrances.size(),
        "مداخل تجارية مستقلة بمعرّفات منشآت فريدة (%d)" % commercial_entrances.size())
    _check(entrances_have_visuals_and_volumes and entry_area_ids.size() == commercial_entrances.size(),
        "كل مدخل يضم قوائم ذهبية وزجاجاً وعتبة مضاءة وحجم تفاعل ثلاثي الأبعاد")
    for portal in commercial_entrances:
        var venue_id := str(portal.get_meta("venue_id", ""))
        _check(entry_area_ids.has(venue_id)
            and str(portal.get_meta("interior_transition", "")) == "not_connected"
            and str(portal.get_meta("authority", "")) == "server_required",
            "مدخل %s معلّم بوضوح كنقطة وصول تنتظر ربط انتقال داخلي موثوق" % venue_id)

    _finish()


func _check(condition: bool, description: String) -> void:
    _checks += 1
    if condition:
        print("PASS: ", description)
    else:
        _fail(description)


func _fail(description: String) -> void:
    _failures.append(description)
    push_error("FAIL: " + description)


func _finish() -> void:
    if _failures.is_empty():
        print("WORLD_EXPANSION_TESTS_PASSED checks=%d" % _checks)
        quit(0)
    else:
        printerr("WORLD_EXPANSION_TESTS_FAILED checks=%d failures=%d" % [_checks, _failures.size()])
        quit(1)
