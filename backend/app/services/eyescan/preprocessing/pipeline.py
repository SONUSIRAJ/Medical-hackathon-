"""EyeScan preprocessing pipeline: load → quality assessment → crop → enhance → resize."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import cv2
import numpy as np

from .config import PreprocessingConfig
from .enhancement import apply_clahe, normalize_illumination
from .image_loader import ImageLoadError, LoadedImage, load_image
from .image_quality import QUALITY_GOOD, QualityAssessment, assess_quality
from .retinal_crop import RetinalRegion, detect_retinal_region
from .transforms import crop_square, resize_with_pad


@dataclass
class PreprocessingResult:
    image: np.ndarray  # processed RGB uint8 (output_size x output_size)
    quality: QualityAssessment
    region: RetinalRegion
    config_version: str
    config_hash: str
    config: Dict[str, object]
    steps: List[Dict[str, object]]
    source_metadata: Dict[str, object]
    original_size: Tuple[int, int]  # (width, height)
    output_size: Tuple[int, int]  # (width, height)

    @property
    def proceed_to_model(self) -> bool:
        """Only GOOD_QUALITY images may proceed to DR prediction."""
        return self.quality.result == QUALITY_GOOD

    def to_summary(self) -> dict:
        """JSON-serialisable summary (no pixel arrays) for storage and audit."""
        return {
            "quality": self.quality.to_dict(),
            "proceed_to_model": self.proceed_to_model,
            "config_version": self.config_version,
            "config_hash": self.config_hash,
            "config": self.config,
            "steps": self.steps,
            "source": self.source_metadata,
            "original_size": {"width": self.original_size[0], "height": self.original_size[1]},
            "output_size": {"width": self.output_size[0], "height": self.output_size[1]},
        }


def preprocess_image(
    source: Union[str, Path, bytes, bytearray],
    config: Optional[PreprocessingConfig] = None,
) -> PreprocessingResult:
    """Run the full preprocessing pipeline on an image path or raw bytes."""
    cfg = config or PreprocessingConfig()
    loaded: LoadedImage = load_image(source)
    rgb = loaded.image
    steps: List[Dict[str, object]] = [{"step": "load", "detail": loaded.to_metadata()}]

    region = detect_retinal_region(rgb)
    steps.append({"step": "detect_retinal_region", "detail": region.to_metrics()})

    quality = assess_quality(rgb, cfg, region)
    steps.append(
        {
            "step": "assess_quality",
            "detail": {"result": quality.result, "reasons": list(quality.reasons)},
        }
    )

    if region.found and region.bbox is not None:
        processed = crop_square(rgb, region.bbox, cfg.output_size)
        steps.append(
            {
                "step": "crop_and_resize",
                "detail": {"bbox": list(region.bbox), "output_size": cfg.output_size},
            }
        )
    else:
        processed = resize_with_pad(rgb, cfg.output_size)
        steps.append(
            {
                "step": "crop_and_resize",
                "detail": {"bbox": None, "fallback": "full_frame_padded", "output_size": cfg.output_size},
            }
        )

    if cfg.apply_illumination_norm:
        processed = normalize_illumination(processed, sigma=cfg.illumination_blur_sigma)
        steps.append({"step": "illumination_normalisation", "detail": {"sigma": cfg.illumination_blur_sigma}})
    if cfg.apply_clahe:
        processed = apply_clahe(processed, clip_limit=cfg.clahe_clip_limit, tile_grid=cfg.clahe_tile_grid)
        steps.append({"step": "clahe", "detail": {"clip_limit": cfg.clahe_clip_limit, "tile_grid": cfg.clahe_tile_grid}})

    return PreprocessingResult(
        image=processed,
        quality=quality,
        region=region,
        config_version=cfg.version,
        config_hash=cfg.config_hash(),
        config=cfg.to_dict(),
        steps=steps,
        source_metadata=loaded.to_metadata(),
        original_size=(loaded.width, loaded.height),
        output_size=(int(processed.shape[1]), int(processed.shape[0])),
    )


def _fit_height(image: np.ndarray, target_height: int) -> np.ndarray:
    height, width = image.shape[:2]
    scale = float(target_height) / float(height)
    new_size = (max(1, int(round(width * scale))), int(target_height))
    interpolation = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
    return cv2.resize(image, new_size, interpolation=interpolation)


def save_comparison_visualisation(
    original_rgb: np.ndarray,
    processed_rgb: np.ndarray,
    out_path: Union[str, Path],
    *,
    target_height: int = 384,
) -> str:
    """Write a side-by-side original-vs-processed PNG for visual inspection."""
    left = _fit_height(original_rgb, target_height)
    right = _fit_height(processed_rgb, target_height)
    gap = 16
    header = 28
    width = left.shape[1] + gap + right.shape[1]
    canvas = np.full((header + target_height, width, 3), 255, dtype=np.uint8)
    canvas[header:header + target_height, 0:left.shape[1]] = left
    canvas[header:header + target_height, left.shape[1] + gap:] = right
    cv2.putText(
        canvas,
        f"Original {original_rgb.shape[1]}x{original_rgb.shape[0]}",
        (8, 19),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (0, 0, 0),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        f"Processed {processed_rgb.shape[1]}x{processed_rgb.shape[0]}",
        (left.shape[1] + gap + 8, 19),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (0, 0, 0),
        1,
        cv2.LINE_AA,
    )
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    written = cv2.imwrite(str(destination), cv2.cvtColor(canvas, cv2.COLOR_RGB2BGR))
    if not written:
        raise OSError(f"Could not write preprocessing visualisation to {destination}")
    return str(destination)


def save_preprocessing_visualisation(
    original_rgb: np.ndarray,
    result: PreprocessingResult,
    out_path: Union[str, Path],
    *,
    target_height: int = 384,
) -> str:
    """Convenience wrapper using a pipeline result."""
    return save_comparison_visualisation(
        original_rgb, result.image, out_path, target_height=target_height
    )
