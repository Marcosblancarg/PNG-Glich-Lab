"""
engine/effects_classic.py
The 18 original glitch effects, repaired and properly calibrated to scale with intensity (0-100).
"""

import numpy as np
from PIL import Image, ImageEnhance

try:
    RESAMPLE_LANCZOS = Image.Resampling.LANCZOS
    RESAMPLE_NEAREST = Image.Resampling.NEAREST
except AttributeError:
    RESAMPLE_LANCZOS = Image.LANCZOS
    RESAMPLE_NEAREST = Image.NEAREST


def _factor(intensity: int) -> float:
    return max(0.0, min(1.0, intensity / 100.0))


def effect_pixel_sort(arr, rng, nrng, intensity):
    """Sort pixels by luminance or channel in horizontal/vertical bands, scaled by intensity."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()

    min_frac = 0.01 + 0.04 * f
    max_frac = 0.04 + 0.24 * f
    n_bands = max(1, int(min(h, 400) * rng.uniform(min_frac, max_frac)))
    max_bh = max(2, int((h // 10) * (0.3 + 0.9 * f)))
    max_bw = max(2, int((w // 10) * (0.3 + 0.9 * f)))

    for _ in range(n_bands):
        if rng.random() < 0.55:
            band_h = rng.randint(1, max(2, min(h, max_bh)))
            y0 = rng.randint(0, max(0, h - band_h))
            y1 = min(h, y0 + band_h)
            band = out[y0:y1]
            if band.size == 0:
                continue

            if rng.random() < 0.55:
                lum = band.astype(np.float32).mean(axis=2)
            else:
                lum = band[..., rng.randint(0, 2)].astype(np.float32)

            idx = np.argsort(lum, axis=1)
            if rng.random() < 0.5:
                idx = idx[:, ::-1].copy()

            out[y0:y1] = np.take_along_axis(
                band, np.broadcast_to(idx[:, :, None], band.shape), axis=1
            )
        else:
            band_w = rng.randint(1, max(2, min(w, max_bw)))
            x0 = rng.randint(0, max(0, w - band_w))
            x1 = min(w, x0 + band_w)
            band = out[:, x0:x1]
            if band.size == 0:
                continue

            if rng.random() < 0.55:
                lum = band.astype(np.float32).mean(axis=2)
            else:
                lum = band[..., rng.randint(0, 2)].astype(np.float32)

            idx = np.argsort(lum, axis=0)
            if rng.random() < 0.5:
                idx = idx[::-1, :].copy()

            out[:, x0:x1] = np.take_along_axis(
                band, np.broadcast_to(idx[:, :, None], band.shape), axis=0
            )

    return out


def effect_channel_shift(arr, rng, nrng, intensity):
    """Shift RGB channels independently for chromatic aberration."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()
    max_shift = max(1, int(max(h, w) * rng.uniform(0.005, 0.16) * (0.2 + 0.9 * f)))

    for c in range(3):
        if rng.random() < (0.5 + 0.4 * f):
            dx = rng.randint(-max_shift, max_shift)
            dy = rng.randint(-max_shift // 2, max_shift // 2)
            out[..., c] = np.roll(arr[..., c], shift=(dy, dx), axis=(0, 1))

    if rng.random() < 0.30 * f:
        c = rng.randint(0, 2)
        src = rng.randint(0, 2)
        out[..., c] = arr[..., src]

    return out


def effect_block_displace(arr, rng, nrng, intensity):
    """Move, swap, invert, or randomize rectangular blocks."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()

    n_blocks = max(2, int((h * w) / 22000 * rng.uniform(0.5, 2.0) * f))
    n_blocks = min(n_blocks, 240)

    for _ in range(n_blocks):
        bh = min(h, rng.randint(4, max(5, int(h * (0.04 + 0.10 * f)))))
        bw = min(w, rng.randint(4, max(5, int(w * (0.04 + 0.10 * f)))))
        if bh <= 0 or bw <= 0:
            continue

        y0 = rng.randint(0, h - bh)
        x0 = rng.randint(0, w - bw)
        block = out[y0:y0 + bh, x0:x0 + bw].copy()
        action = rng.random()

        if action < 0.48:
            dy = rng.randint(-max(1, int(h * 0.25 * f)), max(1, int(h * 0.25 * f)))
            dx = rng.randint(-max(1, int(w * 0.25 * f)), max(1, int(w * 0.25 * f)))
            y1 = max(0, min(h - bh, y0 + dy))
            x1 = max(0, min(w - bw, x0 + dx))
            out[y1:y1 + bh, x1:x1 + bw] = block
        elif action < 0.68:
            y2 = rng.randint(0, h - bh)
            x2 = rng.randint(0, w - bw)
            other = out[y2:y2 + bh, x2:x2 + bw].copy()
            out[y0:y0 + bh, x0:x0 + bw] = other
            out[y2:y2 + bh, x2:x2 + bw] = block
        elif action < 0.82:
            out[y0:y0 + bh, x0:x0 + bw] = nrng.integers(0, 256, size=(bh, bw, 3), dtype=np.uint8)
        else:
            out[y0:y0 + bh, x0:x0 + bw] = 255 - block

    return out


def effect_scanlines(arr, rng, nrng, intensity):
    """Corrupt horizontal scanline bands."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()

    n = max(2, int(min(h, 600) * rng.uniform(0.015, 0.12) * (0.25 + 0.85 * f)))

    for _ in range(n):
        y = rng.randint(0, h - 1)
        band = rng.randint(1, max(2, int((h // 22) * (0.3 + 0.8 * f))))
        y1 = min(h, y + band)
        action = rng.random()

        if action < 0.35:
            max_dx = max(1, int(w * 0.28 * f))
            dx = rng.randint(-max_dx, max_dx)
            out[y:y1] = np.roll(arr[y:y1], dx, axis=1)
        elif action < 0.52:
            out[y:y1] = 255 - arr[y:y1]
        elif action < 0.72:
            out[y:y1] = nrng.integers(0, 256, size=(y1 - y, w, 3), dtype=np.uint8)
        elif action < 0.88:
            src = rng.randint(0, h - 1)
            out[y:y1] = arr[src]
        else:
            out[y:y1] = rng.choice([0, 255])

    return out


def effect_databend(arr, rng, nrng, intensity):
    """Simulate raw byte corruption / databending."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()

    n_regions = max(2, int((h * w) / 45000 * rng.uniform(0.5, 2.0) * f))
    n_regions = min(n_regions, 160)

    for _ in range(n_regions):
        bh = min(h, rng.randint(1, max(2, int(h * (0.03 + 0.12 * f)))))
        bw = min(w, rng.randint(1, max(2, int(w * (0.03 + 0.12 * f)))))
        if bh <= 0 or bw <= 0:
            continue

        y = rng.randint(0, h - bh)
        x = rng.randint(0, w - bw)
        region = out[y:y + bh, x:x + bw]
        action = rng.random()

        if action < 0.25:
            out[y:y + bh, x:x + bw] = nrng.integers(0, 256, size=region.shape, dtype=np.uint8)
        elif action < 0.40:
            out[y:y + bh, x:x + bw] = 255 - region
        elif action < 0.55:
            tmp = region[..., 0].copy()
            out[y:y + bh, x:x + bw, 0] = region[..., 1]
            out[y:y + bh, x:x + bw, 1] = tmp
        elif action < 0.72:
            mask = nrng.integers(0, 256, size=region.shape, dtype=np.uint8)
            out[y:y + bh, x:x + bw] = np.bitwise_xor(region, mask)
        elif action < 0.86:
            shift = rng.choice([-1, 1]) * rng.randint(1, max(2, int(6 * f)))
            out[y:y + bh, x:x + bw] = np.roll(region, shift, axis=1)
        else:
            levels = rng.randint(2, 5)
            step = 256 // levels
            out[y:y + bh, x:x + bw] = ((region // step) * step).astype(np.uint8)

    n_bytes = int(out.size * rng.uniform(0.0004, 0.015) * f)
    if n_bytes > 0:
        flat = out.ravel()
        idx = nrng.integers(0, flat.size, size=min(n_bytes, flat.size))
        flat[idx] = nrng.integers(0, 256, size=idx.shape, dtype=np.uint8)

    return out


def effect_posterize(arr, rng, nrng, intensity):
    """Reduce color depth per channel and apply channel gain scaled by intensity."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    out = arr.copy()
    max_levels = max(3, int(18 - 14 * f))
    min_levels = max(2, int(8 - 6 * f))

    for c in range(3):
        levels = rng.randint(min_levels, max(min_levels, max_levels))
        step = max(1, 256 // levels)
        out[..., c] = ((out[..., c] // step) * step).astype(np.uint8)

    spread = 0.8 * f
    for c in range(3):
        gain = rng.uniform(max(0.4, 1.0 - spread * 0.6), 1.0 + spread * 1.2)
        out[..., c] = np.clip(out[..., c].astype(np.float32) * gain, 0, 255).astype(np.uint8)

    return out


def effect_noise(arr, rng, nrng, intensity):
    """Add random digital static noise."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    amount = int(6 + 85 * f)
    noise = nrng.integers(-amount, amount + 1, size=arr.shape, dtype=np.int16)
    return np.clip(arr.astype(np.int16) + noise, 0, 255).astype(np.uint8)


def effect_contrast(arr, rng, nrng, intensity):
    """Crush or boost contrast, saturation, and brightness."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    img = Image.fromarray(arr)
    c_val = 1.0 + rng.uniform(-0.4, 1.4) * f
    s_val = 1.0 + rng.uniform(-0.6, 2.0) * f
    b_val = 1.0 + rng.uniform(-0.3, 0.45) * f

    img = ImageEnhance.Contrast(img).enhance(max(0.2, c_val))
    img = ImageEnhance.Color(img).enhance(max(0.0, s_val))
    img = ImageEnhance.Brightness(img).enhance(max(0.3, b_val))
    return np.array(img)


def effect_shear(arr, rng, nrng, intensity):
    """Vectorized horizontal shear / slant."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    shear = rng.uniform(-0.85, 0.85) * f
    if abs(shear) < 0.02:
        shear = 0.15 * f * rng.choice([-1, 1])

    ys = np.arange(h)
    xs = np.arange(w)
    shifts = ((ys - h / 2.0) * shear).astype(np.int32)
    x_idx = (xs[None, :] - shifts[:, None]) % w
    return arr[ys[:, None], x_idx]


def effect_tear(arr, rng, nrng, intensity):
    """Vertical tearing / slice displacement (FIXED: rolls vertically along axis=0)."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()

    n = max(3, int(min(w, 600) * rng.uniform(0.01, 0.06) * (0.25 + 0.85 * f)))

    for _ in range(n):
        bw = min(w, rng.randint(1, max(2, int((w // 22) * (0.3 + 0.8 * f)))))
        if bw <= 0:
            continue

        x = rng.randint(0, w - bw)
        max_dy = max(1, int(h * 0.30 * f))
        dy = rng.randint(-max_dy, max_dy)

        out[:, x:x + bw] = np.roll(arr[:, x:x + bw], dy, axis=0)

        if rng.random() < 0.25 * f:
            out[:, x:x + bw] = 255 - out[:, x:x + bw]

    return out


def effect_vhs(arr, rng, nrng, intensity):
    """VHS-style tracking bands with noise and chroma smear."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()

    # Subtle global chroma lag
    lag = max(1, int(w * 0.008 * f))
    out[..., 0] = np.roll(out[..., 0], lag, axis=1)
    out[..., 2] = np.roll(out[..., 2], -lag, axis=1)

    n = max(2, int(min(h, 500) * rng.uniform(0.01, 0.05) * (0.3 + 0.8 * f)))

    for _ in range(n):
        y = rng.randint(0, h - 1)
        band = min(h - y, rng.randint(1, max(2, int((h // 18) * (0.3 + 0.8 * f)))))
        y1 = y + band

        max_dx = max(1, int(w * 0.18 * f))
        dx = rng.randint(-max_dx, max_dx)
        out[y:y1] = np.roll(out[y:y1], dx, axis=1)

        noise_amp = int(40 + 140 * f)
        noise = nrng.integers(-noise_amp, noise_amp + 1, size=(band, w, 3), dtype=np.int16)
        out[y:y1] = np.clip(out[y:y1].astype(np.int16) + noise, 0, 255).astype(np.uint8)

    return out


def effect_pixelate(arr, rng, nrng, intensity):
    """Downscale and upscale for chunky retro pixels scaled by intensity."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    # High intensity => smaller scale => chunkier pixels
    min_scale = max(0.03, 0.50 - 0.45 * f)
    max_scale = max(min_scale + 0.03, 0.75 - 0.50 * f)
    scale = rng.uniform(min_scale, max_scale)

    new_w = max(8, int(w * scale))
    new_h = max(8, int(h * scale))

    img = Image.fromarray(arr)
    img = img.resize((new_w, new_h), RESAMPLE_NEAREST)
    img = img.resize((w, h), RESAMPLE_NEAREST)
    return np.array(img)


def effect_mosaic(arr, rng, nrng, intensity):
    """Replace random rectangular blocks with their average color."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()

    n = max(4, int((h * w) / 18000 * rng.uniform(0.5, 2.0) * f))
    n = min(n, 260)

    for _ in range(n):
        bh = min(h, rng.randint(4, max(5, int(h * (0.04 + 0.10 * f)))))
        bw = min(w, rng.randint(4, max(5, int(w * (0.04 + 0.10 * f)))))
        if bh <= 0 or bw <= 0:
            continue

        y = rng.randint(0, h - bh)
        x = rng.randint(0, w - bw)
        avg = out[y:y + bh, x:x + bw].mean(axis=(0, 1)).astype(np.uint8)
        out[y:y + bh, x:x + bw] = avg

    return out


def effect_invert(arr, rng, nrng, intensity):
    """Invert random regions or full image depending on intensity."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()

    if f >= 0.85 and rng.random() < 0.45:
        out = 255 - out

    n = max(1, int(rng.randint(2, 8) * (0.3 + 0.9 * f)))
    for _ in range(n):
        bh = min(h, rng.randint(4, max(5, int(h * (0.08 + 0.30 * f)))))
        bw = min(w, rng.randint(4, max(5, int(w * (0.08 + 0.30 * f)))))
        if bh <= 0 or bw <= 0:
            continue

        y = rng.randint(0, h - bh)
        x = rng.randint(0, w - bw)
        out[y:y + bh, x:x + bw] = 255 - out[y:y + bh, x:x + bw]

    return out


def effect_channel_swap(arr, rng, nrng, intensity):
    """Swap RGB channels globally (blended by intensity)."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    perms = [(0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)]
    perm = rng.choice(perms)
    swapped = np.stack([arr[..., perm[0]], arr[..., perm[1]], arr[..., perm[2]]], axis=-1)

    if f >= 0.95:
        return swapped
    return np.clip(arr.astype(np.float32) * (1.0 - f) + swapped.astype(np.float32) * f, 0, 255).astype(np.uint8)


def effect_hue_rotate(arr, rng, nrng, intensity):
    """Rotate hue in HSV space and inject subtle channel offset."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    img = Image.fromarray(arr).convert("HSV")
    hsv = np.array(img, dtype=np.int16)

    hue_shift = int(rng.uniform(30, 225) * f) * rng.choice([-1, 1])
    hsv[..., 0] = (hsv[..., 0] + hue_shift) % 256
    sat_boost = int(rng.uniform(-25, 55) * f)
    hsv[..., 1] = np.clip(hsv[..., 1] + sat_boost, 0, 255)

    out = np.array(Image.fromarray(hsv.astype(np.uint8), mode="HSV").convert("RGB"))

    shift = max(1, int(4 * f))
    out[..., 0] = np.roll(out[..., 0], shift, axis=1)
    out[..., 2] = np.roll(out[..., 2], -shift, axis=1)
    return out


def effect_random_palette(arr, rng, nrng, intensity):
    """Quantize to a low-color retro dithered palette scaled by intensity."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    img = Image.fromarray(arr)
    max_c = max(3, int(24 - 20 * f))
    min_c = max(2, int(8 - 6 * f))
    n_colors = rng.randint(min_c, max(min_c, max_c))
    dither = rng.choice([0, 1])

    try:
        quant_method = getattr(getattr(Image, "Quantize", Image), "MEDIANCUT", 0)
        img = img.quantize(colors=n_colors, method=quant_method, dither=dither)
        return np.array(img.convert("RGB"))
    except Exception:
        step = max(1, 256 // max(2, n_colors))
        return ((arr // step) * step).astype(np.uint8)


def effect_byte_swap(arr, rng, nrng, intensity):
    """Swap RGB channels in horizontal bands (FIXED: applies across full width)."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()

    n = max(1, int(rng.randint(2, 9) * (0.3 + 0.9 * f)))
    perms = [(0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)]

    for _ in range(n):
        band = min(h, rng.randint(2, max(3, int(h * (0.04 + 0.14 * f)))))
        y = rng.randint(0, h - band)
        perm = rng.choice(perms)

        out[y:y + band, :, 0] = arr[y:y + band, :, perm[0]]
        out[y:y + band, :, 1] = arr[y:y + band, :, perm[1]]
        out[y:y + band, :, 2] = arr[y:y + band, :, perm[2]]

    return out
