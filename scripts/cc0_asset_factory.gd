extends RefCounted
## Loads checksum-verified CC0 GLBs as fitted scene props.
## The caller supplies real-world target bounds; imported collision proxies are disabled.
const FITTER := preload("res://scripts/user_material_fitter.gd")
const ROOT := "res://assets/models/external/cc0_mint/"

static func add_model(parent: Node3D, category: String, asset_id: String,
        position: Vector3, target_size: Vector3, yaw: float = 0.0) -> Node3D:
    if not is_instance_valid(parent):
        return null
    var safe_category := category.strip_edges().to_lower()
    var safe_id := asset_id.strip_edges().to_lower()
    if safe_category not in ["buildings", "furniture", "medical"]:
        push_warning("[CC0Assets] Rejected unknown category: " + safe_category)
        return null
    if safe_id.is_empty() or safe_id.contains("/") or safe_id.contains(".."):
        push_warning("[CC0Assets] Rejected unsafe asset id.")
        return null
    var path_root := "res://assets/models/external/cc0_mint/"
    if safe_category == "medical":
        path_root = "res://assets/models/external/mint_cc0/"
    var path := path_root + safe_category + "/" + safe_id + ".glb"
    var fitted: Node3D = FITTER.create_fitted(path, position, target_size, yaw)
    if not is_instance_valid(fitted):
        push_warning("[CC0Assets] Missing or invalid GLB: " + path)
        return null
    fitted.name = "CC0_" + safe_category + "_" + safe_id.replace("-", "_")
    fitted.set_meta("asset_source", path)
    fitted.set_meta("asset_license", "CC0 1.0")
    fitted.set_meta("asset_origin", "Mint free 3D models")
    fitted.set_meta("asset_category", safe_category)
    fitted.add_to_group("world_cc0_" + safe_category)
    parent.add_child(fitted)
    return fitted
