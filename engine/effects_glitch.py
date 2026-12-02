"""
engine/effects_glitch.py
New v2.0 destructive / raw-glitch / signal-corruption effects.
"""

import io
import numpy as np
from PIL import Image


def _factor(intensity: int) -> float:
    return max(0.0, min(1.0, intensity / 100.0))


def effect_jpeg_crush(arr, rng, nrng, intensity):
    """Extreme JPEG compression + controlled raw JPEG bitstream byte corruption."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    img = Image.fromarray(arr)

    # Low quality compression (1 to 22 depending on intensity)
    quality = max(1, int(24 - 22 * f))
    passes = 1 + int(2 * f)

    cur_img = img
    for _ in range(passes):
        buf = io.BytesIO()
        cur_img.save(buf, format="JPEG", quality=quality, subsampling=2)
        raw = bytearray(buf.getvalue())

        # Find Start-Of-Scan marker (FF DA) so we never corrupt JPEG headers
        sos_pos = raw.find(b"\xff\xda")
        eoi_pos = raw.rfind(b"\xff\xd9")

        if sos_pos != -1 and eoi_pos > sos_pos + 30 and f > 0.2:
            # Skip SOS header (usually ~14 bytes after FF DA)
            start = sos_pos + 20
            end = max(start + 1, eoi_pos - 16)
            span = end - start

            # Corrupt a few bytes safely (avoiding 0xFF marker collisions)
            n_mutations = max(1, int(rng.randint(1, 10) * f))
            corrupted = bytearray(raw)
            for _m in range(n_mutations):
                pos = rng.randint(start, end - 1)
                if corrupted[pos] != 0xFF and corrupted[pos - 1] != 0xFF:
                    val = rng.randint(1, 254)
                    corrupted[pos] = val

            try:
                test_img = Image.open(io.BytesIO(corrupted))
                test_img.load()
                if test_img.size == (w, h):
                    cur_img = test_img.convert("RGB")
                    continue
            except Exception:
                pass

        # Safe fallback: use the crushed JPEG without bitstream break
        buf.seek(0)
        cur_img = Image.open(buf).convert("RGB")

    return np.array(cur_img, dtype=np.uint8)


def effect_pixel_melt(arr, rng, nrng, intensity):
    """Dripping / melting pixel columns weighted by luminance."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()

    # Choose melt direction (mostly downward, occasionally upward or sideways)
    direction = rng.choices(["down", "up", "right", "left"], weights=[0.6, 0.15, 0.125, 0.125])[0]
    if direction == "up":
        work = out[::-1].copy()
    elif direction == "right":
        work = np.transpose(out, (1, 0, 2)).copy()
    elif direction == "left":
        work = np.transpose(out, (1, 0, 2))[::-1].copy()
    else:
        work = out.copy()

    wh, ww, _ = work.shape
    lum = work.astype(np.float32).mean(axis=2)

    # Number of vertical melt streaks
    n_drips = max(12, int(ww * rng.uniform(0.12, 0.65) * (0.3 + 0.8 * f)))
    max_len = max(4, int(wh * rng.uniform(0.08, 0.42) * f))

    xs = nrng.integers(0, ww, size=n_drips)
    widths = nrng.integers(1, max(2, int(max(2, ww // 80) * (0.5 + f))), size=n_drips)
    starts = nrng.integers(0, max(1, wh - 2), size=n_drips)
    lengths = nrng.integers(3, max(4, max_len), size=n_drips)

    for x, bw, y0, drip_len in zip(xs, widths, starts, lengths):
        x1 = min(ww, int(x + bw))
        y1 = min(wh, int(y0 + drip_len))
        if y1 <= y0 + 1:
            continue

        # Smear source row with a slight darkening/fade tail for liquid feel
        src_row = work[y0:y0 + 1, x:x1].astype(np.float32)
        t = np.linspace(1.0, 0.72, y1 - y0, dtype=np.float32)[:, None, None]
        # Blend gently with underlying pixels near tip
        orig_seg = work[y0:y1, x:x1].astype(np.float32)
        mix = np.linspace(0.95, 0.35, y1 - y0, dtype=np.float32)[:, None, None]
        work[y0:y1, x:x1] = np.clip(src_row * t * mix + orig_seg * (1.0 - mix), 0, 255).astype(np.uint8)

    if direction == "up":
        return work[::-1]
    elif direction == "right":
        return np.transpose(work, (1, 0, 2))
    elif direction == "left":
        return np.transpose(work[::-1], (1, 0, 2))
    return work


def effect_bit_crush(arr, rng, nrng, intensity):
    """Bitwise operations (bit-shift, bitplane mask, XOR patterns) for harsh digital art."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    out = arr.copy()
    mode = rng.choice(["bitplane_xor", "bit_shift", "stripe_mask"])

    if mode == "bitplane_xor":
        # XOR with structured periodic byte pattern
        period_x = rng.randint(4, 64)
        period_y = rng.randint(4, 64)
        mask_val = int(rng.randint(16, 240) * f)
        yy, xx = np.meshgrid(np.arange(h), np.arange(w), indexing="ij")
        pat = (((xx % period_x) ^ (yy % period_y)) & mask_val).astype(np.uint8)
        for c in range(3):
            if rng.random() < 0.75:
                out[..., c] = np.bitwise_xor(out[..., c], np.roll(pat, rng.randint(-12, 12), axis=1))
    elif mode == "bit_shift":
        # Drop lower bits and wrap-shift upper bits
        shift = max(1, int(round(1 + 4 * f)))
        for c in range(3):
            if rng.random() < 0.7:
                shifted = ((out[..., c].astype(np.uint16) << shift) & 0xFF).astype(np.uint8)
                blend = 0.35 + 0.65 * f
                out[..., c] = np.clip(out[..., c] * (1.0 - blend) + shifted * blend, 0, 255).astype(np.uint8)
    else:
        # Horizontal bitplane quantization + channel XOR stripes
        keep_bits = max(1, int(7 - 5 * f))
        bitmask = (0xFF << (8 - keep_bits)) & 0xFF
        out = np.bitwise_and(out, np.uint8(bitmask))
        n_stripes = max(2, int(12 * f))
        for _ in range(n_stripes):
            y0 = rng.randint(0, h - 1)
            bh = rng.randint(2, max(3, h // 20))
            y1 = min(h, y0 + bh)
            xor_color = nrng.integers(32, 255, size=(1, 1, 3), dtype=np.uint8)
            out[y0:y1] = np.bitwise_xor(out[y0:y1], xor_color)

    return out


def effect_echo_trail(arr, rng, nrng, intensity):
    """Ghosting / analog signal smear with decaying multi-tap echoes."""
    f = _factor(intensity)
    if f <= 0:
        return arr

    h, w, _ = arr.shape
    taps = max(2, int(3 + 6 * f))
    step_x = max(2, int(w * rng.uniform(0.01, 0.045) * f)) * rng.choice([-1, 1])
    step_y = int(h * rng.uniform(-0.015, 0.015) * f)

    acc = arr.astype(np.float32)
    weight_sum = 1.0
    decay = 0.55 + 0.30 * f

    # Optional chromatic tint per echo
    tint = np.array([
        rng.uniform(0.75, 1.25),
        rng.uniform(0.75, 1.25),
        rng.uniform(0.75, 1.25),
    ], dtype=np.float32)

    w_cur = decay * 0.65
    for i in range(1, taps + 1):
        shifted = np.roll(arr, shift=(step_y * i, step_x * i), axis=(0, 1)).astype(np.float32)
        shifted *= tint
        acc += shifted * w_cur
        weight_sum += w_cur
        w_cur *= decay

    out = acc / weight_sum
    # Screen-mix slightly with max peaks so bright neon trails pop
    if f > 0.35:
        peak = np.maximum(arr.astype(np.float32), out)
        out = out * (1.0 - 0.35 * f) + peak * (0.35 * f)

    return np.clip(out, 0, 255).astype(np.uint8)
