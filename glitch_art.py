#!/usr/bin/env python3
"""
glitch_art.py — CLI wrapper for Glitch Art Studio v2.0 Engine.

Usage:
    python glitch_art.py image.jpg
    python glitch_art.py image.png --seed 1234 --intensity 90
    python glitch_art.py image.jpg --preset cyberpunk_neon --output C:\\glitch_out

Compatible with glitch_dropzone.bat.
"""

import argparse
import random
import sys
from pathlib import Path

from PIL import Image

from engine import EFFECT_MAP, PRESETS, execute_pipeline, run_effect
from engine.effects_classic import RESAMPLE_LANCZOS, RESAMPLE_NEAREST

SUPPORTED_OUTPUT = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".bmp": "BMP",
    ".tif": "TIFF",
    ".tiff": "TIFF",
    ".webp": "WEBP",
}


def make_output_path(input_path, out_dir=None):
    p = Path(input_path)
    if out_dir:
        p = Path(out_dir) / p.name
    suffix = p.suffix.lower()
    if suffix not in SUPPORTED_OUTPUT:
        suffix = ".png"
    return p.with_name(f"{p.stem}_glitch{suffix}")


def save_image(img, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower()
    fmt = SUPPORTED_OUTPUT.get(suffix)
    if fmt is None:
        path = path.with_suffix(".png")
        fmt = "PNG"

    if fmt == "JPEG":
        if img.mode != "RGB":
            img = img.convert("RGB")
        img.save(path, format=fmt, quality=95, optimize=True)
    elif fmt == "WEBP":
        img.save(path, format=fmt, quality=95, method=4)
    else:
        img.save(path, format=fmt)
    return path


def process_image(
    input_path,
    out_dir=None,
    seed=None,
    intensity=None,
    max_size=2000,
    preset=None,
    preserve_alpha=False,
    file_index=0,
):
    img = Image.open(input_path)
    img.load()

    use_seed = (seed + file_index) if seed is not None else None
    chain = None
    blend_mode = "normal"
    opacity = 100

    if preset:
        found = next((p for p in PRESETS if p["id"] == preset), None)
        if found:
            chain = found["chain"]
            blend_mode = found.get("blend_mode", "normal")
            opacity = found.get("opacity", 100)
            if intensity is None:
                intensity = found.get("intensity", 80)

    if intensity is None:
        intensity = random.randint(55, 100)
    else:
        intensity = max(0, min(100, int(intensity)))

    out_img, used_seed, applied = execute_pipeline(
        img=img,
        intensity=intensity,
        seed=use_seed,
        chain=chain,
        opacity=opacity,
        blend_mode=blend_mode,
        preserve_alpha=preserve_alpha,
        max_size=max_size,
    )

    out_path = make_output_path(input_path, out_dir)
    save_image(out_img, out_path)
    print(f"  seed={used_seed} intensity={intensity} effects={','.join(applied)}")
    return out_path


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Glitch Art Studio v2.0 CLI generator.")
    parser.add_argument("images", nargs="+", help="Input image file(s).")
    parser.add_argument("--seed", type=int, default=None, help="Optional random seed.")
    parser.add_argument("--intensity", type=int, default=None, help="Intensity 0-100.")
    parser.add_argument("--max-size", type=int, default=2000, help="Max working size (0=native).")
    parser.add_argument("--preset", type=str, default=None, help="Optional preset ID.")
    parser.add_argument("--preserve-alpha", action="store_true", help="Keep PNG transparency.")
    parser.add_argument("--output", type=str, default=None, help="Optional output directory.")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    success = True
    for i, img_path in enumerate(args.images):
        p = Path(img_path)
        if not p.is_file():
            print(f"Error: not a file: {p}", file=sys.stderr)
            success = False
            continue
        print(f"Processing: {p}")
        try:
            out_path = process_image(
                p,
                out_dir=args.output,
                seed=args.seed,
                intensity=args.intensity,
                max_size=args.max_size,
                preset=args.preset,
                preserve_alpha=args.preserve_alpha,
                file_index=i,
            )
            print(f"Saved: {out_path}")
        except Exception as exc:
            print(f"Failed to process {p}: {exc}", file=sys.stderr)
            success = False
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
