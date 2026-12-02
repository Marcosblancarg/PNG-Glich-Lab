"""
engine/effects_warp.py
New v2.0 geometric and warp distortion effects (vectorized NumPy).
"""

import numpy as np


def _factor(intensity: int) -> float:
    return max(0.0, min(1.0, intensity / 100.0))


def effect_wave_warp(arr, rng, nrng, intensity):
    """Sinusoidal liquid / signal wave distortion along X and Y axes."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    yy, xx = np.meshgrid(np.arange(h, dtype=np.float32), np.arange(w, dtype=np.float32), indexing="ij")

    amp_x = w * rng.uniform(0.015, 0.085) * f
    freq_x = rng.uniform(2.0, 12.0) * (2.0 * np.pi / max(1, h))
    phase_x = rng.uniform(0, 2.0 * np.pi)

    amp_y = h * rng.uniform(0.008, 0.055) * f
    freq_y = rng.uniform(1.5, 9.0) * (2.0 * np.pi / max(1, w))
    phase_y = rng.uniform(0, 2.0 * np.pi)

    # Secondary harmonic for organic interference
    amp_x2 = amp_x * rng.uniform(0.2, 0.5)
    freq_x2 = freq_x * rng.uniform(2.1, 4.3)

    nx = xx + amp_x * np.sin(yy * freq_x + phase_x) + amp_x2 * np.cos(yy * freq_x2)
    ny = yy + amp_y * np.sin(xx * freq_y + phase_y)

    xi = np.mod(np.round(nx).astype(np.int32), w)
    yi = np.mod(np.round(ny).astype(np.int32), h)
    return arr[yi, xi]


def effect_swirl_vortex(arr, rng, nrng, intensity):
    """Swirl / spiral vortex distortion at one or multiple centers."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()
    yy, xx = np.meshgrid(np.arange(h, dtype=np.float32), np.arange(w, dtype=np.float32), indexing="ij")

    n_vortices = rng.randint(1, 3 if f > 0.45 else 2)
    min_dim = float(min(h, w))

    src_x = xx.copy()
    src_y = yy.copy()

    for _ in range(n_vortices):
        cx = rng.uniform(0.2, 0.8) * w
        cy = rng.uniform(0.2, 0.8) * h
        radius = min_dim * rng.uniform(0.22, 0.55) * (0.5 + 0.6 * f)
        strength = rng.uniform(2.0, 7.5) * f * rng.choice([-1.0, 1.0])

        dx = src_x - cx
        dy = src_y - cy
        r = np.sqrt(dx * dx + dy * dy)
        mask = r < radius

        if np.any(mask):
            norm = (radius - r[mask]) / radius
            angle = strength * (norm ** 1.6)
            cos_a = np.cos(angle)
            sin_a = np.sin(angle)

            rx = dx[mask] * cos_a - dy[mask] * sin_a + cx
            ry = dx[mask] * sin_a + dy[mask] * cos_a + cy
            src_x[mask] = rx
            src_y[mask] = ry

    xi = np.clip(np.round(src_x).astype(np.int32), 0, w - 1)
    yi = np.clip(np.round(src_y).astype(np.int32), 0, h - 1)
    out = arr[yi, xi]
    return out


def effect_kaleidoscope(arr, rng, nrng, intensity):
    """Radial mirror / kaleidoscope symmetry with optional rotation."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    cy = h * rng.uniform(0.35, 0.65)
    cx = w * rng.uniform(0.35, 0.65)

    segments = rng.choice([4, 6, 8, 12])
    seg_angle = (2.0 * np.pi) / segments
    rot_offset = rng.uniform(0, 2.0 * np.pi)

    yy, xx = np.meshgrid(np.arange(h, dtype=np.float32) - cy, np.arange(w, dtype=np.float32) - cx, indexing="ij")
    r = np.sqrt(xx * xx + yy * yy)
    theta = np.mod(np.arctan2(yy, xx) + rot_offset, 2.0 * np.pi)

    # Fold angle into a single mirrored wedge
    wedge = np.mod(theta, seg_angle)
    wedge = np.where(wedge > seg_angle * 0.5, seg_angle - wedge, wedge)
    theta_new = wedge + rot_offset * 0.25

    sx = np.clip(np.round(cx + r * np.cos(theta_new)).astype(np.int32), 0, w - 1)
    sy = np.clip(np.round(cy + r * np.sin(theta_new)).astype(np.int32), 0, h - 1)
    kaleid = arr[sy, sx]

    # Blend with original if intensity < 75 for partial mirror overlay
    if f < 0.75:
        alpha = min(1.0, 0.35 + f * 0.85)
        return np.clip(arr.astype(np.float32) * (1.0 - alpha) + kaleid.astype(np.float32) * alpha, 0, 255).astype(np.uint8)
    return kaleid


def effect_shatter_glass(arr, rng, nrng, intensity):
    """Voronoi-style shattered glass / displaced polygonal shards."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    n_shards = max(6, int(rng.randint(10, 28) * (0.4 + 0.8 * f)))

    # Compute Voronoi cells on a fast coarse grid, then upscale indices with nearest neighbor
    grid_scale = max(1, max(h, w) // 220)
    gh = max(8, h // grid_scale)
    gw = max(8, w // grid_scale)

    gy, gx = np.meshgrid(np.arange(gh, dtype=np.float32), np.arange(gw, dtype=np.float32), indexing="ij")
    pts_y = nrng.uniform(0, gh, size=n_shards).astype(np.float32)
    pts_x = nrng.uniform(0, gw, size=n_shards).astype(np.float32)

    # Find nearest shard center per grid pixel
    best_dist = np.full((gh, gw), np.inf, dtype=np.float32)
    cell_grid = np.zeros((gh, gw), dtype=np.int32)
    for i in range(n_shards):
        d = (gy - pts_y[i]) ** 2 + (gx - pts_x[i]) ** 2
        closer = d < best_dist
        best_dist[closer] = d[closer]
        cell_grid[closer] = i

    # Upscale cell map to full resolution
    y_map = np.clip((np.arange(h) * gh) // h, 0, gh - 1)
    x_map = np.clip((np.arange(w) * gw) // w, 0, gw - 1)
    cells = cell_grid[y_map[:, None], x_map[None, :]]

    # Per-shard random displacement and subtle color shift
    max_shift = max(4, int(max(h, w) * 0.08 * f))
    dx_lut = nrng.integers(-max_shift, max_shift + 1, size=n_shards, dtype=np.int32)
    dy_lut = nrng.integers(-max_shift, max_shift + 1, size=n_shards, dtype=np.int32)

    yy, xx = np.meshgrid(np.arange(h, dtype=np.int32), np.arange(w, dtype=np.int32), indexing="ij")
    sx = np.clip(xx + dx_lut[cells], 0, w - 1)
    sy = np.clip(yy + dy_lut[cells], 0, h - 1)
    out = arr[sy, sx].copy()

    # Subtle glass crack highlight along shard borders
    edges = np.zeros((h, w), dtype=bool)
    edges[:, 1:] |= cells[:, 1:] != cells[:, :-1]
    edges[1:, :] |= cells[1:, :] != cells[:-1, :]
    glint = int(60 + 130 * f)
    out[edges] = np.clip(out[edges].astype(np.int16) + glint, 0, 255).astype(np.uint8)

    return out


def effect_fisheye_lens(arr, rng, nrng, intensity):
    """Optical fisheye barrel / CRT bulge or pinch distortion."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    cy = h * rng.uniform(0.4, 0.6)
    cx = w * rng.uniform(0.4, 0.6)

    yy, xx = np.meshgrid(
        (np.arange(h, dtype=np.float32) - cy) / (h * 0.5),
        (np.arange(w, dtype=np.float32) - cx) / (w * 0.5),
        indexing="ij",
    )

    r = np.sqrt(xx * xx + yy * yy)
    # Positive = barrel/bulge, negative = pinch
    k = rng.uniform(0.35, 1.35) * f * rng.choice([-1.0, 1.0])

    if k > 0:
        factor = 1.0 + k * (r * r)
        nx = xx / np.maximum(0.15, factor)
        ny = yy / np.maximum(0.15, factor)
    else:
        factor = 1.0 + (-k) * (r * r)
        nx = xx * factor
        ny = yy * factor

    sx = np.clip(np.round(nx * (w * 0.5) + cx).astype(np.int32), 0, w - 1)
    sy = np.clip(np.round(ny * (h * 0.5) + cy).astype(np.int32), 0, h - 1)
    return arr[sy, sx]


def effect_slice_jitter(arr, rng, nrng, intensity):
    """Diagonal or staircase angled slices with alternating displacement."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    yy, xx = np.meshgrid(np.arange(h, dtype=np.float32), np.arange(w, dtype=np.float32), indexing="ij")

    angle = rng.uniform(0.25, 1.35) * rng.choice([-1.0, 1.0])
    proj = xx * np.cos(angle) + yy * np.sin(angle)

    n_slices = max(4, int(rng.randint(6, 26) * (0.4 + 0.8 * f)))
    p_min, p_max = proj.min(), proj.max()
    slice_idx = np.clip(((proj - p_min) / max(1e-5, p_max - p_min) * n_slices).astype(np.int32), 0, n_slices - 1)

    max_shift = max(4, int(max(h, w) * 0.14 * f))
    offsets = nrng.integers(-max_shift, max_shift + 1, size=n_slices, dtype=np.int32).astype(np.float32)
    shift_map = offsets[slice_idx]

    # Shift perpendicular to the slice normal (along the cut line)
    nx = xx - shift_map * np.sin(angle)
    ny = yy + shift_map * np.cos(angle)

    xi = np.mod(np.round(nx).astype(np.int32), w)
    yi = np.mod(np.round(ny).astype(np.int32), h)
    return arr[yi, xi]
