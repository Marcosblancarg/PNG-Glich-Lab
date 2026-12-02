#!/usr/bin/env python3
"""
app.py — FastAPI Backend for Glitch Art Studio v2.0
Features in-memory image session caching for ultra-fast iterative rendering,
2x2 variant generation, feedback loop commits, full-res export, and animated GIF/WebP export.
"""

import base64
import io
import random
import sys
import time
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Dict, List, Optional

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from engine import (
    BLEND_MODES,
    CATEGORIES,
    EFFECT_MAP,
    EFFECTS_METADATA,
    PRESETS,
    execute_pipeline,
    generate_animation_bytes,
)

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

app = FastAPI(
    title="Glitch Art Studio v2.0",
    description="Destructive Image Glitch Studio Engine & 16:9 Workstation API",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ---------------------------------------------------------------------------
# In-memory LRU image cache (avoids re-uploading MBs on every slider tweak)
# ---------------------------------------------------------------------------
MAX_CACHED_IMAGES = 16
IMAGE_CACHE: "OrderedDict[str, Dict]" = OrderedDict()


def cache_put(img: Image.Image, filename: str = "image.png", size_kb: float = 0.0) -> str:
    image_id = uuid.uuid4().hex[:12]
    has_alpha = img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)
    IMAGE_CACHE[image_id] = {
        "image": img,
        "filename": filename,
        "width": img.width,
        "height": img.height,
        "has_alpha": has_alpha,
        "size_kb": round(size_kb, 1),
    }
    IMAGE_CACHE.move_to_end(image_id)
    while len(IMAGE_CACHE) > MAX_CACHED_IMAGES:
        IMAGE_CACHE.popitem(last=False)
    return image_id


def cache_get(image_id: str) -> Dict:
    entry = IMAGE_CACHE.get(image_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Imagen expirada o no encontrada en sesión. Vuelve a cargarla.")
    IMAGE_CACHE.move_to_end(image_id)
    return entry


def encode_image_bytes(img: Image.Image, fmt: str = "png", full_quality: bool = False) -> tuple[bytes, str, str]:
    fmt_u = (fmt or "png").upper()
    if fmt_u in ("JPG", "JPEG"):
        if img.mode != "RGB":
            bg = Image.new("RGB", img.size, (8, 9, 13))
            if img.mode == "RGBA":
                bg.paste(img, mask=img.split()[-1])
                img = bg
            else:
                img = img.convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=98 if full_quality else 92, optimize=True)
        return buf.getvalue(), "image/jpeg", "jpg"
    elif fmt_u == "WEBP":
        buf = io.BytesIO()
        img.save(buf, format="WEBP", quality=98 if full_quality else 90, method=5 if full_quality else 3)
        return buf.getvalue(), "image/webp", "webp"
    else:
        buf = io.BytesIO()
        img.save(buf, format="PNG", compress_level=6 if full_quality else 2)
        return buf.getvalue(), "image/png", "png"


def to_data_url(img: Image.Image, fmt: str = "webp") -> tuple[str, float]:
    raw, mime, _ = encode_image_bytes(img, fmt=fmt, full_quality=False)
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}", round(len(raw) / 1024.0, 1)


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------
class ChainItem(BaseModel):
    id: str
    strength: int = Field(default=75, ge=0, le=100)


class RenderRequest(BaseModel):
    image_id: str
    intensity: int = Field(default=80, ge=0, le=100)
    seed: Optional[int] = None
    chain: List[ChainItem] = Field(default_factory=list)
    opacity: int = Field(default=100, ge=0, le=100)
    blend_mode: str = "normal"
    preserve_alpha: bool = False
    max_size: int = Field(default=1280, ge=0, le=4096)
    preview_format: str = "webp"


class VariantsRequest(BaseModel):
    image_id: str
    count: int = Field(default=4, ge=2, le=6)
    mode: str = "mutate"  # 'seed' | 'mutate' | 'chaos'
    intensity: int = Field(default=80, ge=0, le=100)
    chain: List[ChainItem] = Field(default_factory=list)
    locked_on: List[str] = Field(default_factory=list)
    locked_off: List[str] = Field(default_factory=list)
    opacity: int = Field(default=100, ge=0, le=100)
    blend_mode: str = "normal"
    preserve_alpha: bool = False
    max_size: int = Field(default=540, ge=160, le=1000)


class ExportRequest(BaseModel):
    image_id: str
    intensity: int = Field(default=80, ge=0, le=100)
    seed: Optional[int] = None
    chain: List[ChainItem] = Field(default_factory=list)
    opacity: int = Field(default=100, ge=0, le=100)
    blend_mode: str = "normal"
    preserve_alpha: bool = False
    output_format: str = "png"


class AnimationExportRequest(BaseModel):
    image_id: str
    intensity: int = Field(default=80, ge=0, le=100)
    seed: Optional[int] = None
    chain: List[ChainItem] = Field(default_factory=list)
    opacity: int = Field(default=100, ge=0, le=100)
    blend_mode: str = "normal"
    preserve_alpha: bool = False
    frames: int = Field(default=8, ge=2, le=20)
    fps: int = Field(default=10, ge=1, le=24)
    anim_mode: str = "chaotic"  # 'chaotic' | 'pulse' | 'burst'
    output_format: str = "gif"  # 'gif' | 'webp'
    max_size: int = Field(default=720, ge=240, le=1280)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/")
async def serve_index():
    index_file = TEMPLATES_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="index.html not found")
    return FileResponse(index_file, media_type="text/html")


@app.get("/api/catalog")
async def get_catalog():
    return {
        "version": "2.0.0",
        "effects": EFFECTS_METADATA,
        "categories": CATEGORIES,
        "blend_modes": BLEND_MODES,
        "presets": PRESETS,
    }


@app.get("/api/effects")
async def get_effects_legacy():
    return {"effects": EFFECTS_METADATA}


@app.post("/api/upload")
async def upload_image(image: UploadFile = File(...)):
    if image.content_type and not image.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="El archivo subido no es una imagen válida.")

    content = await image.read()
    if not content:
        raise HTTPException(status_code=400, detail="Archivo vacío.")

    try:
        pil_img = Image.open(io.BytesIO(content))
        pil_img.load()
        try:
            pil_img = ImageOps.exif_transpose(pil_img)
        except Exception:
            pass
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo decodificar la imagen: {exc}")

    image_id = cache_put(pil_img, filename=image.filename or "image.png", size_kb=len(content) / 1024.0)
    entry = IMAGE_CACHE[image_id]

    # Create display-friendly original preview URL
    disp = pil_img
    if max(disp.size) > 1600:
        scale = 1600 / max(disp.size)
        disp = disp.resize((max(1, int(disp.width * scale)), max(1, int(disp.height * scale))), Image.Resampling.LANCZOS)
    preview_fmt = "png" if entry["has_alpha"] else "webp"
    preview_url, _ = to_data_url(disp, fmt=preview_fmt)

    return {
        "status": "success",
        "image_id": image_id,
        "filename": entry["filename"],
        "width": entry["width"],
        "height": entry["height"],
        "has_alpha": entry["has_alpha"],
        "size_kb": entry["size_kb"],
        "preview_data": preview_url,
    }


@app.post("/api/render")
async def render_glitch(req: RenderRequest):
    t0 = time.perf_counter()
    entry = cache_get(req.image_id)
    src_img = entry["image"]

    chain_dicts = [{"id": c.id, "strength": c.strength} for c in req.chain]
    glitched_img, used_seed, applied = execute_pipeline(
        img=src_img,
        intensity=req.intensity,
        seed=req.seed,
        chain=chain_dicts,
        opacity=req.opacity,
        blend_mode=req.blend_mode,
        preserve_alpha=req.preserve_alpha,
        max_size=req.max_size,
    )

    fmt = "png" if (req.preserve_alpha and glitched_img.mode == "RGBA") else req.preview_format
    data_url, size_kb = to_data_url(glitched_img, fmt=fmt)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    return {
        "status": "success",
        "image_data": data_url,
        "width": entry["width"],
        "height": entry["height"],
        "preview_width": glitched_img.width,
        "preview_height": glitched_img.height,
        "size_kb": size_kb,
        "seed": used_seed,
        "intensity": req.intensity,
        "effects_applied": applied,
        "elapsed_ms": elapsed_ms,
    }


@app.post("/api/variants")
async def render_variants(req: VariantsRequest):
    t0 = time.perf_counter()
    entry = cache_get(req.image_id)
    src_img = entry["image"]

    all_ids = [e["id"] for e in EFFECTS_METADATA]
    locked_on_set = set(req.locked_on)
    locked_off_set = set(req.locked_off)
    base_chain = [{"id": c.id, "strength": c.strength} for c in req.chain]

    variants = []
    for _ in range(req.count):
        v_seed = random.randint(1, 999_999_999)
        v_int = req.intensity
        v_chain = [dict(c) for c in base_chain]
        v_blend = req.blend_mode
        v_opacity = req.opacity

        if req.mode == "mutate":
            v_int = max(15, min(100, req.intensity + random.randint(-15, 15)))
            for item in v_chain:
                item["strength"] = max(15, min(100, item["strength"] + random.randint(-22, 22)))
            # Optionally swap/add/remove 1 unlocked effect
            unlocked_in = [i for i, c in enumerate(v_chain) if c["id"] not in locked_on_set]
            available_new = [eid for eid in all_ids if eid not in locked_off_set and all(c["id"] != eid for c in v_chain)]
            roll = random.random()
            if roll < 0.45 and available_new:
                v_chain.append({"id": random.choice(available_new), "strength": random.randint(45, 90)})
            elif roll < 0.75 and len(unlocked_in) > 1:
                v_chain.pop(random.choice(unlocked_in))
            elif available_new and unlocked_in:
                idx = random.choice(unlocked_in)
                v_chain[idx] = {"id": random.choice(available_new), "strength": random.randint(45, 90)}
        elif req.mode == "chaos":
            v_int = random.randint(50, 98)
            pool = [eid for eid in all_ids if eid not in locked_off_set and eid not in locked_on_set]
            n_pick = random.randint(3, 6)
            picked = list(locked_on_set) + random.sample(pool, min(n_pick, len(pool)))
            random.shuffle(picked)
            v_chain = [{"id": eid, "strength": random.randint(40, 100)} for eid in picked]
            v_blend = random.choices(
                ["normal", "screen", "overlay", "difference", "exclusion", "hard_light"],
                weights=[0.65, 0.1, 0.08, 0.07, 0.05, 0.05],
            )[0]

        out_img, used_seed, applied = execute_pipeline(
            img=src_img,
            intensity=v_int,
            seed=v_seed,
            chain=v_chain,
            opacity=v_opacity,
            blend_mode=v_blend,
            preserve_alpha=req.preserve_alpha,
            max_size=req.max_size,
        )
        fmt = "png" if (req.preserve_alpha and out_img.mode == "RGBA") else "webp"
        data_url, _ = to_data_url(out_img, fmt=fmt)
        variants.append({
            "image_data": data_url,
            "seed": used_seed,
            "intensity": v_int,
            "chain": v_chain,
            "blend_mode": v_blend,
            "opacity": v_opacity,
            "effects_applied": applied,
        })

    return {
        "status": "success",
        "variants": variants,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }


@app.post("/api/commit-feedback")
async def commit_feedback(req: RenderRequest):
    """Render current chain at full resolution and register result as a new editable base image."""
    entry = cache_get(req.image_id)
    src_img = entry["image"]

    chain_dicts = [{"id": c.id, "strength": c.strength} for c in req.chain]
    glitched_img, used_seed, _ = execute_pipeline(
        img=src_img,
        intensity=req.intensity,
        seed=req.seed,
        chain=chain_dicts,
        opacity=req.opacity,
        blend_mode=req.blend_mode,
        preserve_alpha=req.preserve_alpha,
        max_size=0,
    )

    new_id = cache_put(glitched_img, filename=f"feedback_{used_seed}.png", size_kb=entry["size_kb"])
    disp = glitched_img
    if max(disp.size) > 1600:
        scale = 1600 / max(disp.size)
        disp = disp.resize((max(1, int(disp.width * scale)), max(1, int(disp.height * scale))), Image.Resampling.LANCZOS)
    fmt = "png" if (req.preserve_alpha and glitched_img.mode == "RGBA") else "webp"
    preview_url, _ = to_data_url(disp, fmt=fmt)

    return {
        "status": "success",
        "image_id": new_id,
        "width": glitched_img.width,
        "height": glitched_img.height,
        "has_alpha": glitched_img.mode == "RGBA",
        "preview_data": preview_url,
    }


@app.post("/api/export")
async def export_image(req: ExportRequest):
    entry = cache_get(req.image_id)
    src_img = entry["image"]

    chain_dicts = [{"id": c.id, "strength": c.strength} for c in req.chain]
    glitched_img, used_seed, _ = execute_pipeline(
        img=src_img,
        intensity=req.intensity,
        seed=req.seed,
        chain=chain_dicts,
        opacity=req.opacity,
        blend_mode=req.blend_mode,
        preserve_alpha=req.preserve_alpha,
        max_size=0,
    )

    raw_bytes, media_type, ext = encode_image_bytes(glitched_img, fmt=req.output_format, full_quality=True)
    filename = f"glitch_v2_seed_{used_seed}_int_{req.intensity}.{ext}"
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/export-animation")
async def export_animation(req: AnimationExportRequest):
    entry = cache_get(req.image_id)
    src_img = entry["image"]

    chain_dicts = [{"id": c.id, "strength": c.strength} for c in req.chain]
    anim_bytes = generate_animation_bytes(
        img=src_img,
        intensity=req.intensity,
        seed=req.seed,
        chain=chain_dicts,
        opacity=req.opacity,
        blend_mode=req.blend_mode,
        preserve_alpha=req.preserve_alpha,
        frames=req.frames,
        fps=req.fps,
        fmt=req.output_format,
        max_size=req.max_size,
        mode=req.anim_mode,
    )

    ext = "webp" if req.output_format.lower() == "webp" else "gif"
    media_type = "image/webp" if ext == "webp" else "image/gif"
    filename = f"glitch_v2_anim_{req.seed or 'rnd'}_{req.frames}f.{ext}"
    return Response(
        content=anim_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# Legacy multipart endpoint preserved for backwards compatibility
@app.post("/api/glitch")
async def legacy_glitch_endpoint(
    image: UploadFile = File(...),
    intensity: int = Form(80),
    seed: Optional[int] = Form(None),
    effects: Optional[str] = Form(""),
    max_size: int = Form(1600),
    output_format: str = Form("png"),
):
    t0 = time.perf_counter()
    content = await image.read()
    input_image = Image.open(io.BytesIO(content))
    input_image.load()
    selected = [e.strip() for e in effects.split(",") if e.strip()] if effects else None
    glitched_img, used_seed, applied = execute_pipeline(
        img=input_image, intensity=intensity, seed=seed, selected_effects=selected, max_size=max_size
    )
    data_url, size_kb = to_data_url(glitched_img, fmt=output_format)
    return JSONResponse(
        content={
            "status": "success",
            "image_data": data_url,
            "width": glitched_img.width,
            "height": glitched_img.height,
            "size_kb": size_kb,
            "seed": used_seed,
            "intensity": intensity,
            "effects_applied": applied,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "format": output_format.lower(),
        }
    )


if __name__ == "__main__":
    print("=======================================================")
    print(" ⚡ Starting GLITCH ART STUDIO v2.0 Web Server")
    print(" 🌐 Access UI at: http://127.0.0.1:8000")
    print("=======================================================")
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
