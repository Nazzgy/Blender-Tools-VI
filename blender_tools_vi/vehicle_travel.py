"""Bound tyre/box clearance over a continuous range of yaw and vertical travel.

The test uses the authored wheel pivot in vehicle space. It makes no claim
about the steering rack, camber gain or the game's suspension solver.
"""

from dataclasses import replace
import math
import numpy as np

from .rig_layouts import WHEELS
from .vehicle_clearance import separation
from .vehicle_writer import require

FRONT = frozenset({"wheel_lf", "wheel_rf", "wheel_lf_inr", "wheel_rf_inr"})
_TOL = 0.00045


def steering_pivot(wheel, ancestors):
    """Use an authored steering axis only when it actually carries this wheel."""
    if wheel in FRONT:
        turn = "wheel_turn_" + wheel[6:8]
        if turn in ancestors:
            return turn
    return wheel


def _turn(wheel, pivot, angle):
    c, s = math.cos(angle), math.sin(angle)
    yaw = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    pose = wheel.world.astype(float).copy()
    pose[:3, :3] = yaw @ pose[:3, :3]
    pose[:3, 3] = pivot + yaw @ (pose[:3, 3] - pivot)
    return replace(wheel, world=pose)


def _loss(wheel, axis, half_angle, offset):
    """Upper bound on tyre support growth along a fixed world direction."""
    if not half_angle:
        return 0.0
    # Even collinear Blender float32 axes can yield a dot just below 1.
    # The radial support has a square-root singularity there.
    axis = axis / np.linalg.norm(axis)
    axle = wheel.world[:3, 0]
    axle = axle / np.linalg.norm(axle)
    width, _, radius = wheel.half
    reach = math.hypot(width, radius)
    chord = 2 * math.sin(half_angle / 2) * math.hypot(*axis[:2])
    # Bound the absolute dot product between the rotated axle and the
    # separating direction. Cylinder support peaks at width / reach.
    dot = min(1.0, abs(float(axis @ axle)))
    change = abs(axis[0] * axle[1] - axis[1] * axle[0]) * math.sin(half_angle)
    change += abs(float(axis[:2] @ axle[:2])) * (1 - math.cos(half_angle))
    peak = max(dot - change, min(dot + change, width / reach))

    def support(x):
        return width * x + radius * math.sqrt(max(0.0, 1 - x * x))

    if dot > 1 - 1e-8:
        return (offset + reach) * chord
    return offset * chord + min(reach * chord, max(0.0, support(peak) - support(dot)))


def _vertical(wheel, box, lo, hi, half_angle, offset):
    """Minimize over height, retaining a lower bound across the entire yaw interval."""
    tire = replace(wheel, world=wheel.world.copy())
    base = wheel.world[2, 3]
    travel = min(hi, max(lo, box.world[2, 3] - base))
    best = (math.inf, 0.0)
    lower = math.inf
    while True:
        tire.world[2, 3] = base + travel
        gap, axis = separation(tire, box)
        best = min(best, (gap, travel))
        bound = gap - _loss(tire, axis, half_angle, offset)
        # A supporting projection is affine in height. On the half-interval
        # away from the box it can only improve, even for an inclined axle.
        lower = min(lower, bound)
        if axis[2] > 0:
            lo = travel
        else:
            hi = travel
        penalty = max((lo - travel) * axis[2], (hi - travel) * axis[2])
        if penalty <= _TOL / 8:
            return best, min(lower, bound - penalty)
        travel = (lo + hi) / 2


def _wheel(wheel, pivot, boxes, limit, bump, droop):
    center = wheel.world[:3, 3]
    offset = np.linalg.norm(center[:2] - pivot[:2])
    reach = math.hypot(wheel.half[0], wheel.half[2])
    candidates = []
    for box in boxes:
        if box.bone == wheel.bone:
            continue
        # The enclosing sphere is only used to cull distant boxes.
        ext = np.abs(box.world[:3, :3]) @ box.half
        delta = np.abs(box.world[:3, 3] - pivot)
        delta[2] = abs(box.world[2, 3] - center[2] - (bump - droop) / 2) - (bump + droop) / 2
        candidates.append((float(np.max(delta - ext)) - reach - offset, box))
    best = math.inf
    lower = math.inf
    hit = None
    for broad, box in sorted(candidates, key=lambda pair: pair[0]):
        if broad >= best - _TOL:
            lower = min(lower, broad)
            break
        intervals = [(0.0, limit)]
        if limit:
            # Start with both stops, but also search for contact in between.
            intervals.extend([(-limit, 0.0), (limit, 0.0)])
        while intervals:
            angle, half = intervals.pop()
            turned = _turn(wheel, pivot, angle)
            (distance, height), bound = _vertical(turned, box, -droop, bump, half, offset)
            if distance < best:
                best = distance
                hit = box.name, angle, height
            if bound >= best - _TOL or half == 0:
                lower = min(lower, bound)
            else:
                half /= 2
                intervals.extend([(angle - half, half), (angle + half, half)])
    result = dict(
        bone=wheel.bone,
        shape=wheel.name,
        nearest_shape=None,
        clearance_m=None,
        lower_bound_m=None,
        steer_deg=None,
        travel_m=None,
    )
    if hit:
        name, angle, height = hit
        if -0.00001 <= best < 0:
            best = 0.0
        result.update(
            nearest_shape=name,
            clearance_m=float(best),
            lower_bound_m=float(lower),
            steer_deg=math.degrees(angle),
            travel_m=float(height),
        )
    return result


def sweep(chassis, steer_limit, bump, droop):
    """Test front steering and vertical travel of each tyre against the other owners' boxes."""
    require(
        all(math.isfinite(x) and x >= 0 for x in (steer_limit, bump, droop))
        and steer_limit <= math.pi / 2 + 1e-7
        and max(bump, droop) <= 2,
        "Invalid steering or suspension test range",
    )

    def rigid_pose(shape):
        # Remove residual shear left by a float32 world-to-local round trip.
        pose = shape.world.astype(float).copy()
        u, _, vt = np.linalg.svd(pose[:3, :3])
        pose[:3, :3] = u @ vt
        return replace(shape, world=pose)

    boxes = [rigid_pose(c) for c in chassis.shapes if c.kind == 3]
    results = []
    for w in chassis.shapes:
        if w.kind != 8 or w.bone not in WHEELS:
            continue
        parent = chassis.joints[chassis.ids[w.bone]].parent
        ancestors = []
        while parent >= 0:
            joint = chassis.joints[parent]
            ancestors.append(joint.name)
            parent = joint.parent
        name = steering_pivot(w.bone, ancestors)
        pivot = chassis.joints[chassis.ids[name]].world[:3, 3]
        limit = min(steer_limit, math.pi / 2) if w.bone in FRONT else 0.0
        info = _wheel(rigid_pose(w), pivot, boxes, limit, bump, droop)
        info["pivot"] = name
        results.append(info)
    return results
