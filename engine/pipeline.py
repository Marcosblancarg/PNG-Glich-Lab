"""
engine/pipeline.py
Core execution pipeline for Glitch Art Studio v2.0:
- Ordered effect chain with individual per-effect strength (0-100)
- Global dry/wet opacity and Photoshop-style blend modes
- Optional PNG alpha channel preservation
- Multi-frame animated GIF / WebP generator
"""

import io
import random
import sys
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps

from .catalog import EFFECT_MAP
from .effects_classic import RESAMPLE_LANCZOS, RESAMPLE_NEAREST


def run_effect(name: str, arr: np.ndarray, rng: random.Random, nrng: np.random.Generator, intensity: int) -> np.ndarray:
    """Safely execute a single effect by ID."""
    func = EFFECT_MAP.get(name)
    if func is None or intensity <= 0:
        return arr

    try:
        res = func(arr, rng, nrng, intensity)
        if res is None or res.shape != arr.shape:
            return arr
        if res.dtype != np.uint8:
            res = np.clip(res, 0, 255).astype(np.uint8)
        return res
    except Exception as exc:
        print(f"  [warn] effect '{name}' failed: {exc}", file=sys.stderr)
        return arr


def apply_blend_mode(base: np.ndarray, top: np.ndarray, mode: str, opacity: float) -> np.ndarray:
    """Blend glitched `top` over original `base` using blend mode and opacity (0.0-1.0)."""
    opacity = max(0.0, min(1.0, opacity))
    if opacity <= 0.0:
        return base.copy()
    if mode == "normal" and opacity >= 0.999:
        return top

    a = base.astype(np.float32) / 255.0
    b = top.astype(np.float32) / 255.0

    if mode == "screen":
        blended = 1.0 - (1.0 - a) * (1.0 - b)
    elif mode == "multiply":
        blended = a * b
    elif mode == "overlay":
        blended = np.where(a < 0.5, 2.0 * a * b, 1.0 - 2.0 * (1.0 - a) * (1.0 - b))
    elif mode == "hard_light":
        blended = np.where(b < 0.5, 2.0 * a * b, 1.0 - 2.0 * (1.0 - a) * (1.0 - b))
    elif mode == "difference":
        blended = np.abs(a - b)
    elif mode == "exclusion":
        blended = a + b - 2.0 * a * b
    elif mode == "lighten":
        blended = np.maximum(a, b)
    elif mode == "darken":
        blended = np.minimum(a, b)
    else:
        blended = b

    out = a * (1.0 - opacity) + blended * opacity
    return np.clip(out * 255.0, 0, 255).astype(np.uint8)


def normalize_image(
    img: Image.Image,
    nrng: np.random.Generator,
    preserve_alpha: bool = False,
) -> Tuple[Image.Image, Optional[Image.Image]]:
    """
    Fix EXIF orientation and convert image to RGB.
    Returns (rgb_image, alpha_channel_or_None).
    """
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:
        pass

    if img.mode == "P":
        img = img.convert("RGBA")

    has_alpha = img.mode in ("RGBA", "LA", "PA")
    if has_alpha:
        rgba = img.convert("RGBA")
        alpha = rgba.split()[-1]
        if preserve_alpha:
            return rgba.convert("RGB"), alpha
        # Composite onto dark neutral background (cleaner than random solid color)
        bg = Image.new("RGB", rgba.size, (8, 9, 13))
        bg.paste(rgba, mask=alpha)
        return bg, None

    if img.mode != "RGB":
        return img.convert("RGB"), None

    return img, None


def execute_pipeline(
    img: Image.Image,
    intensity: int = 80,
    seed: Optional[int] = None,
    chain: Optional[List[Dict]] = None,
    selected_effects: Optional[List[str]] = None,
    opacity: int = 100,
    blend_mode: str = "normal",
    preserve_alpha: bool = False,
    max_size: int = 1600,
) -> Tuple[Image.Image, int, List[str]]:
    """
    Execute the v2.0 glitch pipeline.
    `chain`: ordered list of {"id": str, "strength": int (0-100)}.
    `selected_effects`: legacy fallback list of effect IDs.
    """
    if seed is None:
        seed = random.randint(1, 999_999_999)

    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)

    intensity = max(0, min(100, int(intensity)))
    opacity = max(0, min(100, int(opacity)))

    rgb_img, alpha_orig = normalize_image(img, nrng, preserve_alpha=preserve_alpha)
    orig_size = rgb_img.size

    # Downscale working image for snappy previews
    work = rgb_img
    if max_size and max_size > 0 and max(rgb_img.size) > max_size:
        scale = max_size / max(rgb_img.size)
        new_size = (max(1, int(rgb_img.size[0] * scale)), max(1, int(rgb_img.size[1] * scale)))
        work = rgb_img.resize(new_size, RESAMPLE_LANCZOS)

    base_arr = np.array(work, dtype=np.uint8)
    arr = base_arr.copy()
    applied: List[str] = []

    # Build normalized chain
    resolved_chain: List[Tuple[str, int]] = []
    if chain is not None:
        for item in chain:
            eid = item.get("id")
            if eid in EFFECT_MAP:
                strength = max(0, min(100, int(item.get("strength", 100))))
                resolved_chain.append((eid, strength))
    elif selected_effects:
        for eid in selected_effects:
            if eid in EFFECT_MAP:
                resolved_chain.append((eid, 100))
    else:
        # Random fallback chain (used by CLI / empty chain)
        all_keys = list(EFFECT_MAP.keys())
        count = max(2, int(rng.randint(3, 6) * max(0.3, intensity / 100.0)))
        for eid in rng.sample(all_keys, min(count, len(all_keys))):
            resolved_chain.append((eid, rng.randint(55, 100)))

    if intensity > 0 and opacity > 0 and resolved_chain:
        for eid, strength in resolved_chain:
            if strength <= 0:
                continue
            eff_int = max(1, min(100, int(round(intensity * (strength / 100.0)))))
            arr = run_effect(eid, arr, rng, nrng, eff_int)
            applied.append(eid)

        if blend_mode != "normal" or opacity < 100:
            arr = apply_blend_mode(base_arr, arr, blend_mode, opacity / 100.0)

    out_img = Image.fromarray(arr)

    # Restore original resolution if preview was downscaled (only when max_size==0 we keep native, else return work size for fast transfer unless requested)
    if max_size == 0 and out_img.size != orig_size:
        out_img = out_img.resize(orig_size, RESAMPLE_NEAREST)

    if preserve_alpha and alpha_orig is not None:
        if alpha_orig.size != out_img.size:
            alpha_resized = alpha_orig.resize(out_img.size, RESAMPLE_LANCZOS)
        else:
            alpha_resized = alpha_orig
        out_img = out_img.convert("RGBA")
        out_img.putalpha(alpha_resized)

    return out_img, seed, applied


def generate_animation_bytes(
    img: Image.Image,
    intensity: int = 80,
    seed: Optional[int] = None,
    chain: Optional[List[Dict]] = None,
    opacity: int = 100,
    blend_mode: str = "normal",
    preserve_alpha: bool = False,
    frames: int = 8,
    fps: int = 10,
    fmt: str = "gif",
    max_size: int = 800,
    mode: str = "chaotic",
) -> bytes:
    """
    Generate an animated glitch GIF or WebP by running the pipeline across `frames` variations.
    mode:
      - 'chaotic': new seed per frame
      - 'pulse': oscillates intensity from low to high and back
      - 'burst': clean original frames interleaved with intense glitch bursts
    """
    frames = max(2, min(24, int(frames)))
    fps = max(1, min(30, int(fps)))
    duration_ms = int(round(1000 / fps))
    base_seed = seed if seed is not None else random.randint(1, 999_999_999)

    rendered_frames: List[Image.Image] = []
    for i in range(frames):
        frame_seed = base_seed + i * 7919
        frame_int = intensity

        if mode == "pulse":
            t = np.sin(np.pi * (i / max(1, frames - 1)))
            frame_int = max(5, int(round(intensity * (0.25 + 0.85 * t))))
        elif mode == "burst":
            # Every 3rd frame is mostly clean original for strobe-glitch loop
            if i % 3 == 0:
                frame_int = max(0, int(intensity * 0.12))

        frame_img, _, _ = execute_pipeline(
            img=img,
            intensity=frame_int,
            seed=frame_seed,
            chain=chain,
            opacity=opacity,
            blend_mode=blend_mode,
            preserve_alpha=preserve_alpha if fmt.lower() == "webp" else False,
            max_size=max_size,
        )
        rendered_frames.append(frame_img)

    buf = io.BytesIO()
    fmt_u = fmt.lower()
    if fmt_u == "webp":
        rendered_frames[0].save(
            buf,
            format="WEBP",
            save_all=True,
            append_images=rendered_frames[1:],
            duration=duration_ms,
            loop=0,
            quality=90,
            method=4,
        )
    else:
        # Convert to adaptive palette for crisp GIFs
        gif_frames = [f.convert("P", palette=Image.Palette.ADAPTIVE, colors=256) for f in rendered_frames]
        gif_frames[0].save(
            buf,
            format="GIF",
            save_all=True,
            append_images=gif_frames[1:],
            duration=duration_ms,
            loop=0,
            optimize=True,
        )

    buf.seek(0)
    return buf.getvalue()
