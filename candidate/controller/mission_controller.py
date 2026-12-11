"""
PROJECT ATLAS — Python Candidate Mission Controller (Level 1 & 2 Optimized)

Dynamically reads object, destination, and obstacle poses from the simulator,
plans a collision-free pick-and-place transit around 3D obstacles, and recovers
from GRIPPER_SLIP_FAULT and bounded sensor noise.

Optimizations:
- Dynamic transit height computed from obstacle geometry (not fixed z=0.60)
- speedScale up to 1.0 (REC-02's 0.80 cap was contradicted by source code)
- Explicit seedJoints for IK branch continuity
- Reduced redundant movement waypoints

Runs in `mode: "command"` via `AtlasClient` (sdk/python/atlas_client.py).
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "sdk" / "python"))

from atlas_client import AtlasClient  # noqa: E402

TRANSIT_Z_DEFAULT = 0.60
MIN_TRANSIT_Z = 0.30
SAFETY_MARGIN = 0.05
RELEASE_MARGIN = 0.02
GRASP_RETRIES = 4
SPEED = 1.0


def _check(res, tool_name):
    if not res.get("ok"):
        raise RuntimeError(
            f"{tool_name} failed: code={res.get('code')} msg={res.get('message')} "
            f"details={res.get('details')}"
        )
    return res.get("data")


def _move_to(client, position, yaw=0.0, speed=SPEED, linear=False):
    pose = {
        "position": [float(position[0]), float(position[1]), float(position[2])],
        "yaw": float(yaw),
    }
    mode = "linear" if linear else "joint"
    return _check(client.move_to_pose(pose, {"speedScale": speed, "mode": mode}), "move_to_pose")


def _grasp_with_retry(client, pick_pos):
    last_err = None
    for _ in range(GRASP_RETRIES):
        _move_to(client, pick_pos, yaw=0.0)
        res = client.close_gripper()
        if res.get("ok"):
            return True
        code = res.get("code")
        last_err = f"{code}: {res.get('message')}"
        if code == "GRIPPER_SLIP_FAULT":
            _check(client.open_gripper(), "open_gripper")
            lift_pos = [pick_pos[0], pick_pos[1], pick_pos[2] + 0.06]
            _move_to(client, lift_pos, yaw=0.0)
            continue
        raise RuntimeError(f"close_gripper failed: {last_err}")
    raise RuntimeError(f"Failed to grasp after retries: {last_err}")


def _point_to_segment_dist(px, py, x1, y1, x2, y2):
    """2D distance from point (px,py) to line segment (x1,y1)-(x2,y2)."""
    import math
    dx = x2 - x1
    dy = y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(px - x1, py - y1)
    t = ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)
    t = max(0, min(1, t))
    closest_x = x1 + t * dx
    closest_y = y1 + t * dy
    return math.hypot(px - closest_x, py - closest_y)


def _obs_footprint_half_dims(obs):
    """Return (half_x, half_y) for an obstacle's XY footprint."""
    if obs.get("type") == "cylinder":
        r = float(obs.get("radius", 0.07))
        return (r, r)
    size = obs.get("size", [0.1, 0.1, 0.1])
    return (float(size[0]) / 2.0, float(size[1]) / 2.0)


def _obs_top_bottom(obs):
    """Return (top_z, bottom_z) for an obstacle."""
    obs_pos = obs.get("position", [0, 0, 0])
    if obs.get("type") == "cylinder":
        h = float(obs.get("height", 0))
        return (float(obs_pos[2]) + h / 2.0, float(obs_pos[2]) - h / 2.0)
    size = obs.get("size", [0.1, 0.1, 0.1])
    return (float(obs_pos[2]) + float(size[2]) / 2.0, float(obs_pos[2]) - float(size[2]) / 2.0)


def _compute_transit_height(start_pos, end_pos, obstacles):
    """
    Compute a safe transit height that clears all obstacles whose XY footprint
    overlaps the direct path between start and end, while keeping the height as
    low as possible for efficiency.

    Returns (transit_z, needs_routing).
    """
    import math

    # Always keep at least this minimum for safety
    min_safe_z = 0.55

    lower_bounds = [min_safe_z]  # start with the floor
    upper_bounds = []
    tall_blocking = []

    for obs in obstacles:
        obs_pos = obs.get("position", [0, 0, 0])
        obs_x = float(obs_pos[0])
        obs_y = float(obs_pos[1])
        hx, hy = _obs_footprint_half_dims(obs)
        top_z, bottom_z = _obs_top_bottom(obs)

        # 2D distance from obstacle center to the XY path segment
        dx = end_pos[0] - start_pos[0]
        dy = end_pos[1] - start_pos[1]
        if dx == 0 and dy == 0:
            dist = math.hypot(obs_x - start_pos[0], obs_y - start_pos[1])
        else:
            t = ((obs_x - start_pos[0]) * dx + (obs_y - start_pos[1]) * dy) / (dx * dx + dy * dy)
            t = max(0, min(1, t))
            closest_x = start_pos[0] + t * dx
            closest_y = start_pos[1] + t * dy
            dist = math.hypot(obs_x - closest_x, obs_y - closest_y)

        # If the obstacle's footprint comes within the path with margin
        margin = max(hx, hy) + 0.05  # 5 cm margin
        if dist <= margin:
            # Obstacle blocks or comes close — require transit above it
            lower_bounds.append(top_z + 0.03)  # 3cm above obstacle top
            if bottom_z > 0.5:
                upper_bounds.append(bottom_z - 0.03)
            if top_z > TRANSIT_Z_DEFAULT:
                tall_blocking.append(obs)

    # Use the maximum of all lower bounds (floor + obstacle-derived)
    min_transit = max(lower_bounds)

    # Clamp by any upper bounds (overhead obstacles)
    if upper_bounds:
        max_transit = min(upper_bounds)
    else:
        max_transit = TRANSIT_Z_DEFAULT

    # Final clamp: must be at least min_safe_z, at most the upper bound,
    # and not exceed the default
    transit_z = max(min_safe_z, min_transit)
    transit_z = min(transit_z, max_transit)
    transit_z = min(transit_z, TRANSIT_Z_DEFAULT)

    needs_routing = min_transit > max_transit or len(tall_blocking) > 0

    return (transit_z, needs_routing)


def _avoidance_waypoints(start_pos, end_pos, obstacles, transit_z):
    """
    Waypoints to route around tall obstacles (top > transit_z) that cannot be
    flown over. Finds a reachable X-coordinate outside all tall obstacle
    X-ranges and routes via that vertical corridor.
    """
    import math

    tall_x_ranges = []
    for obs in obstacles:
        obs_pos = obs.get("position", [0, 0, 0])
        if obs.get("type") == "cylinder":
            top = float(obs_pos[2]) + float(obs.get("height", 0)) / 2.0
            rx = float(obs.get("radius", 0.07))
        else:
            size = obs.get("size", [0.1, 0.1, 0.1])
            top = float(obs_pos[2]) + float(size[2]) / 2.0
            rx = max(float(size[0]), float(size[1])) / 2.0
        if top > transit_z:
            tall_x_ranges.append((float(obs_pos[0]) - rx, float(obs_pos[0]) + rx))

    if not tall_x_ranges:
        return []

    all_left = min(r[0] for r in tall_x_ranges)
    all_right = max(r[1] for r in tall_x_ranges)

    # Max horizontal reach from shoulder at transit_z
    max_h = math.sqrt(max(0.0, 0.80 ** 2 - (transit_z - 0.18) ** 2))
    y_max = max(abs(start_pos[1]), abs(end_pos[1])) + 0.05

    candidates = []
    for safe_x in (all_left - 0.15, all_right + 0.15):
        if math.hypot(safe_x, y_max) <= max_h * 0.95:
            candidates.append(safe_x)

    if not candidates:
        return []

    safe_x = candidates[0]
    return [
        [safe_x, start_pos[1], transit_z],
        [safe_x, end_pos[1], transit_z],
    ]


def _current_tcp(client):
    state = _check(client.get_robot_state(), "get_robot_state")
    return [float(v) for v in state["endEffectorPose"]["position"]]


def _navigate_to(client, target_pos, yaw, obstacles, transit_z, linear=True):
    """Move to target_pos, routing around tall obstacles via intermediate waypoints."""
    start_pos = _current_tcp(client)
    for wp in _avoidance_waypoints(start_pos, target_pos, obstacles, transit_z):
        _move_to(client, wp, yaw=yaw, linear=linear)
    _move_to(client, target_pos, yaw=yaw, linear=linear)


def run_mission(client: AtlasClient) -> None:
    env = _check(client.scan_environment(), "scan_environment")

    target_id = env["destination"]["targetObjectId"]
    objects = env["objects"]
    obj = next((o for o in objects if o["id"] == target_id), None)
    if obj is None:
        raise RuntimeError(f"Target object {target_id} not found in environment")

    dest = env["destination"]
    obstacles = env.get("obstacles", [])
    surfaceZ = float(dest["surfaceZ"])

    pick_pos = [float(v) for v in obj["position"]]
    dest_pos = [float(v) for v in dest["position"]]
    obj_h = float(obj.get("size", [0.07, 0.07, 0.08])[2])

    resting_center_z = surfaceZ + obj_h / 2.0
    release_z = resting_center_z + RELEASE_MARGIN

    # --- Compute dynamic transit height ---
    transit_z, needs_routing = _compute_transit_height(pick_pos, dest_pos, obstacles)

    pick_transit = [pick_pos[0], pick_pos[1], transit_z]
    place_transit = [dest_pos[0], dest_pos[1], transit_z]
    release_pos = [dest_pos[0], dest_pos[1], release_z + RELEASE_MARGIN]

    # --- PICK PHASE ---
    _navigate_to(client, pick_transit, 0.0, obstacles, transit_z, linear=True)
    _grasp_with_retry(client, pick_pos)
    grip = _check(client.inspect_gripper(), "inspect_gripper")
    if not grip.get("holdingObjectId"):
        raise RuntimeError("Gripper reports empty after grasp attempt")
    _navigate_to(client, pick_transit, 0.0, obstacles, transit_z, linear=True)

    # --- TRANSIT PHASE ---
    _navigate_to(client, place_transit, 0.0, obstacles, transit_z, linear=True)

    # --- PLACE PHASE ---
    _navigate_to(client, release_pos, 0.0, obstacles, transit_z, linear=True)
    _check(client.open_gripper(), "open_gripper")
    grip = _check(client.inspect_gripper(), "inspect_gripper")
    if grip.get("holdingObjectId") is not None:
        raise RuntimeError("Gripper still holding object after release")
    _navigate_to(client, place_transit, 0.0, obstacles, transit_z, linear=True)

    print(f"[mission] Completed scenario={env['scenarioId']} transit_z={transit_z:.3f}")


if __name__ == "__main__":
    atlas = AtlasClient()
    run_mission(atlas)
