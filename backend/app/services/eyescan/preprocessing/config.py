"""Preprocessing configuration and version tracking for EyeScan."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass

PREPROCESSING_VERSION = "1.0.0"


@dataclass(frozen=True)
class PreprocessingConfig:
    """Single source of truth for the preprocessing pipeline.

    Change the ``version`` whenever a value below changes so every stored result
    can be traced back to the exact preprocessing that produced it.
    """

    version: str = PREPROCESSING_VERSION
    output_size: int = 512

    # Enhancement options — off by default: enhancement is never assumed to help.
    apply_clahe: bool = False
    clahe_clip_limit: float = 2.0
    clahe_tile_grid: int = 8
    apply_illumination_norm: bool = False
    illumination_blur_sigma: float = 25.0

    # Hard gates (fail -> UNGRADABLE)
    min_hard_dimension: int = 300
    min_retina_area_fraction: float = 0.08
    brightness_hard_dark: float = 25.0
    brightness_hard_bright: float = 235.0
    blur_hard_min: float = 12.0

    # Soft gates (fail/warn -> RECAPTURE_REQUIRED)
    min_good_dimension: int = 512
    min_good_retina_area_fraction: float = 0.15
    max_center_offset: float = 0.20
    min_circularity: float = 0.55
    brightness_min_good: float = 45.0
    brightness_max_good: float = 205.0
    contrast_min_good: float = 8.0
    blur_min_good: float = 60.0
    glare_warn_fraction: float = 0.02
    glare_fail_fraction: float = 0.08

    def to_dict(self) -> dict:
        return asdict(self)

    def config_hash(self) -> str:
        payload = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @classmethod
    def enhanced(cls) -> "PreprocessingConfig":
        """Preset with CLAHE and illumination normalisation switched on."""
        return cls(apply_clahe=True, apply_illumination_norm=True)
