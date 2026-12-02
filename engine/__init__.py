"""
engine/__init__.py
Glitch Art Studio v2.0 Engine Package.
"""

from .catalog import BLEND_MODES, CATEGORIES, EFFECT_MAP, EFFECTS_METADATA, PRESETS
from .pipeline import execute_pipeline, generate_animation_bytes, run_effect

__all__ = [
    "BLEND_MODES",
    "CATEGORIES",
    "EFFECT_MAP",
    "EFFECTS_METADATA",
    "PRESETS",
    "execute_pipeline",
    "generate_animation_bytes",
    "run_effect",
]
