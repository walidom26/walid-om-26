"""V85 server-enforced civilian job GPS waypoint contracts."""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend" / "app" / "main.py"
WORLD = ROOT / "scripts" / "world_expansion.gd"


def assignments():
    tree = ast.parse(BACKEND.read_text(encoding="utf-8"))
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in {
                    "JOB_CATALOG_V22", "JOB_STAGE_WAYPOINTS_V22"
                }:
                    found[target.id] = ast.literal_eval(node.value)
    return found


def functions():
    tree = ast.parse(BACKEND.read_text(encoding="utf-8"))
    return {
        node.name: node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def test_every_generic_civilian_job_has_one_waypoint_per_stage():
    values = assignments()
    catalog = values["JOB_CATALOG_V22"]
    routes = values["JOB_STAGE_WAYPOINTS_V22"]
    # Street racing is deliberately excluded: it has a dedicated weekly race
    # course and cannot be advanced through the generic civilian-job endpoint.
    assert set(routes) == set(catalog) - {"street_racer"}
    for job_id, route in routes.items():
        assert len(route) == len(catalog[job_id][6]), job_id
        for waypoint in route:
            assert waypoint["name"]
            assert isinstance(waypoint["x"], (int, float))
            assert isinstance(waypoint["z"], (int, float))


def test_waypoints_are_grounded_in_the_current_world():
    world = WORLD.read_text(encoding="utf-8")
    routes = assignments()["JOB_STAGE_WAYPOINTS_V22"]
    for job_id, route in routes.items():
        for point in route:
            x, z = float(point["x"]), float(point["z"])
            if x == 125.0 and z == -125.0:
                # Old Market is row 1 / column 2: center (0,-250) plus
                # the authored park offset (125,125).
                assert '["West Residential", "Arts Quarter", "Old Market"' in world
                assert "var park_center := center + Vector3(125.0, -0.03, 125.0)" in world
                continue
            x_text = str(int(x)) if x.is_integer() else str(x)
            z_text = str(int(z)) if z.is_integer() else str(z)
            pattern = rf"Vector3\(\s*{re.escape(x_text)}(?:\.0)?\s*,\s*[^,]+,\s*{re.escape(z_text)}(?:\.0)?\s*\)"
            assert re.search(pattern, world), f"{job_id}: {point['name']} ({x}, {z})"


def test_job_progress_requires_a_fresh_server_pose_inside_the_waypoint_radius():
    source = ast.unparse(functions()["v22_job_progress"])
    assert "_v22_current_world_position(account.id)" in source
    assert "math.hypot" in source
    assert "JOB_STAGE_WAYPOINT_RADIUS_V22" in source
    assert "fresh_world_pose_required" in source
    assert "raise HTTPException(409" in source


def test_world_pose_is_bound_to_the_authenticated_live_session_and_fresh():
    source = ast.unparse(functions()["_v22_current_world_position"])
    assert "live_world.by_account" in source
    assert "live_world.rooms" in source
    assert "entry.get('ws') is not ws" in source
    assert "live_world.last_pose" in source
    assert "JOB_STAGE_POSE_MAX_AGE_SECONDS_V22" in source


def test_street_racing_cannot_use_generic_job_progress():
    source = BACKEND.read_text(encoding="utf-8")
    assert 'if jid=="street_racer":' in source
    assert 'if run.job_id=="street_racer":' in source
    assert "JOB_STAGE_WAYPOINTS_V22" in source
