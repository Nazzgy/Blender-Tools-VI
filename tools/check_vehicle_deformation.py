"""Check a template-free three-ZFT set without Blender, source files or a game.

The front plane is displaced in memory to probe the interpolation. This is
a geometry check, not an impact simulation or a vehicle health prediction.
"""

import argparse
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blender_tools_vi import vehicle_writer as wr
from blender_tools_vi.vehicle_writer import require


def interpolate(records, nodes, cells):
    """Reconstruct by multiplying the eight weights, independently of Grid.decode."""
    require((records[:, 0] < len(cells)).all(), "Invalid deformation cell index")
    weights = records[:, 1:].astype(float) / 65535
    result = np.zeros((len(weights), 3))
    for corner in range(8):
        coeff = np.ones(len(weights))
        for axis, bit in enumerate((4, 2, 1)):
            u = weights[:, axis]
            coeff *= u if corner & bit else 1 - u
        result += nodes[cells[records[:, 0], corner]] * coeff[:, None]
    return result


def inspect_tier(r, slot, bones, nodes, cells, displacement):
    require(r.skeleton(r.ptr(24)) == bones, "Tiers have different skeletons or rest positions")
    stats = dict(triangles=0, cell_vertices=0, rigid_vertices=0, max_error_m=0.0, max_shift_m=0.0)
    rear_of_front_cells = np.unique(nodes[:, 1])[-2]
    lst = r.ptr(r.ptr(24) + 80 + 8 * slot)
    for m in r.pointers(lst, r.u(lst + 8, "H")):
        for g in r.pointers(m + 8, r.u(m + 54, "H")):
            pts, triangles, streams = r.mesh(g)
            ids = streams[20][:, 0]
            records = wr.deformation_records(r, g)
            require(
                len(pts) == len(records) and (ids == ids[0]).all() and ids[0] < len(bones),
                "Invalid geometry owner",
            )
            stats["triangles"] += len(triangles)
            if bones[ids[0]][0] not in {"chassis", "bodyshell", "chassis_lowlod"}:
                wr.check_deformation(records, pts, ids[0])
                stats["rigid_vertices"] += len(pts)
                continue
            actual = interpolate(records, nodes, cells)
            error = float(np.linalg.norm(pts - actual, axis=1).max())
            require(error < 0.00005, "Body vertices disagree with the Base cage")
            delta = interpolate(records, displacement, cells)[:, 1]
            require(np.all((delta >= -0.050001) & (delta <= 1.0e-7)), "Invalid front displacement")
            unaffected = pts[:, 1] < rear_of_front_cells - 0.00005
            require(np.all(np.abs(delta[unaffected]) < 1.0e-7), "Displacement leaked outside the front cells")
            stats["max_shift_m"] = max(stats["max_shift_m"], float(-delta.min()))
            stats["max_error_m"] = max(stats["max_error_m"], error)
            stats["cell_vertices"] += len(pts)
    return stats


def inspect(folder, stem):
    wr.check_id(stem)
    base = wr.read_resource((folder / (stem + ".zft")).read_bytes())
    wr.identity(base, stem)
    require(base.u(160, "Q"), "Base has no deformation grid")
    q = base.ptr(160)
    bones = base.skeleton(base.ptr(24))
    require(base.u(q + 4) == len(bones) and base.u(q + 8) == 1, "Expected one authored cage")
    nodes = base.array(base.ptr(q + 64), "<f4", 3 * base.u(q + 72, "H")).reshape(-1, 3)
    cells = base.array(base.ptr(q + 96), "<u2", 16 * base.u(q + 104, "H")).reshape(-1, 16)[:, :8]
    require(len(nodes) >= 8 and len(cells) and cells.max() < len(nodes), "Invalid cage topology")
    solver = base.ptr(q + 240)
    require(base.u(solver + 8, "H") == len(nodes), "Node count mismatch")
    points = base.array(base.ptr(solver), "<f4", len(nodes) * 4).reshape(-1, 4)
    require(np.array_equal(nodes, points[:, :3]) and (points[:, 3] > 0).all(), "Solver rest mismatch")
    mass = float((1 / points[:, 3].astype(float)).sum())
    require(np.isclose(mass, base.u(base.ptr(16) + 76, "f")), "Solver and rigid masses disagree")
    delta = np.zeros_like(nodes)
    delta[nodes[:, 1] == nodes[:, 1].max(), 1] = -0.05
    poses = base.ptr(q + 32)
    require(base.u(q + 40, "H") == len(bones), "Missing marker poses")
    markers = {}
    for i, (name, parent, *_) in enumerate(bones):
        at = poses + 48 * i
        flags = base.u(at, "H")
        require(base.u(at + 2, "h") == parent and -1 <= parent < i, "Invalid marker parent")
        if flags & 512:
            # Follow the serialized parent table independently of the writer.
            head = i
            while bones[head][1] >= 0 and base.u(poses + 48 * bones[head][1], "H") & 512:
                head = bones[head][1]
                require(0 <= head < i and -1 <= bones[head][1] < head, "Invalid marker chain")
            anchor = poses + 48 * head
            require(
                base.u(anchor, "H") & 1 and base.u(anchor + 8, "H") < len(cells),
                f"Unbound deformation chain: {bones[head][0]}",
            )
        if flags & 1 or name in {"engine", "overheat", "fuel_tank"}:
            record = base.array(at + 8, "H", 4).reshape(1, 4)
            measured = interpolate(record, nodes, cells)[0]
            require(
                np.linalg.norm(measured - base.array(at + 16, "f", 3)) < 0.00005,
                f"Deformation marker is out of place: {name}",
            )
            if name in {"engine", "overheat", "fuel_tank"}:
                markers[name] = float(interpolate(record, delta, cells)[0, 1])
    levels = {}
    for suffix, lods in wr.BODIES:
        r = base if suffix == ".zft" else wr.read_resource((folder / (stem + suffix)).read_bytes())
        wr.identity(r, stem + suffix[:-4])
        require(r is base or not r.u(160, "Q"), "Unexpected secondary deformation cage")
        for slot, name in enumerate(lods):
            levels[name] = inspect_tier(r, slot, bones, nodes, cells, delta)
    return dict(
        model=stem,
        nodes=len(nodes),
        cells=len(cells),
        mass=mass,
        levels=levels,
        front_plane_probe_m=-0.05,
        marker_displacements_m=markers,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("stem")
    args = parser.parse_args()
    print(json.dumps(inspect(args.folder, args.stem), indent=2))
