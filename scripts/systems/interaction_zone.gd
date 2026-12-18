extends Area3D
class_name InteractionZone
## Reusable world marker. Gameplay handlers subscribe to InteractionZones.zone_activated.

@export var zone_id: StringName = &"zone"
@export var zone_title: String = "تفاعل"
@export var action_key: StringName = &"open"
@export var required_faction: String = ""
@export_range(0, 13, 1) var minimum_rank: int = 0
@export var permission_key: String = ""
@export var activation_payload: Dictionary = {}
@export var zone_color: Color = Color("#0088FF")
@export var icon_text: String = "E"
@export var parking_style: bool = false
@export var detection_radius: float = 3.2

var _ring: MeshInstance3D
var _icon: Label3D
var _pulse_time := 0.0

func _ready() -> void:
    monitoring = true
    monitorable = true
    collision_layer = 0
    collision_mask = 1
    _ensure_collision()
    _build_marker()
    body_entered.connect(_on_body_entered)
    body_exited.connect(_on_body_exited)
    tree_exiting.connect(func(): InteractionZones.unregister_zone(self))

func _process(delta: float) -> void:
    _pulse_time += delta
    if is_instance_valid(_ring):
        _ring.rotation.y += delta * 0.45
        var material := _ring.get_active_material(0) as StandardMaterial3D
        if material != null:
            material.emission_energy_multiplier = 1.2 + 0.35 * sin(_pulse_time * 2.2)
    if is_instance_valid(_icon):
        _icon.position.y = 1.45 + sin(_pulse_time * 1.8) * 0.08

func _ensure_collision() -> void:
    var collision := get_node_or_null("CollisionShape3D") as CollisionShape3D
    if collision == null:
        collision = CollisionShape3D.new()
        collision.name = "CollisionShape3D"
        var sphere := SphereShape3D.new()
        sphere.radius = maxf(1.0, detection_radius)
        collision.shape = sphere
        add_child(collision)

func _build_marker() -> void:
    _ring = MeshInstance3D.new()
    _ring.name = "GlowRing"
    var torus := TorusMesh.new()
    torus.inner_radius = 0.78
    torus.outer_radius = 0.94
    torus.rings = 48
    torus.ring_segments = 12
    _ring.mesh = torus
    _ring.position.y = 0.08
    _ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    var material := StandardMaterial3D.new()
    material.albedo_color = zone_color
    material.emission_enabled = true
    material.emission = zone_color
    material.emission_energy_multiplier = 1.4
    material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    material.albedo_color.a = 0.94
    _ring.material_override = material
    add_child(_ring)

    _icon = Label3D.new()
    _icon.name = "FloatingIcon"
    _icon.text = icon_text
    _icon.font_size = 64
    _icon.pixel_size = 0.004
    _icon.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    _icon.modulate = zone_color
    _icon.position = Vector3(0, 1.45, 0)
    _icon.no_depth_test = true
    add_child(_icon)

    if parking_style:
        _add_parking_lines()

func _add_parking_lines() -> void:
    _add_line(Vector3(-1.35, 0.035, -2.15), Vector3(0.12, 0.07, 4.3))
    _add_line(Vector3(1.35, 0.035, -2.15), Vector3(0.12, 0.07, 4.3))
    _add_line(Vector3(0.0, 0.035, -2.15), Vector3(2.82, 0.07, 0.12))
    _add_line(Vector3(0.0, 0.035, 2.15), Vector3(2.82, 0.07, 0.12))

func _add_line(at: Vector3, dimensions: Vector3) -> void:
    var line := MeshInstance3D.new()
    var mesh := BoxMesh.new()
    mesh.size = dimensions
    line.mesh = mesh
    line.position = at
    var material := StandardMaterial3D.new()
    material.albedo_color = Color("#F4F7FA")
    material.emission_enabled = true
    material.emission = Color("#FFFFFF")
    material.emission_energy_multiplier = 0.25
    material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    line.material_override = material
    line.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    add_child(line)

func _on_body_entered(body: Node3D) -> void:
    if body.is_in_group("local_player") or body.is_in_group("local_player_vehicle"):
        InteractionZones.zone_entered(self)

func _on_body_exited(body: Node3D) -> void:
    if body.is_in_group("local_player") or body.is_in_group("local_player_vehicle"):
        InteractionZones.zone_exited(self)

func request_interaction() -> void:
    InteractionZones.activate_zone(self)
