#!/usr/bin/env python3
"""
build_icon.py — Generates crisp cyberpunk Glitch Core icons (.ico for Windows, .png for macOS iconutil).
Used automatically by GitHub Actions during release builds.
"""

from pathlib import Path
from PIL import Image, ImageDraw


def generate_icon(size: int = 512) -> Image.Image:
    img = Image.new("RGBA", (size, size), (7, 9, 15, 255))
    draw = ImageDraw.Draw(img)

    # Rounded dark card frame with cyan neon border
    pad = int(size * 0.07)
    r = int(size * 0.18)
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=r,
        fill=(12, 16, 28, 255),
        outline=(0, 243, 255, 255),
        width=max(4, size // 32),
    )

    # Subtle magenta glitch offset behind bolt
    def bolt_pts(dx: float = 0.0, dy: float = 0.0):
        pts = [
            (0.56, 0.17),
            (0.27, 0.54),
            (0.49, 0.54),
            (0.42, 0.84),
            (0.74, 0.45),
            (0.52, 0.45),
        ]
        return [(int((x + dx) * size), int((y + dy) * size)) for x, y in pts]

    draw.polygon(bolt_pts(-0.025, 0.015), fill=(255, 0, 85, 230))
    draw.polygon(bolt_pts(0.025, -0.012), fill=(0, 255, 123, 200))
    draw.polygon(bolt_pts(0.0, 0.0), fill=(0, 243, 255, 255))

    # Horizontal glitch bars
    bar_h = max(3, size // 42)
    draw.rectangle([int(size * 0.16), int(size * 0.34), int(size * 0.36), int(size * 0.34) + bar_h], fill=(255, 0, 85, 220))
    draw.rectangle([int(size * 0.64), int(size * 0.66), int(size * 0.84), int(size * 0.66) + bar_h], fill=(0, 243, 255, 220))

    return img


def main():
    out_dir = Path("build_assets")
    out_dir.mkdir(exist_ok=True)
    img = generate_icon(1024)
    img.save(out_dir / "icon.png")
    img.save(out_dir / "icon.ico", format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    print("Generated build_assets/icon.png (1024x1024) and build_assets/icon.ico")


if __name__ == "__main__":
    main()
