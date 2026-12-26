"""Closed type-4 cuboid faces. Corner bits 0, 1, 2 select positive X, Y, Z."""

import struct


_TRIANGLE = struct.Struct("<4B3H3H")
_INCIDENCE = struct.Struct("<8H")


def encode_cuboid():
    """Return twelve outward triangles and the last triangle touching each vertex."""
    faces = []
    for axis in range(3):
        u, v = 1 << ((axis + 1) % 3), 1 << ((axis + 2) % 3)
        for side in (0, 1 << axis):
            # Reverse the basis on the negative face. The middle edge of
            # each triangle traverses the shared diagonal in opposite directions.
            b, c = (side | u, side | v) if side else (v, u)
            faces.extend(((side, b, c), (side | u | v, c, b)))
    edges = {}
    last = [0] * 8
    for i, face in enumerate(faces):
        for j, vertex in enumerate(face):
            last[vertex] = i
            edges[vertex, face[(j + 1) % 3]] = i
    polygons = bytearray()
    for a, b, c in faces:
        # Angle bytes for the directed edges AB, BC, CA, then polygon type.
        polygons.extend(_TRIANGLE.pack(127, 0, 127, 0, a, b, c, edges[b, a], edges[c, b], edges[a, c]))
    return bytes(polygons), _INCIDENCE.pack(*last)


def _read(value, size, label):
    try:
        data = memoryview(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid cuboid {label} buffer") from exc
    if data.nbytes != size:
        raise ValueError(f"Invalid cuboid {label} size")
    return data.tobytes()


def verify_cuboid(polygons, incidence):
    """Check topology independently of face order and the chosen quad diagonals."""
    data = _read(polygons, 12 * _TRIANGLE.size, "polygon")
    links = _read(incidence, _INCIDENCE.size, "incidence")
    rows = list(_TRIANGLE.iter_unpack(data))
    directed = {}
    last = [-1] * 8
    for i, row in enumerate(rows):
        if row[:4] != (127, 0, 127, 0):
            raise ValueError(f"Invalid cuboid edge angles or polygon type at {i}")
        a, b, c = row[4:7]
        if max(a, b, c) > 7 or a ^ b not in (1, 2, 4) or a ^ c not in (1, 2, 4) or b == c:
            raise ValueError(f"Invalid cuboid corners at {i}")
        # The two axis-aligned edges leave exactly one fixed coordinate.
        normal = 7 ^ (a ^ b) ^ (a ^ c)
        axis = normal.bit_length() - 1
        u, v = 1 << ((axis + 1) % 3), 1 << ((axis + 2) % 3)
        du = (b & u) - (a & u)
        dv = (b & v) - (a & v)
        cross = du * ((c & v) - (a & v)) - dv * ((c & u) - (a & u))
        if (cross > 0) != bool(a & normal):
            raise ValueError(f"Invalid cuboid winding at {i}")
        for j, edge in enumerate(((a, b), (b, c), (c, a))):
            if edge in directed:
                raise ValueError(f"Duplicate directed cuboid edge at {i}")
            directed[edge] = (i, row[7 + j])
            last[edge[0]] = i
    for (a, b), (i, neighbor) in directed.items():
        if directed.get((b, a)) != (neighbor, i):
            raise ValueError(f"Invalid cuboid edge neighbor at {i}")
    if _INCIDENCE.unpack(links) != tuple(last):
        raise ValueError("Invalid cuboid vertex incidence")
