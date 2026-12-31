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
    for point in onestate_points:
        var point_id := str(point.get_meta("control_point_id", ""))
        onestate_point_ids[point_id] = true
        _check(str(point.get_meta("capture_mode", "")) == "onestate_style_faction_control" and point.monitoring,
            "نقاط الاستيلاء المستقلة تراقب اللاعبين بنظام سيطرة الفصائل")
        var point_marker := expansion.get_node_or_null("OneStateCaptureMarker_" + point_id) as MeshInstance3D
        var point_ring: TorusMesh = null
        if point_marker != null:
            point_ring = point_marker.mesh as TorusMesh
        _check(point_ring != null and is_equal_approx(point_ring.outer_radius, 85.0),
            "حدود نقطة الاستيلاء مرئية بكامل نصف قطر 85 متراً")
    _check(onestate_points.size() == 3 and onestate_point_ids.size() == 3,
        "ثلاث نقاط استيلاء مستقلة مثل OneState وليست مناطق نفوذ العصابات")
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
    var gang_hq_assets := {}
    var gang_hq_ids := {}
    var gang_hq_positions: Array[Vector3] = []
    for hq in gang_headquarters:
        gang_hq_assets[str(hq.get_meta("city_asset_source", ""))] = true
        gang_hq_ids[str(hq.get_meta("venue_id", ""))] = true
        gang_hq_positions.append(hq.global_position)
        _check(int(hq.get_meta("gang_capacity", 0)) == 6
            and int(hq.get_meta("private_room_count", 0)) == 6
            and int(hq.get_meta("hq_id", 0)) >= 1
            and int(hq.get_meta("hq_id", 0)) <= 6,
            "كل مقر رئيسي يملك ست غرف خاصة ومعرّفاً رقمياً صحيحاً")
    var gang_hq_plots_separated := true
    for i in range(gang_hq_positions.size()):
        for j in range(i + 1, gang_hq_positions.size()):
            if gang_hq_positions[i].distance_to(gang_hq_positions[j]) < 50.0:
                gang_hq_plots_separated = false
    _check(gang_hq_assets.size() == 6 and gang_hq_ids.size() == 6 and gang_hq_plots_separated,
        "ستة مقرات رئيسية فريدة بقطع مستقلة ونماذج مختلفة")
    var hq_parking := get_nodes_in_group("gang_headquarters_parking")
    var parking_ids := {}
    for parking in hq_parking:
        parking_ids[str(parking.get_meta("venue_id", ""))] = true
        _check(int(parking.get_meta("parking_spaces", 0)) == 3,
            "كل مقر عصابة يملك موقفاً خارجياً بثلاثة أماكن")
    _check(hq_parking.size() == 6 and parking_ids.size() == 6,
        "ستة مواقف مستقلة مرتبطة بالمقرات الرئيسية الست")

    var civic_landmarks := get_nodes_in_group("wise_city_civic_landmarks")
    var civic_ids := {}
    for landmark in civic_landmarks:
        civic_ids[str(landmark.get_meta("landmark_id", ""))] = true
    _check(civic_landmarks.size() >= 6 and civic_ids.has("city_hall")
        and civic_ids.has("hospital") and civic_ids.has("police_hq")
        and civic_ids.has("army_hq") and civic_ids.has("republican_guard_hq")
        and civic_ids.has("ems_clinic"),
        "البلدية والمستشفى والشرطة والجيش والحرس والعيادة موجودة كمبانٍ مستقلة")

    # Civic training must be physically present at the exact server-authoritative
    # coordinates; a UI-only service marker is not enough to issue a permanent licence.
    var civic_training_facilities := get_nodes_in_group("wise_city_civic_training_facilities")
    var driving_courses := get_nodes_in_group("wise_city_driving_school_course")
    var weapon_ranges := get_nodes_in_group("wise_city_civic_weapon_training_range")
    var school_checkpoints := get_nodes_in_group("wise_city_driving_training_checkpoints")
    var weapon_targets := get_nodes_in_group("wise_city_weapon_training_targets")
    _check(civic_training_facilities.size() == 2 and driving_courses.size() == 1
        and weapon_ranges.size() == 1,
        "مدرسة القيادة وميدان الأهداف منشأتان فعليتان مستقلتان")

    var expected_driving_points: Array[Vector3] = [
        Vector3(-750.0, 0.0, -610.0),
        Vector3(-500.0, 0.0, -500.0),
        Vector3(-250.0, 0.0, -500.0),
        Vector3(-250.0, 0.0, -100.0),
        Vector3(-500.0, 0.0, -100.0),
        Vector3(-675.0, 0.0, -820.0),
    ]
    var driving_points_valid := school_checkpoints.size() == expected_driving_points.size()
    var checkpoint_indices := {}
    for checkpoint in school_checkpoints:
        var checkpoint_index := int(checkpoint.get_meta("checkpoint_index", -1))
        if checkpoint_index < 0 or checkpoint_index >= expected_driving_points.size():
            driving_points_valid = false
            continue
        if checkpoint_indices.has(checkpoint_index):
            driving_points_valid = false
        checkpoint_indices[checkpoint_index] = true
        if (checkpoint as Node3D).global_position.distance_to(expected_driving_points[checkpoint_index]) > 0.15:
            driving_points_valid = false
    _check(driving_points_valid and checkpoint_indices.size() == 6,
        "علامات مدرسة السياقة الست تطابق ترتيب وإحداثيات مسار الخادم")

    var school_collision_valid := false
    if driving_courses.size() == 1:
        var school_course := driving_courses[0] as Node3D
        var apron_collision := school_course.get_node_or_null("DrivingSchoolPracticeApronCollision") as StaticBody3D
        var apron_shape := apron_collision.get_node_or_null("CollisionShape3D") as CollisionShape3D if apron_collision != null else null
        school_collision_valid = apron_shape != null and apron_shape.shape is BoxShape3D
        var school_audit := school_course.get_node_or_null("DrivingSchoolPracticalTraining")
        school_collision_valid = school_collision_valid and school_audit != null and int(school_audit.get_meta("checkpoint_count", 0)) == 6
    _check(school_collision_valid, "ساحة مدرسة السياقة لها تصادم فعلي وتدقيق بست نقاط")

    var weapon_lane_indices := {}
    var weapon_range_collision_valid := weapon_targets.size() == 3 and weapon_ranges.size() == 1
    for target in weapon_targets:
        var lane_index := int(target.get_meta("lane_index", -1))
        var hit_shape := target.get_node_or_null("TargetHitShape") as CollisionShape3D
        if lane_index < 0 or lane_index > 2 or weapon_lane_indices.has(lane_index):
            weapon_range_collision_valid = false
        else:
            weapon_lane_indices[lane_index] = true
        if hit_shape == null or hit_shape.shape == null or target.get_node_or_null("TargetBoard") == null:
            weapon_range_collision_valid = false
    if weapon_ranges.size() == 1:
        var weapon_range := weapon_ranges[0] as Node3D
        weapon_range_collision_valid = weapon_range_collision_valid and (
            weapon_range.get_node_or_null("WeaponRangeBackstopCollision") != null
            and weapon_range.get_node_or_null("WeaponRangeLeftSafetyWallCollision") != null
            and weapon_range.get_node_or_null("WeaponRangeRightSafetyWallCollision") != null
        )
    _check(weapon_range_collision_valid and weapon_lane_indices.size() == 3,
        "ميدان الرماية يعرض ثلاث حارات حقيقية بأهداف وتصادمات وحاجز أمان")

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
    var weapon_fourth_found := false
    var clothing_fourth_found := false
    var lounge_found := false
    for venue in retail:
        var venue_id := str(venue.get_meta("venue_id", ""))
        if venue_id.begins_with("weapon_shop_"): weapon_count += 1
        if venue_id.begins_with("pharmacy_"): pharmacy_count += 1
        if venue_id.begins_with("clothing_shop_"): clothing_count += 1
        if venue_id == "weapon_shop_04":
            weapon_fourth_found = venue.global_position.distance_to(Vector3(2310,0,2310)) < 1.0
        if venue_id == "clothing_shop_04":
            clothing_fourth_found = venue.global_position.distance_to(Vector3(2310,0,-2690)) < 1.0
        if venue_id == "night_lounge":
            lounge_found = true
            _check(venue.global_position.distance_to(Vector3(1900,0,3885)) < 1.0,
                "الحانة انتقلت فعلياً إلى جزيرة الملاهي")
    _check(weapon_count == 4 and pharmacy_count == 4 and clothing_count == 4
        and weapon_fourth_found and clothing_fourth_found,
        "أربعة متاجر أسلحة وأربع صيدليات وأربعة متاجر ملابس موضوعة عند إحداثيات الكتالوج")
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


    var premium_architecture := get_nodes_in_group("wise_city_premium_architecture")
    var premium_assets_valid := premium_architecture.size() >= 20
    var invalid_license_count := 0
    var invalid_quality_count := 0
    var invalid_bounds_count := 0
    var missing_collision_count := 0
    var invalid_premium_samples: Array[String] = []
    for premium in premium_architecture:
        var fitted_bounds: Vector3 = premium.get_meta("fitted_bounds", Vector3.ZERO)
        var blocker := premium.get_node_or_null("PremiumBuildingCollision") as StaticBody3D
        var collision_is_valid := blocker != null and blocker.get_child_count() > 0
        if str(premium.get_meta("collision_policy", "")) == "segmented_facility_perimeter":
            var facility_roots := get_nodes_in_group("wise_city_diamond_facility")
            var segmented_collision_valid := facility_roots.size() == 1
            if segmented_collision_valid:
                var facility := facility_roots[0] as Node3D
                var perimeter_names: Array[String] = [
                    "FacilityNorthWallWest", "FacilityNorthWallEast",
                    "FacilitySouthWall", "FacilityWestWall", "FacilityEastWall"
                ]
                for wall_name in perimeter_names:
                    var wall := facility.get_node_or_null(wall_name) as StaticBody3D
                    var shape: CollisionShape3D = null
                    if wall != null:
                        shape = wall.get_node_or_null("CollisionShape3D") as CollisionShape3D
                    var box: BoxShape3D = null
                    if shape != null:
                        box = shape.shape as BoxShape3D
                    if wall == null or shape == null or box == null or box.size.x <= 0.0 or box.size.y <= 0.0 or box.size.z <= 0.0:
                        segmented_collision_valid = false
                var north_west := facility.get_node_or_null("FacilityNorthWallWest") as StaticBody3D
                var north_east := facility.get_node_or_null("FacilityNorthWallEast") as StaticBody3D
                if north_west == null or north_east == null:
                    segmented_collision_valid = false
                elif not is_equal_approx(north_west.position.x, -14.5) or not is_equal_approx(north_east.position.x, 14.5):
                    segmented_collision_valid = false
            collision_is_valid = segmented_collision_valid
        var reasons: Array[String] = []
        if str(premium.get_meta("asset_license", "")) != "CC0-1.0":
            premium_assets_valid = false
            invalid_license_count += 1
            reasons.append("license")
        if str(premium.get_meta("asset_quality_tier", "")) != "premium_realistic_architecture":
            premium_assets_valid = false
            invalid_quality_count += 1
            reasons.append("quality")
        if fitted_bounds.x <= 1.0 or fitted_bounds.y <= 1.0 or fitted_bounds.z <= 1.0:
            premium_assets_valid = false
            invalid_bounds_count += 1
            reasons.append("bounds=" + str(fitted_bounds))
        if not collision_is_valid:
            premium_assets_valid = false
            missing_collision_count += 1
            reasons.append("collision_policy=" + str(premium.get_meta("collision_policy", "solid_proxy")))
        if not reasons.is_empty() and invalid_premium_samples.size() < 12:
            invalid_premium_samples.append(str(premium.name) + ":" + str(reasons))
    if not premium_assets_valid:
        push_warning("[PremiumArchitectureDiagnostics] total=%d license=%d quality=%d bounds=%d collision=%d samples=%s" % [
            premium_architecture.size(), invalid_license_count, invalid_quality_count,
            invalid_bounds_count, missing_collision_count, str(invalid_premium_samples)
        ])
    _check(premium_assets_valid,
        "المباني المعمارية الفاخرة مستوردة بترخيص موثق ومقاس حقيقي وتصادم فعلي (%d)" % premium_architecture.size())

    var building_nodes := get_nodes_in_group("wise_metro_buildings")
    var district_asset_sources := {}
    var district_exteriors_unique := true
    for building in building_nodes:
        var district := str(building.get_meta("neighborhood", ""))
        var source := str(building.get_meta("city_asset_source", ""))
        if district.is_empty() or source.is_empty():
            continue
        if not district_asset_sources.has(district):
            district_asset_sources[district] = {}
        var used_in_district: Dictionary = district_asset_sources[district]
        if used_in_district.has(source):
            district_exteriors_unique = false
        used_in_district[source] = true
        district_asset_sources[district] = used_in_district
    _check(district_exteriors_unique,
        "لا يتكرر نموذج الواجهة نفسه داخل الحي الواحد")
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
