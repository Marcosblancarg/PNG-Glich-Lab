"""
engine/effects_analog.py
New v2.0 analog / optical / CRT hardware simulation effects (pure Pillow + NumPy).
"""

import numpy as np
from PIL import Image, ImageFilter


def _factor(intensity: int) -> float:
    return max(0.0, min(1.0, intensity / 100.0))


def _gaussian_blur_rgb(arr_uint8: np.ndarray, radius: float) -> np.ndarray:
    """Fast C-accelerated RGB Gaussian blur using Pillow."""
    img = Image.fromarray(arr_uint8)
    blurred = img.filter(ImageFilter.GaussianBlur(radius=max(0.1, float(radius))))
    return np.array(blurred, dtype=np.float32)


def effect_crt_phosphor(arr, rng, nrng, intensity):
    """Authentic CRT monitor simulation: RGB aperture grille, scanlines, vignette, slight glow."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.astype(np.float32)

    # 1. Subtle phosphor bloom
    sigma = max(0.6, 1.5 * f)
    glow = _gaussian_blur_rgb(arr, sigma)
    out = out * (1.0 - 0.25 * f) + np.maximum(out, glow * 1.15) * (0.25 * f)

    # 2. RGB aperture grille phosphor mask (repeating R-G-B vertical subpixel boost)
    mask = np.ones((1, w, 3), dtype=np.float32)
    mask_strength = 0.25 + 0.55 * f
    dim = 1.0 - mask_strength
    boost = 1.0 + mask_strength * 0.35

    cols = np.arange(w) % 3
    mask[0, cols == 0] = [boost, dim, dim]
    mask[0, cols == 1] = [dim, boost, dim]
    mask[0, cols == 2] = [dim, dim, boost]
    out *= mask

    # 3. Horizontal scanlines
    scan_pitch = rng.choice([2, 3, 4])
    scan_dim = 1.0 - (0.25 + 0.50 * f)
    scan_mask = np.ones((h, 1, 1), dtype=np.float32)
    scan_mask[::scan_pitch, 0, 0] = scan_dim
    out *= scan_mask

    # 4. CRT tube corner vignette
    yy = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    r2 = xx * xx + yy * yy
    vig = np.clip(1.0 - (0.18 + 0.42 * f) * (r2 ** 1.4), 0.15, 1.0)
    out *= vig[..., None]

    return np.clip(out, 0, 255).astype(np.uint8)


def effect_neon_bloom(arr, rng, nrng, intensity):
    """Extract highlights and add lush cyberpunk halation / neon glow."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    src = arr.astype(np.float32) / 255.0

    # Extract bright pixels above threshold
    threshold = max(0.25, 0.72 - 0.35 * f)
    lum = 0.299 * src[..., 0] + 0.587 * src[..., 1] + 0.114 * src[..., 2]
    hl_mask = np.clip((lum - threshold) / max(0.05, 1.0 - threshold), 0.0, 1.0)
    highlights_u8 = np.clip(src * hl_mask[..., None] * 255.0, 0, 255).astype(np.uint8)

    # Multi-scale bloom blur
    sigma = max(1.5, min(h, w) * (0.008 + 0.022 * f))
    blurred = _gaussian_blur_rgb(highlights_u8, sigma) / 255.0

    # Slight saturation/color tint boost on the halo
    tint = np.array([
        rng.uniform(0.85, 1.3),
        rng.uniform(0.85, 1.25),
        rng.uniform(0.9, 1.35),
    ], dtype=np.float32)
    blurred *= tint * (0.6 + 1.4 * f)

    # Screen blend: 1 - (1 - a) * (1 - b)
    screen = 1.0 - (1.0 - src) * (1.0 - np.clip(blurred, 0.0, 1.0))
    out = src * (1.0 - f) + screen * f
    return np.clip(out * 255.0, 0, 255).astype(np.uint8)


def effect_chromatic_radial(arr, rng, nrng, intensity):
    """Radial zoom chromatic aberration (scales R outward, B inward from focal point)."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    cx = w * rng.uniform(0.35, 0.65)
    cy = h * rng.uniform(0.35, 0.65)

    yy, xx = np.meshgrid(np.arange(h, dtype=np.float32) - cy, np.arange(w, dtype=np.float32) - cx, indexing="ij")

    spread = 0.015 + 0.11 * f
    scales = [1.0 - spread, 1.0, 1.0 + spread]
    if rng.random() < 0.5:
        scales = scales[::-1]

    out = np.empty_like(arr)
    for c, sc in enumerate(scales):
        if sc == 1.0:
            out[..., c] = arr[..., c]
        else:
            sx = np.clip(np.round(xx * sc + cx).astype(np.int32), 0, w - 1)
            sy = np.clip(np.round(yy * sc + cy).astype(np.int32), 0, h - 1)
            out[..., c] = arr[sy, sx, c]

    return out
