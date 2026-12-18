extends RefCounted
## Adds licensed, individually authored furniture to faction interiors.
## Furniture is decorative; faction permissions and interaction points remain server-authoritative.
const ROOT := "res://assets/models/user_pack/vinish_interior_furniture/"

const LAYOUTS := {
	"police": [
		{"model":"gaming-chair","category":"chairs","position":Vector3(-12.0,4.25,-2.7),"yaw":PI},
		{"model":"director-chair","category":"chairs","position":Vector3(0.0,4.25,-2.7),"yaw":PI},
		{"model":"folding-chair","category":"chairs","position":Vector3(12.0,4.25,-2.7),"yaw":PI},
		{"model":"two-seat-sofa","category":"sofas","position":Vector3(-7.0,4.25,5.2),"yaw":PI},
		{"model":"recliner-sofa","category":"sofas","position":Vector3(7.0,4.25,5.2),"yaw":PI}
	],
	"army": [
		{"model":"ladder-back-chair","category":"chairs","position":Vector3(-11.0,4.0,-3.8),"yaw":PI},
		{"model":"windsor-chair","category":"chairs","position":Vector3(0.0,4.0,-3.8),"yaw":PI},
		{"model":"rocking-chair","category":"chairs","position":Vector3(11.0,4.0,-3.8),"yaw":PI},
		{"model":"camelback-sofa","category":"sofas","position":Vector3(-8.0,8.0,8.0),"yaw":PI},
		{"model":"mid-century-sofa","category":"sofas","position":Vector3(8.0,8.0,8.0),"yaw":PI}
	],
	"republican_guard": [
		{"model":"papasan-chair","category":"chairs","position":Vector3(-10.0,4.2,-3.2),"yaw":PI},
		{"model":"adirondack-chair","category":"chairs","position":Vector3(0.0,4.2,-3.2),"yaw":PI},
		{"model":"deck-chair","category":"chairs","position":Vector3(10.0,4.2,-3.2),"yaw":PI},
		{"model":"chaise-longue","category":"sofas","position":Vector3(-9.0,8.4,-8.0),"yaw":PI},
		{"model":"modular-sofa","category":"sofas","position":Vector3(9.0,8.4,-8.0),"yaw":PI}
	],
	"gang": [
		{"model":"director-chair","category":"chairs","position":Vector3(-4.2,0.0,-2.5),"yaw":PI},
		{"model":"gaming-chair","category":"chairs","position":Vector3(4.2,0.0,-2.5),"yaw":PI},
		{"model":"folding-chair","category":"chairs","position":Vector3(0.0,0.0,2.8),"yaw":PI},
		{"model":"two-seat-sofa","category":"sofas","position":Vector3(-3.8,0.0,4.2),"yaw":PI},
		{"model":"recliner-sofa","category":"sofas","position":Vector3(3.8,0.0,4.2),"yaw":PI}
	]
}

static func decorate_faction(root: Node3D, faction_id: String, offset: Vector3) -> int:
	if root == null:
		push_error("[FactionInteriorFurniture] Root is null")
		return 0
	var layout: Array = LAYOUTS.get(faction_id, [])
	if layout.is_empty():
		push_warning("[FactionInteriorFurniture] Unknown faction layout: " + faction_id)
		return 0
	var added := 0
	for item in layout:
		var model_id := str(item.model)
		var model_path := ROOT + str(item.category) + "/" + model_id + ".glb"
		var packed := load(model_path) as PackedScene
		if packed == null:
			push_error("[FactionInteriorFurniture] Missing or unimported licensed model: " + model_path)
			continue
		var instance := packed.instantiate()
		if not instance is Node3D:
			instance.queue_free()
			push_error("[FactionInteriorFurniture] Model root is not Node3D: " + model_path)
			continue
		var visual := instance as Node3D
		visual.name = "InteriorFurniture_" + model_id.replace("-", "_")
		visual.position = offset + item.position
		visual.rotation.y = float(item.yaw)
		visual.scale = Vector3.ONE * float(item.get("scale", 1.0))
		visual.set_meta("asset_provider", "vinish.dev")
		visual.set_meta("asset_license", "CC BY 4.0")
		visual.set_meta("asset_model_id", model_id)
		root.add_child(visual)
		added += 1
	if added != layout.size():
		push_warning("[FactionInteriorFurniture] %s: loaded %d/%d furniture models" % [faction_id, added, layout.size()])
	return added

static func get_layout_count(faction_id: String) -> int:
	return (LAYOUTS.get(faction_id, []) as Array).size()
