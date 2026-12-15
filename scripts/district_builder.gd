extends Node3D

const WiseMaterialQuality = preload("res://scripts/material_quality.gd")
## WISE CITY RP V27.1 - realistic district builder.
##
## V27.1.1 visual fix: facade modules are now placed from their LOCAL bounding
## box with the kit's layout translation stripped. The previous code reused the
## full node transform, which baked the kit's warehouse offsets (x up to 27 m,
## y up to 15 m) into every building, so walls spread 36 m across a 6 m facade
## and some modules landed above the roof or below the ground.
##
## Everything else from V27.1 is preserved: MultiMesh instancing, three LOD
## levels, per-building collision, props, lamps, vegetation and night lighting.

const MODULE := 3.0
const STOREY := 3.0

const PITCH := 24.0
const ROAD_W := 8.0
const SIDEWALK_W := 3.0
const BLOCKS := 5
const BLOCK_HALF := (PITCH - ROAD_W) * 0.5 - 0.6

const FACADE_PATH := "res://assets/models/buildings/apartments_facade/modular_urban_apartments_facade.glb"
const LAMP_PATH := "res://assets/models/props/street_lamp/street_lamp_01.glb"
const HYDRANT_PATH := "res://assets/models/props/fire_hydrant/fire_hydrant.glb"
const PLANTER_PATH := "res://assets/models/props/planter_box_01/planter_box_01.glb"
const BARRIER_PATH := "res://assets/models/props/concrete_road_barrier/concrete_road_barrier.glb"
const UTILITY_PATH := "res://assets/models/props/utility_box_01/utility_box_01.glb"
const TREE_PATH := "res://assets/models/vegetation/quiver_tree_01/quiver_tree_01.glb"
const FILLER_TREE_PATH := "res://assets/models/vegetation/filler_tree/low_poly_tree.glb"
const CATALOG_COURTHOUSE_PATH := "res://assets/models/catalog/civic/city-courthouse-and-records-office-city--5a4acb9c-starter-scene.glb"
const CATALOG_FIRE_STATION_PATH := "res://assets/models/catalog/emergency/fire-and-emergency-services-station-turn-9a0dc357-starter-scene.glb"
const SHELTER_PATH := "res://assets/models/user_pack/costa_vista_cc0/models/props/bus_shelter.glb"

const PBR_DIR := "res://assets/textures/pbr/"

var district_origin := Vector3.ZERO
var with_ground := true
var occupied: Array[Vector3] = []

var _modules := {}
var _variants: Array = []
var _rng := RandomNumberGenerator.new()
var _scenes := {}
var _mats := {}
var _night := false
var _night_lights: Array[OmniLight3D] = []
var _lamp_heads: Array[StandardMaterial3D] = []
var _pending: Array = []

var _static_root: Node3D
var _inst_root: Node3D
var _prop_root: Node3D
var _block_count := 0


func build(origin: Vector3, ground: bool = true, blocked: Array[Vector3] = []) -> void:
	district_origin = origin
	with_ground = ground
	occupied = blocked
	_rng.seed = 261127
	print("[District] building at ", origin)

	_load_materials()
	_load_modules()
	_build_variants()

	_static_root = Node3D.new()
	_static_root.name = "DistrictStatic"
	add_child(_static_root)
	_inst_root = Node3D.new()
	_inst_root.name = "DistrictInstanced"
	add_child(_inst_root)
	_prop_root = Node3D.new()
	_prop_root.name = "DistrictProps"
	add_child(_prop_root)

	if with_ground:
		_build_ground()
	_build_blocks()
	_build_lamps()
	_build_vegetation()
	_build_props()
	_build_markings()
	_build_catalog_landmarks()
	_build_transit_shelters()
	_build_business_storefronts()

	print("[District] blocks=", _block_count, " variants=", _variants.size(),
		" lamps_lit=", _night_lights.size())


func set_night(on: bool) -> void:
	_night = on
	for l in _night_lights:
		if is_instance_valid(l):
			l.light_energy = 9.0 if on else 0.0
	for m in _lamp_heads:
		m.emission_energy_multiplier = 3.2 if on else 0.0


# ---------------------------------------------------------------- materials

func _load_materials() -> void:
	var sets := {
		"asphalt": "Asphalt012",
		"paving": "PavingStones138",
		"concrete": "Concrete034",
		"grass": "Grass004",
	}
	for key in sets:
		var id: String = sets[key]
		var mat := StandardMaterial3D.new()
		var color_tex := _load_tex(PBR_DIR + "%s_Color.jpg" % id)
		var nor := _load_tex(PBR_DIR + "%s_NormalGL.jpg" % id)
		var rough := _load_tex(PBR_DIR + "%s_Roughness.jpg" % id)
		WiseMaterialQuality.configure_surface(mat, key, color_tex, nor, rough)
		# World-space triplanar mapping prevents stretched UVs on road/sidewalk slabs.
		# Distinct scale per surface avoids a visibly repeated identical texel pattern.
		match key:
			"asphalt": mat.uv1_scale = Vector3(0.12, 0.12, 0.12)
			"paving": mat.uv1_scale = Vector3(0.22, 0.22, 0.22)
			"concrete": mat.uv1_scale = Vector3(0.17, 0.17, 0.17)
			"grass": mat.uv1_scale = Vector3(0.10, 0.10, 0.10)
		_mats[key] = mat


func _load_tex(path: String) -> Texture2D:
	if not ResourceLoader.exists(path):
		push_warning("[District] missing texture: " + path)
		return null
	return load(path) as Texture2D


# ---------------------------------------------------------------- facade kit

## V27.1.1 FIX: store the module's *local* geometry only.
##
## The kit authors each module at its final position in a demo layout (origins
## from x=-24 to x=27, y=0 to y=15). Only the node's rotation/scale belongs to
## the module itself; its translation is layout placement. Keeping the
## translation is what scattered the facades, so the origin is discarded and the
## mesh's own AABB is used to centre and seat every module.
func _load_modules() -> void:
	if not ResourceLoader.exists(FACADE_PATH):
		push_error("[District] missing facade kit: " + FACADE_PATH)
		return
	var inst := (load(FACADE_PATH) as PackedScene).instantiate()
	for c in inst.find_children("*", "MeshInstance3D", true, false):
		var mi := c as MeshInstance3D
		if mi.mesh == null:
			continue
		var basis := Basis.IDENTITY
		var node: Node = mi
		while node != null and node != inst:
			if node is Node3D:
				basis = (node as Node3D).transform.basis * basis
			node = node.get_parent()
		var mesh: Mesh = mi.mesh
		if mesh.get_surface_count() == 0:
			continue
		var local: AABB = mesh.get_aabb()
		# Bake the basis into the geometry so the builder only has to translate.
		# Each surface is baked separately and keeps its own material: merging
		# them into one surface was losing the trim and object materials.
		var baked := ArrayMesh.new()
		for s in range(mesh.get_surface_count()):
			var st := SurfaceTool.new()
			st.begin(Mesh.PRIMITIVE_TRIANGLES)
			st.append_from(mesh, s, Transform3D(basis, Vector3.ZERO))
			st.index()
			st.generate_normals()
			var si := baked.get_surface_count()
			baked.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, st.commit_to_arrays())
			baked.surface_set_material(si, mesh.surface_get_material(s))
		var box := Transform3D(basis, Vector3.ZERO) * local
		_modules[mi.name] = {"mesh": baked, "aabb": box}
	inst.queue_free()
	print("[District] facade modules (local geometry): ", _modules.size())


## detail 0 = full facade, 1 = plain walls. Every module is scaled to exactly
## fill its slot so facades have no gaps and never overhang the footprint.
func _build_shell(bx: int, bz: int, floors: int, detail: int = 0, stride: int = 1) -> ArrayMesh:
	var width := bx * MODULE
	var depth := bz * MODULE
	var buckets := {}

	var add := func(module_name: String, pos: Vector3, yaw: float, slot_w: float) -> void:
		var mod: Dictionary = _modules.get(module_name, {})
		if mod.is_empty():
			return
		var mesh: Mesh = mod["mesh"]
		var box: AABB = mod["aabb"]
		# Scale X so the module covers the slot exactly, then centre it on the
		# slot and seat its bottom edge at the requested Y.
		var w := maxf(box.size.x, 0.001)
		var sx := slot_w / w
		# Tiny outward bias hides seams without leaving the footprint.
		var bias := 0.02
		var basis := Basis(Vector3.UP, yaw) * Basis.IDENTITY.scaled(Vector3(sx, 1.0, 1.0))
		var xf := Transform3D(basis, pos) \
			* Transform3D(Basis.IDENTITY, Vector3(
				-(box.position.x + box.size.x * 0.5) + bias,
				-box.position.y,
				-box.position.z))
		for s in range(mesh.get_surface_count()):
			var mat := mesh.surface_get_material(s)
			var key := mat.get_instance_id() if mat else 0
			if not buckets.has(key):
				var st := SurfaceTool.new()
				st.begin(Mesh.PRIMITIVE_TRIANGLES)
				buckets[key] = {"st": st, "mat": mat}
			(buckets[key]["st"] as SurfaceTool).append_from(mesh, s, xf)

	for f in range(4):
		var yaw := 0.0
		match f:
			0: yaw = 0.0
			1: yaw = PI * 0.5
			2: yaw = PI
			3: yaw = -PI * 0.5
		var count := bx if f % 2 == 0 else bz
		var span := width if f % 2 == 0 else depth
		var slot := MODULE * float(stride)
		for i in range(0, count, stride):
			var t := -span * 0.5 + slot * (float(i) / float(stride) + 0.5)
			add.call("base_standard_01", _wall_pos(f, t, width, depth, 0.0), yaw, slot)
		for fl in range(1, floors + 1):
			var y := 0.75 + (fl - 1) * STOREY
			for i in range(0, count, stride):
				var t := -span * 0.5 + slot * (float(i) / float(stride) + 0.5)
				var nm := "wall_window_centered_large_01"
				if detail >= 1:
					nm = "wall_standard_standard_01"
				elif fl == 1 and f == 0 and i == int(count / 2):
					nm = "door_centered_large_01"
				elif (i + fl) % 3 == 1:
					nm = "wall_window_centered_small_01"
				add.call(nm, _wall_pos(f, t, width, depth, y), yaw, slot)
			if detail == 0:
				for i in range(0, count, stride):
					var t2 := -span * 0.5 + slot * (float(i) / float(stride) + 0.5)
					add.call("cornice_standard_standard_01",
						_wall_pos(f, t2, width, depth, y + STOREY - 0.2), yaw, slot)
		var top := 0.75 + floors * STOREY
		for i in range(0, count, stride):
			var t := -span * 0.5 + slot * (float(i) / float(stride) + 0.5)
			add.call("crown_standard_standard_01", _wall_pos(f, t, width, depth, top), yaw, slot)

	var mesh := ArrayMesh.new()
	for key in buckets:
		var st: SurfaceTool = buckets[key]["st"]
		st.index()
		st.generate_normals()
		var idx := mesh.get_surface_count()
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, st.commit_to_arrays())
		if buckets[key]["mat"]:
			mesh.surface_set_material(idx, buckets[key]["mat"])

	# roof slab closes the shell so the interior is never visible from above
	var roof := BoxMesh.new()
	roof.size = Vector3(width + 0.4, 0.5, depth + 0.4)
	var st2 := SurfaceTool.new()
	st2.begin(Mesh.PRIMITIVE_TRIANGLES)
	st2.append_from(roof, 0, Transform3D(Basis.IDENTITY,
		Vector3(0, 0.75 + floors * STOREY + 0.25, 0)))
	var ri := mesh.get_surface_count()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, st2.commit_to_arrays())
	var roof_mat := StandardMaterial3D.new()
	roof_mat.albedo_color = Color(0.30, 0.29, 0.28)
	roof_mat.roughness = 0.95
	mesh.surface_set_material(ri, roof_mat)
	return mesh


func _wall_pos(face: int, t: float, width: float, depth: float, y: float) -> Vector3:
	match face:
		0: return Vector3(t, y, depth * 0.5)
		1: return Vector3(width * 0.5, y, t)
		2: return Vector3(t, y, -depth * 0.5)
		_: return Vector3(-width * 0.5, y, t)


## Distant building LOD: one textured box, no facade geometry at all.
func _build_mass(bx: int, bz: int, floors: int) -> ArrayMesh:
	var width := bx * MODULE
	var depth := bz * MODULE
	var height := 0.75 + floors * STOREY + 0.5
	var bm := BoxMesh.new()
	bm.size = Vector3(width, height, depth)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	st.append_from(bm, 0, Transform3D(Basis.IDENTITY, Vector3(0, height * 0.5, 0)))
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, st.commit_to_arrays())
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.63, 0.59, 0.53)
	mat.roughness = 0.9
	mesh.surface_set_material(0, mat)
	return mesh


func _build_variants() -> void:
	var shapes := [[2, 2], [3, 2], [2, 3], [3, 3]]
	for s in shapes:
		for floors in [4, 6]:
			_variants.append({
				"lod0": _build_shell(s[0], s[1], floors, 0, 1),
				"lod1": _build_shell(s[0], s[1], floors, 1, 2),
				"lod2": _build_mass(s[0], s[1], floors),
			})
	print("[District] shell variants: ", _variants.size())


# ---------------------------------------------------------------- ground

func _build_ground() -> void:
	var extent := BLOCKS * PITCH * 0.5 + 40.0
	_box(_static_root, "Ground", Vector3(0, -0.35, 0),
		Vector3(extent * 2.0, 0.6, extent * 2.0), _mats.get("grass"), true)
	var span := BLOCKS * PITCH
	for i in range(BLOCKS + 1):
		var o := -span * 0.5 + i * PITCH
		_box(_static_root, "RoadNS", Vector3(o, 0.01, 0),
			Vector3(ROAD_W, 0.12, span + ROAD_W), _mats.get("asphalt"), true)
		_box(_static_root, "RoadEW", Vector3(0, 0.02, o),
			Vector3(span + ROAD_W, 0.12, ROAD_W), _mats.get("asphalt"), true)
		for s in [-1.0, 1.0]:
			_box(_static_root, "WalkNS", Vector3(o + s * (ROAD_W * 0.5 + SIDEWALK_W * 0.5), 0.14, 0),
				Vector3(SIDEWALK_W, 0.12, span), _mats.get("paving"), true)
			_box(_static_root, "WalkEW", Vector3(0, 0.15, o + s * (ROAD_W * 0.5 + SIDEWALK_W * 0.5)),
				Vector3(span, 0.12, SIDEWALK_W), _mats.get("paving"), true)


func _box(parent: Node3D, nm: String, pos: Vector3, size: Vector3,
		mat: Material, collide: bool) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.name = nm
	var bm := BoxMesh.new()
	bm.size = size
	mi.mesh = bm
	if mat:
		mi.material_override = mat
	mi.position = district_origin + pos
	parent.add_child(mi)
	if collide:
		var body := StaticBody3D.new()
		body.position = district_origin + pos
		var cs := CollisionShape3D.new()
		var shape := BoxShape3D.new()
		shape.size = size
		cs.shape = shape
		body.add_child(cs)
		parent.add_child(body)
	return mi


# ---------------------------------------------------------------- buildings

func _build_blocks() -> void:
	var placed := 0
	var skipped := 0
	for gx in range(-BLOCKS, BLOCKS):
		for gz in range(-BLOCKS, BLOCKS):
			var cx := gx * PITCH + PITCH * 0.5
			var cz := gz * PITCH + PITCH * 0.5
			if _is_occupied(Vector3(cx, 0.0, cz)):
				skipped += 1
				continue
			_build_block(Vector3(cx, 0.0, cz))
			placed += 1
	_block_count = placed
	print("[District] blocks placed=", placed, " skipped_for_v26=", skipped)
	_flush_clusters()


func _is_occupied(centre: Vector3) -> bool:
	for p in occupied:
		if Vector2(p.x - centre.x, p.z - centre.z).length() < 14.0:
			return true
	return false


func _build_block(centre: Vector3) -> void:
	var vi := _rng.randi_range(0, _variants.size() - 1)
	_building(centre + Vector3(0.0, 0.0, -BLOCK_HALF * 0.25), vi,
		0.0 if _rng.randf() < 0.5 else PI)


func _building(pos: Vector3, variant_index: int, yaw: float) -> void:
	var basis := Basis(Vector3.UP, yaw)
	var xf := Transform3D(basis, district_origin + pos)
	for lod in range(3):
		_pending.append({"variant": variant_index, "xf": xf, "lod": lod, "pos": pos})

	var variant: Dictionary = _variants[variant_index]
	var body := StaticBody3D.new()
	body.name = "Apartment"
	body.position = district_origin + pos
	body.rotation.y = yaw
	_static_root.add_child(body)
	var aabb: AABB = (variant["lod0"] as Mesh).get_aabb()
	var cs := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = Vector3(aabb.size.x, aabb.size.y, aabb.size.z)
	cs.shape = shape
	cs.position = aabb.position + aabb.size * 0.5
	body.add_child(cs)


func _flush_clusters() -> void:
	if _pending.is_empty():
		return
	var groups := {}
	var cell := PITCH * 3.0
	for rec in _pending:
		var p: Vector3 = rec["pos"]
		var key := "%d|%d|%d|%d" % [rec["variant"], rec["lod"],
			int(floor(p.x / cell)), int(floor(p.z / cell))]
		if not groups.has(key):
			groups[key] = []
		groups[key].append(rec)

	var ranges := {
		0: {"begin": 0.0, "end": 34.0, "shadow": true},
		1: {"begin": 34.0, "end": 120.0, "shadow": false},
		2: {"begin": 120.0, "end": 400.0, "shadow": false},
	}
	var made := 0
	for key in groups:
		var recs: Array = groups[key]
		var vi: int = recs[0]["variant"]
		var lod: int = recs[0]["lod"]
		var mesh: Mesh = (_variants[vi] as Dictionary)["lod%d" % lod]
		var centre := Vector3.ZERO
		for rec in recs:
			centre += rec["pos"]
		centre /= float(recs.size())
		var shifts: Array[Transform3D] = []
		for rec in recs:
			shifts.append((rec["xf"] as Transform3D) * Transform3D(Basis.IDENTITY, -centre))
		var rng: Dictionary = ranges[lod]
		_add_multimesh(_static_root, "Bld_V%d_L%d_%d" % [vi, lod, made], mesh, shifts,
			rng["begin"], rng["end"], null, centre,
			GeometryInstance3D.SHADOW_CASTING_SETTING_ON if rng["shadow"]
				else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)
		made += 1
	print("[District] building multimeshes=", made, " instances=", _pending.size())
	_pending.clear()


# ---------------------------------------------------------------- instancing

func _add_multimesh(parent: Node3D, nm: String, mesh: Mesh, spots: Array,
		vbegin: float, vend: float, mat: Material = null, origin: Variant = null,
		shadow: int = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF) -> MultiMeshInstance3D:
	if mesh == null or spots.is_empty():
		return null
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = mesh
	mm.instance_count = spots.size()
	for i in range(spots.size()):
		mm.set_instance_transform(i, spots[i])
	var mmi := MultiMeshInstance3D.new()
	mmi.name = nm
	mmi.multimesh = mm
	if mat:
		mmi.material_override = mat
	mmi.visibility_range_begin = vbegin
	mmi.visibility_range_end = vend
	mmi.visibility_range_end_margin = 20.0
	mmi.visibility_range_fade_mode = GeometryInstance3D.VISIBILITY_RANGE_FADE_SELF
	mmi.cast_shadow = shadow
	if origin != null:
		mmi.position = origin
	parent.add_child(mmi)
	return mmi


## V27.1.1 FIX: the lamp head is seated from the model's measured height
## instead of a hardcoded 6.2 m, so every head sits on top of its own post.
func _build_lamps() -> void:
	var step := 32.0
	var extent := BLOCKS * PITCH * 0.5
	var spots: Array[Transform3D] = []
	var head_spots: Array[Transform3D] = []
	var lamp_scene := _scene(LAMP_PATH)
	var lamp_mesh := _first_mesh(lamp_scene)
	var lamp_h := 4.2
	if lamp_mesh:
		lamp_h = lamp_mesh.get_aabb().end.y
	print("[District] lamp model height=", snappedf(lamp_h, 0.01), " m")
	for i in range(BLOCKS + 1):
		var o := -extent + i * PITCH
		var x := -extent
		while x <= extent:
			for side in [-1.0, 1.0]:
				var p := Vector3(x, 0.14, o + side * (ROAD_W * 0.5 + 1.4))
				spots.append(Transform3D(Basis(Vector3.UP, 0.0 if side < 0 else PI), p))
				head_spots.append(Transform3D(Basis.IDENTITY,
					p + Vector3(0, lamp_h - 0.18, 0)))
			x += step
	if lamp_mesh:
		_add_multimesh(_inst_root, "StreetLamps", lamp_mesh, spots, 0.0, 90.0)

	var head_mat := StandardMaterial3D.new()
	head_mat.albedo_color = Color(1.0, 0.93, 0.72)
	head_mat.emission_enabled = true
	head_mat.emission = Color(1.0, 0.86, 0.55)
	head_mat.emission_energy_multiplier = 0.0
	head_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_lamp_heads.append(head_mat)
	var hb := BoxMesh.new()
	hb.size = Vector3(0.55, 0.18, 0.55)
	_add_multimesh(_inst_root, "LampHeads", hb, head_spots, 0.0, 90.0, head_mat)
	if head_spots.size() > 0 and spots.size() > 0:
		print("[District] lamp verify: post0=", spots[0].origin, " head0=", head_spots[0].origin,
			" head_minus_post=", snappedf(head_spots[0].origin.y - spots[0].origin.y, 0.01),
			" model_top=", snappedf(lamp_h, 0.01))

	var lit := 0
	for i in range(head_spots.size()):
		var p := head_spots[i].origin
		if Vector2(p.x, p.z).length() > 80.0:
			continue
		if lit >= 24:
			break
		var l := OmniLight3D.new()
		l.position = p - Vector3(0, 0.5, 0)
		l.omni_range = 22.0
		l.light_energy = 0.0
		l.light_color = Color(1.0, 0.86, 0.6)
		l.shadow_enabled = false
		_inst_root.add_child(l)
		_night_lights.append(l)
		lit += 1


## V43: reserve the 150k-triangle source tree for the immediate player area;
## decimated and filler meshes cover the surrounding rings for mobile GPUs.
func _build_vegetation() -> void:
	var near_scene := _scene(TREE_PATH)
	var tree_mesh := _first_mesh(near_scene)
	# The source tree is about 150k triangles. A coarser vertex cluster preserves
	# its broad silhouette and materials while removing most hidden leaf geometry.
	var tree_lod := _decimate(tree_mesh, 0.06)
	if tree_lod == null:
		tree_lod = tree_mesh
	var filler := _first_mesh(_scene(FILLER_TREE_PATH))
	if tree_mesh == null:
		return
	var extent := BLOCKS * PITCH * 0.5
	var near: Array[Transform3D] = []
	var near_lod: Array[Transform3D] = []
	var mid: Array[Transform3D] = []
	var far: Array[Transform3D] = []
	for gx in range(BLOCKS):
		for gz in range(BLOCKS):
			var cx := -extent + PITCH * (gx + 0.5)
			var cz := -extent + PITCH * (gz + 0.5)
			for k in range(2):
				var p := Vector3(cx, 0.1, cz) + Vector3(_rng.randf_range(-5.0, 5.0), 0.0,
					_rng.randf_range(-5.0, 5.0))
				var sc := _rng.randf_range(0.8, 1.1)
				var xf := Transform3D(Basis(Vector3.UP, _rng.randf() * TAU).scaled(Vector3(sc, sc, sc)), p)
				var r := Vector2(p.x, p.z).length()
				if r < 20.0:
					near.append(xf)
				elif r < 50.0:
					near_lod.append(xf)
				elif r < 88.0:
					mid.append(xf)
				else:
					far.append(xf)
	_add_multimesh(_inst_root, "TreesNear", tree_mesh, near, 0.0, 24.0)
	_add_multimesh(_inst_root, "TreesNearLOD", tree_lod, near_lod, 20.0, 52.0)
	_add_multimesh(_inst_root, "TreesMid", tree_lod, mid, 48.0, 90.0)
	_add_multimesh(_inst_root, "TreesFar", filler if filler else tree_lod, far, 86.0, 400.0)


func _build_props() -> void:
	var extent := BLOCKS * PITCH * 0.5
	var hyd: Array[Transform3D] = []
	var plant: Array[Transform3D] = []
	var util: Array[Transform3D] = []
	for i in range(BLOCKS + 1):
		var o := -extent + i * PITCH
		var x := -extent + 16.0
		while x < extent - 8.0:
			var p := Vector3(x, 0.14, o + ROAD_W * 0.5 + 1.8)
			hyd.append(Transform3D(Basis.IDENTITY, p))
			plant.append(Transform3D(Basis.IDENTITY, p + Vector3(7.0, 0.0, 0)))
			if int(x) % 3 == 0:
				util.append(Transform3D(Basis(Vector3.UP, PI * 0.5), p + Vector3(4.0, 0.0, 0)))
			x += 24.0
	_add_multimesh(_prop_root, "Hydrants", _first_mesh(_scene(HYDRANT_PATH)), hyd, 0.0, 90.0)
	_add_multimesh(_prop_root, "Planters", _first_mesh(_scene(PLANTER_PATH)), plant, 0.0, 140.0)
	_add_multimesh(_prop_root, "UtilityBoxes", _first_mesh(_scene(UTILITY_PATH)), util, 0.0, 140.0)

	for t in hyd:
		_add_box_collision(t.origin, Vector3(0.5, 0.8, 0.5), 0.4)
	for t in plant:
		_add_box_collision(t.origin, Vector3(1.6, 0.7, 1.6), 0.35)
	for t in util:
		_add_box_collision(t.origin, Vector3(0.9, 1.2, 0.6), 0.6)

	var barrier: Array[Transform3D] = []
	for i in range(10):
		var p := Vector3(-extent + 8.0 + i * 30.0, 0.14, -extent - 2.0)
		barrier.append(Transform3D(Basis.IDENTITY, p))
	_add_multimesh(_prop_root, "Barriers", _first_mesh(_scene(BARRIER_PATH)), barrier, 0.0, 160.0)
	for t in barrier:
		_add_box_collision(t.origin, Vector3(3.4, 1.0, 0.8), 0.5)


## Player-facing landmarks from the catalog, kept separate from the procedural shell.
## If a converted GLB is missing, the existing procedural city still builds normally.
func _build_catalog_landmarks() -> void:
	_add_catalog_landmark(
		"CivicCourthouseCatalog",
		CATALOG_COURTHOUSE_PATH,
		Vector3(78.0, 0.0, 58.0),
		0.72,
		PI,
		Vector3(24.0, 8.0, 20.0),
		5.0)
	_add_catalog_landmark(
		"EmergencyFireStationCatalog",
		CATALOG_FIRE_STATION_PATH,
		Vector3(-78.0, 0.0, -58.0),
		0.72,
		0.0,
		Vector3(24.0, 7.0, 18.0),
		4.5)


func _add_catalog_landmark(node_name: String, scene_path: String, pos: Vector3,
		uniform_scale: float, yaw: float, collision_size: Vector3, collision_y: float) -> void:
	if not ResourceLoader.exists(scene_path):
		push_warning("[District] catalog landmark unavailable: " + scene_path)
		return
	var packed := load(scene_path) as PackedScene
	if packed == null:
		push_warning("[District] catalog landmark could not load: " + scene_path)
		return
	var instance := packed.instantiate()
	instance.name = node_name
	instance.position = pos
	instance.rotation.y = yaw
	instance.scale = Vector3.ONE * uniform_scale
	instance.set_meta("wise_city_catalog_landmark", true)
	_static_root.add_child(instance)
	_add_box_collision(pos, collision_size * uniform_scale, collision_y * uniform_scale)
	print("[District] catalog landmark loaded: ", node_name)


func _add_box_collision(pos: Vector3, size: Vector3, y: float) -> void:
	var body := StaticBody3D.new()
	body.position = district_origin + pos + Vector3(0, y, 0)
	var cs := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = size
	cs.shape = shape
	body.add_child(cs)
	_prop_root.add_child(body)


func _build_markings() -> void:
	var extent := BLOCKS * PITCH * 0.5
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.93, 0.90, 0.78)
	mat.roughness = 0.7
	var dashes: Array[Transform3D] = []
	for i in range(BLOCKS + 1):
		var o := -extent + i * PITCH
		var x := -extent + 4.0
		while x < extent - 4.0:
			dashes.append(Transform3D(Basis.IDENTITY, Vector3(x, 0.10, o)))
			dashes.append(Transform3D(Basis(Vector3.UP, PI * 0.5), Vector3(o, 0.10, x)))
			x += 9.0
	var stripes: Array[Transform3D] = []
	for i in range(BLOCKS + 1):
		for j in range(BLOCKS + 1):
			var cx := -extent + i * PITCH
			var cz := -extent + j * PITCH
			for s in range(6):
				stripes.append(Transform3D(Basis.IDENTITY,
					Vector3(cx - 3.2 + s * 1.3, 0.11, cz + ROAD_W * 0.5 + 1.0)))
	var dm := BoxMesh.new()
	dm.size = Vector3(4.2, 0.03, 0.16)
	_add_multimesh(_inst_root, "RoadDashes", dm, dashes, 0.0, 220.0, mat)
	var sm := BoxMesh.new()
	sm.size = Vector3(0.7, 0.03, 2.6)
	_add_multimesh(_inst_root, "Crosswalks", sm, stripes, 0.0, 200.0, mat)


# ---------------------------------------------------------------- assets

func _scene(path: String) -> PackedScene:
	if _scenes.has(path):
		return _scenes[path]
	if not ResourceLoader.exists(path):
		push_warning("[District] missing asset: " + path)
		_scenes[path] = null
		return null
	var ps := load(path) as PackedScene
	_scenes[path] = ps
	return ps


## Cheap LOD mesh: snaps vertices to a grid and drops triangles that collapse.
## Keeps original materials and UVs so the result still reads as the same tree.
func _decimate(src: Mesh, grid: float) -> Mesh:
	if src == null:
		return null
	var out := ArrayMesh.new()
	var before := 0
	var after := 0
	for s in range(src.get_surface_count()):
		var arr := src.surface_get_arrays(s)
		var verts: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
		if verts.size() == 0:
			continue
		var norms: PackedVector3Array = arr[Mesh.ARRAY_NORMAL] if arr[Mesh.ARRAY_NORMAL] else PackedVector3Array()
		var uvs: PackedVector2Array = arr[Mesh.ARRAY_TEX_UV] if arr[Mesh.ARRAY_TEX_UV] else PackedVector2Array()
		var idx: PackedInt32Array = PackedInt32Array()
		if arr[Mesh.ARRAY_INDEX] != null:
			idx = arr[Mesh.ARRAY_INDEX]
		else:
			for i in range(verts.size()):
				idx.append(i)
		before += idx.size() / 3
		var cell := {}
		var nv := PackedVector3Array()
		var nn := PackedVector3Array()
		var nu := PackedVector2Array()
		var remap := PackedInt32Array()
		remap.resize(verts.size())
		for i in range(verts.size()):
			var v := verts[i]
			var key := Vector3i(int(round(v.x / grid)), int(round(v.y / grid)),
				int(round(v.z / grid)))
			if not cell.has(key):
				cell[key] = nv.size()
				nv.append(v)
				if norms.size() > i:
					nn.append(norms[i])
				if uvs.size() > i:
					nu.append(uvs[i])
			remap[i] = cell[key]
		var ni := PackedInt32Array()
		for t in range(0, idx.size() - 2, 3):
			var a := remap[idx[t]]
			var b := remap[idx[t + 1]]
			var c := remap[idx[t + 2]]
			if a == b or b == c or a == c:
				continue
			ni.append(a)
			ni.append(b)
			ni.append(c)
		after += ni.size() / 3
		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		for t in range(0, ni.size(), 3):
			for k in range(3):
				var vi := ni[t + k]
				if nn.size() > vi:
					st.set_normal(nn[vi])
				if nu.size() > vi:
					st.set_uv(nu[vi])
				st.add_vertex(nv[vi])
		st.index()
		st.generate_normals()
		var tmp := st.commit()
		if tmp.get_surface_count() == 0:
			continue
		var si := out.get_surface_count()
		out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, tmp.surface_get_arrays(0))
		out.surface_set_material(si, src.surface_get_material(s))
	print("[District] tree LOD: tris ", before, " -> ", after,
		" (", snappedf(100.0 * float(after) / maxf(1.0, float(before)), 0.1), "%)")
	return out


func _first_mesh(scene: PackedScene) -> Mesh:
	if scene == null:
		return null
	var inst := scene.instantiate()
	var found: Mesh = null
	for c in inst.find_children("*", "MeshInstance3D", true, false):
		var mi := c as MeshInstance3D
		if mi.mesh != null:
			found = mi.mesh
			break
	inst.free()
	return found


## Loads a saved Mesh resource (the decimated tree LOD).
func _lod_mesh(path: String) -> Mesh:
	if not ResourceLoader.exists(path):
		push_warning("[District] missing LOD mesh: " + path)
		return null
	return load(path) as Mesh


func _build_business_storefronts() -> void:
	# Reuse the imported modular facade kit for all nine individually addressable plots.
	var storefront_mesh := _build_shell(3, 2, 2, 0, 1)
	var plots := [
		{"key":"cafe_01", "type":"corner_cafe", "label":"WISE CAFE", "position":Vector3(36, 0, 36)},
		{"key":"cafe_02", "type":"corner_cafe", "label":"WISE CAFE", "position":Vector3(-36, 0, 36)},
		{"key":"cafe_03", "type":"corner_cafe", "label":"WISE CAFE", "position":Vector3(36, 0, -36)},
		{"key":"detail_01", "type":"auto_detail", "label":"AUTO DETAIL", "position":Vector3(-36, 0, -36)},
		{"key":"detail_02", "type":"auto_detail", "label":"AUTO DETAIL", "position":Vector3(84, 0, 12)},
		{"key":"detail_03", "type":"auto_detail", "label":"AUTO DETAIL", "position":Vector3(-84, 0, 12)},
		{"key":"market_01", "type":"market_store", "label":"CITY MARKET", "position":Vector3(84, 0, -12)},
		{"key":"market_02", "type":"market_store", "label":"CITY MARKET", "position":Vector3(-84, 0, -12)},
		{"key":"market_03", "type":"market_store", "label":"CITY MARKET", "position":Vector3(108, 0, 12)}
	]
	for plot in plots:
		var root := Node3D.new()
		root.name = "BusinessStorefront_" + str(plot["key"])
		root.position = district_origin + plot["position"]
		root.add_to_group("business_storefront")
		root.set_meta("business_location_key", str(plot["key"]))
		root.set_meta("business_key", str(plot["type"]))
		root.set_meta("store_name", str(plot["label"]))
		_static_root.add_child(root)
		var facade := MeshInstance3D.new()
		facade.name = "ModularCommercialFacade"
		facade.mesh = storefront_mesh
		root.add_child(facade)
		var sign := Label3D.new()
		sign.name = "StorefrontSign"
		sign.text = str(plot["label"])
		sign.position = Vector3(0, 5.35, 3.12)
		sign.rotation.y = PI
		sign.font_size = 42
		sign.pixel_size = 0.006
		sign.modulate = Color(0.94, 0.79, 0.43)
		sign.outline_size = 8
		root.add_child(sign)
		# Keep the entrance clear: collision is split into side, rear and front jambs.
		_add_store_collision(root, "SideLeft", Vector3(-4.48, 3.0, 0.0), Vector3(0.28, 6.0, 5.8))
		_add_store_collision(root, "SideRight", Vector3(4.48, 3.0, 0.0), Vector3(0.28, 6.0, 5.8))
		_add_store_collision(root, "RearWall", Vector3(0.0, 3.0, -2.92), Vector3(8.8, 6.0, 0.28))
		_add_store_collision(root, "FrontLeftJamb", Vector3(-3.25, 3.0, 2.92), Vector3(2.35, 6.0, 0.28))
		_add_store_collision(root, "FrontRightJamb", Vector3(3.25, 3.0, 2.92), Vector3(2.35, 6.0, 0.28))
		_build_business_interior(root, str(plot["type"]))
	print("[District] commercial storefront plots=", plots.size(), " interiors=", plots.size())


## V63.6: real CC0 bus shelters on the district sidewalks.
## The model's own bounds drive placement and collision so the prop is not
## represented by a visible primitive placeholder.


func _build_transit_shelters() -> void:
	const SHELTER_PATH := "res://assets/models/user_pack/costa_vista_cc0/models/props/bus_shelter.glb"
	var shelter_mesh := _first_mesh(_scene(SHELTER_PATH))
	if shelter_mesh == null:
		push_warning("[District] CC0 bus shelter model unavailable; skipping transit shelters")
		return
	var bounds := shelter_mesh.get_aabb()
	var horizontal := maxf(bounds.size.x, bounds.size.z)
	if horizontal <= 0.01 or bounds.size.y <= 0.01:
		push_warning("[District] bus shelter has invalid model bounds; skipping")
		return
	var scale_factor := clampf(3.8 / horizontal, 0.5, 2.0)
	var extent := BLOCKS * PITCH * 0.5
	var placed := 0
	for i in range(1, BLOCKS, 2):
		var road_x := -extent + i * PITCH
		var along_z := -extent + PITCH * (i + 0.5)
		for side in [-1.0, 1.0]:
			var shelter := Node3D.new()
			shelter.name = "TransitShelter_%02d_%s" % [i, "East" if side > 0.0 else "West"]
			shelter.position = district_origin + Vector3(road_x + side * (ROAD_W * 0.5 + 1.5), 0.14, along_z)
			shelter.rotation.y = -PI * 0.5 if side > 0.0 else PI * 0.5
			shelter.scale = Vector3.ONE * scale_factor
			shelter.set_meta("asset_license", "CC0 1.0 - Costa Vista 3D")
			_prop_root.add_child(shelter)
			var model := MeshInstance3D.new()
			model.name = "ImportedBusShelter"
			model.mesh = shelter_mesh
			model.position = Vector3(-bounds.position.x - bounds.size.x * 0.5,
				-bounds.position.y, -bounds.position.z - bounds.size.z * 0.5)
			shelter.add_child(model)
			var body := StaticBody3D.new()
			body.name = "ShelterCollision"
			var collision := CollisionShape3D.new()
			var shape := BoxShape3D.new()
			shape.size = bounds.size
			collision.shape = shape
			collision.position = Vector3(0.0, bounds.size.y * 0.5, 0.0)
			body.add_child(collision)
			shelter.add_child(body)
			placed += 1
	print("[District] imported CC0 transit shelters=", placed, " scale=", snappedf(scale_factor, 0.01))


func _add_store_collision(parent: Node3D, node_name: String, pos: Vector3, size: Vector3) -> void:
	var body := StaticBody3D.new()
	body.name = "StoreCollision_" + node_name
	body.position = pos
	var collision := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = size
	collision.shape = shape
	body.add_child(collision)
	parent.add_child(body)


func _add_business_asset(parent: Node3D, node_name: String, scene_path: String,
		pos: Vector3, yaw: float = 0.0, uniform_scale: float = 1.0) -> Node3D:
	var packed := _scene(scene_path)
	if packed == null:
		push_warning("[District] business interior asset unavailable: " + scene_path)
		return null
	var instance := packed.instantiate() as Node3D
	if instance == null:
		push_warning("[District] business interior asset is not Node3D: " + scene_path)
		return null
	instance.name = node_name
	instance.position = pos
	instance.rotation.y = yaw
	instance.scale = Vector3.ONE * uniform_scale
	instance.set_meta("business_interior_asset", true)
	parent.add_child(instance)
	return instance


func _build_business_interior(root: Node3D, business_type: String) -> void:
	# Flat floor surface (not a block primitive); all visible furnishings below are imported GLB assets.
	var floor_mesh := MeshInstance3D.new()
	floor_mesh.name = "InteriorFloor"
	var floor := PlaneMesh.new()
	floor.size = Vector2(8.45, 5.55)
	floor_mesh.mesh = floor
	var floor_material := StandardMaterial3D.new()
	floor_material.albedo_color = Color(0.43, 0.40, 0.35)
	floor_material.roughness = 0.82
	floor_mesh.material_override = _mats.get("concrete", floor_material)
	floor_mesh.position = Vector3(0, 0.23, 0)
	root.add_child(floor_mesh)

	var light := OmniLight3D.new()
	light.name = "InteriorWarmLight"
	light.position = Vector3(0, 4.8, -0.3)
	light.light_color = Color(1.0, 0.82, 0.61)
	light.light_energy = 1.15
	light.omni_range = 9.0
	root.add_child(light)

	var back_sign := Label3D.new()
	back_sign.name = "InteriorBrandSign"
	back_sign.position = Vector3(0, 2.5, -2.55)
	back_sign.rotation.y = PI
	back_sign.font_size = 26
	back_sign.pixel_size = 0.008
	back_sign.modulate = Color(0.95, 0.78, 0.43)
	root.add_child(back_sign)

	match business_type:
		"corner_cafe":
			back_sign.text = "WISE CAFE  •  COFFEE"
			_add_business_asset(root, "CafeTable_01",
				"res://assets/models/user_pack/costa_vista_cc0/models/props/cafe_table.glb",
				Vector3(-2.15, 0.25, 1.0), 0.0, 1.0)
			_add_business_asset(root, "CafeTable_02",
				"res://assets/models/user_pack/costa_vista_cc0/models/props/cafe_table.glb",
				Vector3(2.15, 0.25, 1.0), 0.0, 1.0)
			for table_x in [-2.15, 2.15]:
				for chair_z in [0.15, 1.85]:
					_add_business_asset(root, "CafeChair",
						"res://assets/models/user_pack/costa_vista_cc0/models/props/cafe_chair.glb",
						Vector3(table_x, 0.25, chair_z), PI if chair_z < 1.0 else 0.0, 1.0)

		"market_store":
			back_sign.text = "CITY MARKET  •  DAILY GOODS"
			# Keep the market uncluttered until purpose-built retail shelving and checkout GLBs are licensed and imported.
			_add_business_asset(root, "MarketVendingMachine",
				"res://assets/models/props/city_furniture/commerce/vending-machine.glb",
				Vector3(-3.0, 0.25, 0.8), 0.0, 0.9)
		"auto_detail":
			back_sign.text = "AUTO DETAIL  •  SERVICE BAY"
			# Existing project inventory has no verified car-lift or detailing-tool GLBs.
			# Use actual imported workshop/garage assets only; do not fake equipment with cubes.
			# Leave a clear service bay; no hotel trolley or office desk is misrepresented as workshop equipment.
