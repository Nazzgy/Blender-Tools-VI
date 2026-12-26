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


def compression_stages(base, q, nodes):
    """Check all four stored poses of the author's axis-aligned body cage.

    Each plane must stay planar, and neighbouring planes must stay in order.
    If no interval expands, trilinear interpolation on this separable grid
    cannot lengthen an edge, including edges that cross cell boundaries.
    """
    root = base.ptr(q + 256)
    require(root + 128 <= base.end, "Truncated compression table")
    stats = []
    previous = [1.0, 1.0, 1.0]
    last_inset = 0.0
    for level in range(4):
        field = root + 64 + 16 * level
        require(base.u(field) == base.u(field + 4) == len(nodes), "Invalid compression stage size")
        start = base.ptr(field + 8)
        require(start + 16 * len(nodes) <= base.end, "Truncated compression stage")
        layer = base.array(start, "<f4", 4 * len(nodes)).reshape(-1, 4)[:, :3]
        require(np.isfinite(layer).all(), "Nonfinite compression stage")
        scales = []
        for axis in range(3):
            rest, indices, inverse = np.unique(
                nodes[:, axis], return_index=True, return_inverse=True
            )
            posed = layer[indices, axis]
            require(
                len(rest) >= 2 and np.array_equal(posed[inverse], layer[:, axis]),
                "Nonplanar compression stage",
            )
            scale = np.diff(posed.astype(float)) / np.diff(rest.astype(float))
            require(
                np.all((scale > 0) & (scale <= 1.00001)), "Inverted or stretched compression cell"
            )
            require(
                posed[0] >= rest[0]
                and posed[-1] <= rest[-1]
                and np.all(scale <= previous[axis] + 1e-5),
                "Invalid compression progression",
            )
            previous[axis] = scale
            scales.extend(scale)
        inset = float(nodes[:, 1].max() - layer[:, 1].max())
        require(inset > last_inset, "Missing front compression progression")
        last_inset = inset
        stats.append(
            dict(min_scale=float(min(scales)), max_scale=float(max(scales)), front_inset_m=inset)
        )
    return stats


def check_label(r, draw):
    """The terminating NUL must also belong to the virtual section."""
    require(draw + 240 <= r.end, "Truncated deformation label pointer")
    start = r.ptr(draw + 232)
    require(
        start + 5 <= r.end and r.data[start : start + 5] == b"skel\0", "Invalid deformation label"
    )


def _array(r, field, count, stride):
    require(
        field + 16 <= r.end
        and 0 < count <= 65535
        and r.u(field + 8) == count * 65537
        and not r.u(field + 12),
        "Invalid deformation array count",
    )
    start = r.ptr(field)
    require(start + count * stride <= r.end, "Truncated deformation array")
    return start


def read_regions(base, q, bones):
    """Resolve all cell ranges and drive the passive nodes from the root once."""
    require(q + 312 <= base.end, "Truncated deformation header")
    panel_count = base.u(q + 16)
    count = 1 + 2 * panel_count
    require(
        panel_count <= 2
        and not any(base.data[q + 24 : q + 32])
        and list(base.array(q, "I", 5)) == [675, len(bones), count, 1 + panel_count, panel_count],
        "Invalid deformation header",
    )
    start = _array(base, q + 48, count, 22)
    regions = base.array(start, "<u2", 11 * count).reshape(-1, 11).astype(int)
    root_n, root_c = map(int, regions[0, [2, 4]])
    require(
        list(regions[0]) == [7, 3, root_n, 0, root_c, 0, 0, 65535, 0, 65535, 65535],
        "Invalid root region",
    )
    n, c = base.u(q + 72, "H"), base.u(q + 104, "H")
    pos = _array(base, q + 64, n, 12)
    nodes = base.array(pos, "<f4", n * 3).reshape(-1, 3)
    pos = _array(base, q + 96, c, 32)
    cells = base.array(pos, "<u2", c * 16).reshape(-1, 16)[:, :8]
    require(np.isfinite(nodes).all() and c <= 32768, "Invalid cage topology")
    noff = coff = 0
    hinges = set()
    for i, row in enumerate(regions):
        _, _, nn, start_n, nc, start_c, joint, _, _, _, pair = row
        require(
            nn >= 8
            and nc > 0
            and start_n == noff
            and start_c == coff
            and noff + nn <= n
            and coff + nc <= c,
            "Invalid region span",
        )
        ids = cells[coff : coff + nc].astype(int)
        require(
            np.all((ids >= noff) & (ids < noff + nn))
            and np.all(np.diff(np.sort(ids, axis=1), axis=1) > 0),
            "Cell references duplicate corners or another region",
        )
        if i:
            primary = i <= panel_count
            mate = i + panel_count if primary else i - panel_count
            require(
                0 < joint < len(bones)
                and bones[joint][0] in {"bonnet", "boot"}
                and list(row)
                == [40 if primary else 49, 2, nn, noff, nc, coff, joint, 0, 65535, 65535, mate],
                "Invalid panel region",
            )
            if primary:
                require(joint not in hinges, "Duplicate panel hinge")
                hinges.add(joint)
            else:
                other = regions[pair]
                a, b = other[3], other[5]
                require(
                    other[6] == joint
                    and other[2] == nn
                    and other[4] == nc
                    and np.array_equal(nodes[a : a + nn], nodes[noff : noff + nn])
                    and np.array_equal(cells[b : b + nc].astype(int) - a, ids - noff),
                    "Mismatched panel pair",
                )
        noff += nn
        coff += nc
    require((noff, coff) == (n, c), "Incomplete cage coverage")
    lookup = base.array(_array(base, q + 80, c, 2), "H", c)
    require(
        np.array_equal(lookup[:root_c], np.arange(root_c)) and np.all(lookup[root_c:] == 65535),
        "Unexpected panel distance field",
    )
    extra = _array(base, q + 296, count, 120)
    require(not any(base.data[extra : extra + count * 120]), "Unexpected region data")
    delta = np.zeros_like(nodes)
    front = nodes[:root_n, 1].max()
    delta[:root_n, 1] = np.where(nodes[:root_n, 1] == front, -0.05, 0.0)
    if panel_count:
        start = _array(base, q + 112, n - root_n, 8)
        links = base.array(start, "<u2", 4 * (n - root_n)).reshape(-1, 4)
        actual = interpolate(links, nodes[:root_n], cells[:root_c])
        require(
            np.max(np.linalg.norm(actual - nodes[root_n:], axis=1)) < 0.00005,
            "Invalid panel parent coordinates",
        )
        for i in range(1, 1 + panel_count):
            nn, a = regions[i, 2:4]
            b = regions[i + panel_count, 3]
            require(
                np.array_equal(
                    links[a - root_n : a - root_n + nn], links[b - root_n : b - root_n + nn]
                ),
                "Mismatched panel mappings",
            )
        delta[root_n:] = interpolate(links, delta[:root_n], cells[:root_c])
    else:
        require(not any(base.data[q + 112 : q + 128]), "Unexpected child bindings")
    return regions, nodes, cells, delta


def _check_region_cells(indices, region):
    require(
        np.all((indices >= region[5]) & (indices < region[5] + region[4])),
        "Deformation cells outside the owner's region",
    )


def render_tables(base, q, nodes, cells, bones, regions):
    """Reconstruct the Base render rows from the physics tables alone."""
    require(base.u(232, "Q"), "Missing deformation render map")
    at = base.ptr(232)
    require(at + 208 <= base.end and base.u(at) == 1001, "Invalid deformation render map")
    require(base.u(at + 4, "H") == base.u(q + 20, "H"), "Unpaired deformation tables")
    rows = 2 + len(nodes) + len(cells)
    for field, count, stride in ((16, rows, 16), (32, len(bones), 8), (48, len(regions), 8)):
        _array(base, at + field, count, stride)
    packed = base.ptr(at + 16)
    require(
        list(base.array(packed, "I", 8))
        == [
            len(bones),
            len(regions),
            len(nodes),
            len(cells),
            2,
            2 + len(nodes),
            0xFFFFFFFF,
            0xFFFFFFFF,
        ],
        "Invalid deformation row offsets",
    )
    points = base.array(packed + 32, "f", 4 * len(nodes)).reshape(-1, 4)
    corners = base.array(packed + 32 + 16 * len(nodes), "H", 8 * len(cells)).reshape(-1, 8)
    require(np.array_equal(points, nodes[:, [0, 1, 2, 0]]), "Render nodes differ from rest nodes")
    require(np.array_equal(corners, cells), "Render cells differ from physics cells")
    ranges = base.ptr(at + 48)
    for i, region in enumerate(regions):
        require(
            list(base.array(ranges + i * 8, "H", 4))
            == [region[0] >> 3 & 1, region[10], region[4], region[5]],
            "Invalid body cell range",
        )
    joints = base.ptr(at + 32)
    markers = _array(base, q + 32, len(bones), 48)
    primary = {row[6]: i for i, row in enumerate(regions) if row[0] == 40}
    for i, (_, parent, *_) in enumerate(bones):
        flags, _, owner, root = base.array(markers + 48 * i, "H", 4).astype(int)
        if i in primary:
            require(
                (flags, parent, owner, root) == (1031, 0, 0, primary[i]),
                "Invalid panel hinge marker",
            )
        elif parent in primary and bones[i][0] == bones[parent][0] + "_mesh":
            require(
                (flags, owner, root) == (3, regions[primary[parent], 10], 65535),
                "Invalid panel mesh marker",
            )
        else:
            require(root == (65535 if i else 0), "Invalid deformation marker root")
        if flags & 512:
            body = first = 65535
        else:
            body = root if root != 65535 else owner
            require(body < len(regions), "Invalid joint region")
            if regions[body, 0] & 8:
                body = regions[body, 10]
            first = regions[body, 5]
        expected = [body, first, root, parent & 65535]
        require(
            list(base.array(joints + i * 8, "H", 4)) == expected, "Invalid deformation joint row"
        )
    return rows, base.u(at + 6, "H")


def inspect_tier(r, slot, bones, nodes, cells, displacement, regions):
    require(r.skeleton(r.ptr(24)) == bones, "Tiers have different skeletons or rest positions")
    stats = dict(triangles=0, cell_vertices=0, rigid_vertices=0, max_error_m=0.0, max_shift_m=0.0)
    panels = {bones[row[6]][0]: row for row in regions if row[0] == 49}
    stats.update(
        panel_vertices=0,
        panel_max_shift_m=0.0,
        panels={key: dict(vertices=0, max_shift_m=0.0) for key in panels},
    )
    rear_of_front_cells = np.unique(nodes[: regions[0, 2], 1])[-2]
    lst = r.ptr(r.ptr(24) + 80 + 8 * slot)
    for m in r.pointers(lst, r.u(lst + 8, "H")):
        for g in r.pointers(m + 8, r.u(m + 54, "H")):
            pts, triangles, streams = r.mesh(g)
            ids = streams[20][:, 0]
            records = wr.deformation_records(r, g)
            require(
                len(pts) == len(records) == len(ids) > 0
                and (ids == ids[0]).all()
                and ids[0] < len(bones),
                "Invalid geometry owner",
            )
            stats["triangles"] += len(triangles)
            owner, parent = bones[ids[0]][:2]
            panel = owner.removesuffix("_mesh")
            if panel in panels:
                region = panels[panel]
                require(
                    (ids[0] if owner == panel else parent) == region[6], "Wrong panel vertex owner"
                )
            elif owner in {"chassis", "bodyshell", "chassis_lowlod"} or (
                r.u(240, "Q") and owner in {"windscreen", "windscreen_r"}
            ):
                region = regions[0]
            else:
                wr.check_deformation(records, pts, ids[0])
                stats["rigid_vertices"] += len(pts)
                continue
            _check_region_cells(records[:, 0], region)
            actual = interpolate(records, nodes, cells)
            error = float(np.linalg.norm(pts - actual, axis=1).max())
            require(error < 0.00005, "Body vertices disagree with the Base cage")
            delta = interpolate(records, displacement, cells)[:, 1]
            require(np.all((delta >= -0.050001) & (delta <= 1.0e-7)), "Invalid front displacement")
            peak = float(-delta.min())
            if panel in panels:
                # Panel bricks can straddle the front root-plane boundary.
                # They interpolate the propagated motion of their own corners.
                part = stats["panels"][panel]
                part["vertices"] += len(pts)
                part["max_shift_m"] = max(part["max_shift_m"], peak)
                stats["panel_vertices"] += len(pts)
                stats["panel_max_shift_m"] = max(stats["panel_max_shift_m"], peak)
            else:
                unaffected = pts[:, 1] < rear_of_front_cells - 0.00005
                require(
                    np.all(np.abs(delta[unaffected]) < 1.0e-7),
                    "Displacement leaked outside the front cells",
                )
            stats["max_shift_m"] = max(stats["max_shift_m"], peak)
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
    regions, nodes, cells, delta = read_regions(base, q, bones)
    root_n, root_c = map(int, regions[0, [2, 4]])
    solver = _array(base, q + 240, 1, 360)
    points_at = _array(base, solver, root_n, 16)
    bricks = _array(base, solver + 80, root_c, 44)
    require(
        np.array_equal(
            base.array(bricks, "<u2", root_c * 22).reshape(-1, 22)[:, :8], cells[:root_c]
        ),
        "Solver cells differ from root geometry",
    )
    hinges = base.u(solver + 136, "H")
    require(base.u(solver + 251, "B") == int(hinges > 0), "Invalid solver hinge flag")
    stages = compression_stages(base, q, nodes[:root_n])
    render_rows, render_id = render_tables(base, q, nodes, cells, bones, regions)
    points = base.array(points_at, "<f4", root_n * 4).reshape(-1, 4)
    require(
        np.array_equal(nodes[:root_n], points[:, :3]) and (points[:, 3] > 0).all(),
        "Solver rest mismatch",
    )
    mass = float((1 / points[:, 3].astype(float)).sum())
    require(np.isclose(mass, base.u(base.ptr(16) + 76, "f")), "Solver and rigid masses disagree")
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
                base.u(anchor, "H") & 1 and base.u(anchor + 8, "H") < root_c,
                f"Unbound deformation chain: {bones[head][0]}",
            )
        if flags & 1 or name in {"engine", "overheat", "fuel_tank"}:
            record = base.array(at + 8, "H", 4).reshape(1, 4)
            owner = base.u(at + 4, "H")
            require(owner < len(regions), "Invalid marker cell owner")
            _check_region_cells(record[:, 0], regions[owner])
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
        draw = r.ptr(24)
        require(draw + 260 <= r.end, "Truncated drawable cell map")
        require(
            (r is base or not r.u(232, "Q"))
            and r.u(draw + 200) == 1
            and r.u(draw + 256) == (render_id << 16) | 1,
            "Mismatched deformation cell map across LODs",
        )
        check_label(r, draw)
        for slot, name in enumerate(lods):
            levels[name] = inspect_tier(r, slot, bones, nodes, cells, delta, regions)
    return dict(
        model=stem,
        nodes=len(nodes),
        cells=len(cells),
        root_nodes=root_n,
        root_cells=root_c,
        hinges=hinges,
        render_map_rows=render_rows,
        compression_stages=stages,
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
