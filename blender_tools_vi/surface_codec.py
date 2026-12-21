"""Encode Blender images for 4 KiB tiled, embedded 2D vehicle textures."""

import numpy as np

from . import textures, vehicle_texture


def _bc4(plane):
    """Eight interpolated samples, with the highest endpoint first."""
    h, w = plane.shape
    v = plane.reshape(h // 4, 4, w // 4, 4).transpose(0, 2, 1, 3).reshape(-1, 16).astype("i")
    lo, hi = v.min(1), v.max(1)
    span = np.maximum(1, hi - lo)
    k = ((hi[:, None] - v) * 7 + span[:, None] // 2) // span[:, None]
    k = np.where(k == 7, 1, np.where(k == 0, 0, k + 1)).astype("<u8")
    bits = (k << np.arange(0, 48, 3, dtype="<u8")).sum(1, dtype="<u8")
    words = (bits << 16) | (lo.astype("<u8") << 8) | hi.astype("<u8")
    return words.view("B").reshape(h // 4, w // 4, 8)


def _blocks(pixels, fmt):
    if fmt == 83:
        return np.concatenate((_bc4(pixels[:, :, 0]), _bc4(255 - pixels[:, :, 1])), axis=2)
    rgb = vehicle_texture._bc1(pixels[:, :, :3])
    if fmt in (77, 78):
        return np.concatenate((_bc4(pixels[:, :, 3]), rgb), axis=2)
    return rgb


def reduce_level(a, normal=False, srgb=False):
    height, width = a.shape[:2]
    sy, sx = min(2, height), min(2, width)
    src = a.astype("f") / 255
    if srgb:
        rgb = src[:, :, :3]
        rgb[:] = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    dst = src.reshape(height // sy, sy, width // sx, sx, 4).mean(axis=(1, 3))
    if normal:
        n = dst[:, :, :3] * 2 - 1
        dst[:, :, :3] = 0.5 + 0.5 * n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-8)
    if srgb:
        dst[:, :, :3] = to_srgb(dst[:, :, :3])
    return np.rint(dst * 255).clip(0, 255).astype("B")


def to_srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)


def encode(image, fmt):
    if image.ndim != 3 or image.shape[2] != 4 or image.dtype != np.uint8:
        raise ValueError("Expected top-down RGBA bytes")
    if fmt not in (71, 72, 77, 78, 83):
        raise ValueError("Expected BC1, BC3 or BC5")
    if fmt in (71, 72) and np.any(image[:, :, 3] != 255):
        raise ValueError("BC1 cannot preserve alpha. Use BC3.")
    h, w = image.shape[:2]
    if min(w, h) < 1 or max(w, h) > 4096 or w & (w - 1) or h & (h - 1):
        raise ValueError(f"Expected power-of-two dimensions up to 4096, got {w}x{h}")
    mips = max(1, max(w, h).bit_length() - 2)
    order = textures.tile(textures.BC[fmt], 1)
    th, tw = order.shape
    tail = next((i for i in range(mips) if max(1, w >> i) <= 2 * tw and max(1, h >> i) <= 4 * th), mips)
    levels, total = textures.layout(w, h, fmt, 1, mips, tail)
    raw = bytearray(total)
    for level, (w, h, x, y, unit, ox, oy, length, start) in enumerate(levels):
        if level:
            image = reduce_level(image, fmt == 83, fmt in (72, 78))
        padded = np.pad(image, ((0, 4 * y - h), (0, 4 * x - w), (0, 0)), mode="edge")
        dst = np.frombuffer(raw, "B", length, start).reshape(-1, unit)
        # Bound peak encoder scratch space even for 4K paint.
        for j in range(0, y, 32):
            rows = min(y - j, 32)
            yy, xx = np.indices((rows, x))
            yy += oy + j
            xx += ox
            at = ((yy // th) * ((x + tw - 1) // tw) + xx // tw) * tw * th + order[yy % th, xx % tw]
            dst[at] = _blocks(padded[j * 4 : (j + rows) * 4], fmt)
    return mips, tail, bytes(raw)
