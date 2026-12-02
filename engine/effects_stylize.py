"""
engine/effects_stylize.py
New v2.0 retro, dithering, thermal/duotone, and neon-edge stylize effects (pure NumPy).
"""

import numpy as np


def _factor(intensity: int) -> float:
    return max(0.0, min(1.0, intensity / 100.0))


# 4x4 Bayer threshold matrix normalized to [-0.5, 0.5]
BAYER_4X4 = (
    np.array([
        [0, 8, 2, 10],
        [12, 4, 14, 6],
        [3, 11, 1, 9],
        [15, 7, 13, 5],
    ], dtype=np.float32) / 16.0 - 0.5
)

RETRO_PALETTES = {
    "gameboy": np.array([[15, 56, 15], [48, 98, 48], [139, 172, 15], [155, 188, 15]], dtype=np.uint8),
    "cyber_cm": np.array([[8, 6, 20], [88, 12, 110], [255, 0, 102], [0, 243, 255]], dtype=np.uint8),
    "amber_crt": np.array([[12, 6, 0], [92, 44, 0], [204, 112, 0], [255, 206, 72]], dtype=np.uint8),
    "mac_1bit": np.array([[10, 12, 16], [238, 244, 248]], dtype=np.uint8),
    "cga": np.array([[0, 0, 0], [0, 255, 255], [255, 0, 255], [255, 255, 255]], dtype=np.uint8),
    "synthwave": np.array([[16, 8, 42], [116, 18, 156], [255, 42, 128], [255, 224, 66]], dtype=np.uint8),
}


def effect_dither_retro(arr, rng, nrng, intensity):
    """Ordered Bayer 4x4 dithering onto curated retro palettes."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    pal_name = rng.choice(list(RETRO_PALETTES.keys()))
    palette = RETRO_PALETTES[pal_name]
    n_levels = len(palette)

    # Pixel scale for chunky retro dither when intensity is high
    scale = 1 if f < 0.45 else (2 if f < 0.8 else 3)
    if scale > 1:
        small = arr[::scale, ::scale]
    else:
        small = arr

    sh, sw, _ = small.shape
    lum = (0.299 * small[..., 0] + 0.587 * small[..., 1] + 0.114 * small[..., 2]).astype(np.float32) / 255.0

    # Tile Bayer matrix across image
    bayer = np.tile(BAYER_4X4, (sh // 4 + 1, sw // 4 + 1))[:sh, :sw]
    spread = 0.25 + 0.45 * f
    dithered = np.clip(lum + bayer * spread, 0.0, 1.0)
    idx = np.clip(np.round(dithered * (n_levels - 1)).astype(np.int32), 0, n_levels - 1)
    mapped = palette[idx]

    if scale > 1:
        mapped = np.repeat(np.repeat(mapped, scale, axis=0), scale, axis=1)[:h, :w]

    if f < 0.55:
        mix = 0.45 + f
        return np.clip(arr.astype(np.float32) * (1.0 - mix) + mapped.astype(np.float32) * mix, 0, 255).astype(np.uint8)
    return mapped


GRADIENT_MAPS = {
    "thermal": np.array([
        [8, 4, 38],
        [92, 12, 130],
        [218, 36, 78],
        [255, 162, 12],
        [255, 252, 200],
    ], dtype=np.float32),
    "cyber_duo": np.array([
        [6, 10, 28],
        [0, 110, 165],
        [0, 243, 255],
        [255, 0, 115],
        [255, 240, 248],
    ], dtype=np.float32),
    "toxic_acid": np.array([
        [8, 12, 10],
        [40, 10, 95],
        [0, 210, 90],
        [210, 255, 20],
        [255, 255, 255],
    ], dtype=np.float32),
    "infrared": np.array([
        [5, 16, 40],
        [14, 140, 160],
        [240, 40, 80],
        [255, 210, 220],
    ], dtype=np.float32),
    "solarize": np.array([
        [15, 15, 35],
        [255, 45, 120],
        [10, 220, 240],
        [255, 230, 0],
        [30, 0, 80],
    ], dtype=np.float32),
}


def effect_duotone_thermal(arr, rng, nrng, intensity):
    """Map luminance to extreme thermal, infrared, acid, cyberpunk duotone, or solarize gradients."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    stops = GRADIENT_MAPS[rng.choice(list(GRADIENT_MAPS.keys()))]
    n_stops = len(stops)

    lum = (0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]).astype(np.float32) / 255.0
    pos = np.clip(lum * (n_stops - 1), 0.0, n_stops - 1.0001)
    idx0 = pos.astype(np.int32)
    idx1 = np.minimum(idx0 + 1, n_stops - 1)
    frac = (pos - idx0)[..., None]

    mapped = stops[idx0] * (1.0 - frac) + stops[idx1] * frac
    mix = min(1.0, 0.30 + 0.75 * f)
    out = arr.astype(np.float32) * (1.0 - mix) + mapped * mix
    return np.clip(out, 0, 255).astype(np.uint8)


def effect_edge_neon(arr, rng, nrng, intensity):
    """Sobel edge detection glowing in neon colors (wireframe or blended overlay)."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    gray = (0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]).astype(np.float32)
    p = np.pad(gray, 1, mode="edge")
    gx = (p[:-2, 2:] + 2.0 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2.0 * p[1:-1, :-2] + p[2:, :-2])
    gy = (p[2:, :-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2.0 * p[:-2, 1:-1] + p[:-2, 2:])
    mag = np.hypot(gx, gy)
    max_mag = float(mag.max())
    if max_mag > 1e-5:
        mag = mag / max_mag

    # Boost contrast on edges
    edge = np.clip((mag ** 0.7) * (1.3 + 1.2 * f), 0.0, 1.0)

    neon_colors = [
        np.array([0, 243, 255], dtype=np.float32),   # Cyan
        np.array([255, 0, 110], dtype=np.float32),   # Magenta
        np.array([0, 255, 120], dtype=np.float32),   # Acid Green
        np.array([255, 230, 0], dtype=np.float32),   # Cyber Yellow
        np.array([180, 60, 255], dtype=np.float32),  # Neon Violet
    ]
    c1 = rng.choice(neon_colors)
    c2 = rng.choice(neon_colors)

    # Gradient across X for dual-tone neon wireframe
    h, w, _ = arr.shape
    t = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]
    edge_rgb = edge[..., None] * (c1 * (1.0 - t) + c2 * t)

    # Either pure dark neon wireframe or glowing edges added over original
    if rng.random() < 0.45 * f:
        dark_bg = arr.astype(np.float32) * max(0.08, 0.35 * (1.0 - f))
        out = dark_bg + edge_rgb * 1.15
    else:
        out = arr.astype(np.float32) * (1.0 - 0.35 * f) + edge_rgb * (0.65 + 0.55 * f)

    return np.clip(out, 0, 255).astype(np.uint8)
