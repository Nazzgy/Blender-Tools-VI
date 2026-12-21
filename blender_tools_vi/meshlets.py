"""Build bounded, rigid Raptor meshlets in input order without reducing the model."""

import struct
import numpy as np


def partition(faces):
    """Split at whole meshlets before either of the 16-bit list offsets wraps."""
    unique, local, spans, refs, tris = {}, {}, [], [], []
    total = used = 0
    for face in faces.tolist():
        if len(tris) == 128 or len(local) + sum(i not in local for i in set(face)) > 128:
            spans.append((refs, tris))
            used += len(refs)
            local, refs, tris = {}, [], []
            if used + 128 > 65535 or total + 128 > 65535:
                yield np.fromiter(unique, dtype=np.int32), flat(spans), spans
                unique, spans = {}, []
                total = used = 0
        tri = []
        for i in face:
            if i not in local:
                local[i] = len(refs)
                refs.append(unique.setdefault(i, len(unique)))
            tri.append(local[i])
        tris.append(tri)
        total += 1
    if tris:
        spans.append((refs, tris))
        yield np.fromiter(unique, dtype=np.int32), flat(spans), spans


def flat(spans):
    return np.concatenate([np.asarray(refs, dtype=np.int32)[tris] for refs, tris in spans])


def encode(positions, spans, bone):
    """The extra u16 after the reference list names the common bone of a rigid cluster."""
    words = []
    indices = []
    desc = bytearray()
    for i, (refs, faces) in enumerate(spans):
        assert 1 <= len(faces) <= 128 and 1 <= len(refs) <= 128 and i < 2048
        pts = positions[refs].astype(float)
        origin = np.floor((pts.max(0) + pts.min(0)) * 8).astype(int)
        radius = np.linalg.norm(pts - origin / 16, axis=1).max()
        half = np.float16(radius)
        if float(half) < radius:
            half = np.nextafter(half, np.float16(np.inf))
        x, y, z = map(int, origin + 2048)
        assert min(x, y, z) >= 0 and max(x, y, z) < 4096
        desc.extend(
            struct.pack(
                "<HeHHII",
                len(refs) - 1 | ((len(faces) - 1) << 7),
                float(half),
                len(indices),
                len(words),
                x | (y << 12),
                z,
            )
        )
        words.extend((i << 21) | (c << 14) | (b << 7) | a for a, b, c in faces)
        indices.extend(refs)
    n = len(spans)
    assert 0 < len(words) <= 65535 and 0 < len(indices) <= 65535
    data = bytearray(
        struct.pack("<III", 0xC0000000 | (0x20000 if bone > 255 else 0) | n, len(words), len(indices))
    )
    data.extend(desc)
    data.extend(np.asarray(words, dtype="<u4").tobytes())
    data.extend(np.asarray(indices, dtype="<u2").tobytes())
    data.extend(struct.pack("<H", bone) * n)
    data.extend(bytes((-len(data)) % 16))
    return data


def cross(points):
    return np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])


def quantized(points, faces):
    """24/24/16 bit positions. Check orientation after float32 decode, including slivers."""
    ref = cross(points[faces])
    active = np.any(ref != 0, axis=1)
    lo = points.min(0)
    extent = np.maximum(np.ptp(points, axis=0), 0.001)
    scale = np.array([16777215, 16777215, 65535])
    for phase in (0.0, 0.25, 0.5, 0.75, 1.3, 1.75, 2.1, 2.4):
        lower = lo.copy()
        lower[2] -= phase * extent[2] / 65535
        step = (extent + lo - lower) / scale
        q = np.rint((points - lower) / step).astype(np.int64)
        low = lower.astype("<f4")
        step = step.astype("<f4")

        def bad(rows):
            p = (q[faces[rows]].astype("f") * step + low).astype(float)
            return active[rows] & ((cross(p) * ref[rows]).sum(1) <= 0)

        damaged = np.flatnonzero(bad(slice(None)))
        for face in damaged:
            if not bad([face])[0]:
                continue
            for j in faces[face]:
                rows = np.flatnonzero((faces == j).any(1))
                if not active[rows].all():
                    continue
                orig = q[j].copy()
                for d in (1, -1, 2, -2, 4, -4, 8, -8, 16, -16, 32, -32, 64, -64, 128, -128, 256, -256):
                    for axis in (2, 1, 0):
                        q[j] = orig
                        if not 0 <= orig[axis] + d <= scale[axis] or abs(d * step[axis]) > 0.00012:
                            continue
                        q[j, axis] += d
                        if not bad(rows).any():
                            break
                    else:
                        continue
                    break
                else:
                    q[j] = orig
                    continue
                break
        if not bad(slice(None)).any():
            decoded = q.astype("f") * step + low
            assert np.allclose(points, decoded, atol=0.0002, rtol=0)
            x, y, z = q.astype("<u8").T
            words = (x << 8) | (y & 255) | ((y & 0xFFFF00) << 24) | (z << 48)
            return low, step, words, decoded
    raise ValueError("No safe quantization grid for these faces")
