"""Image-quality heuristics for EyeScan (OpenCV + NumPy).

Produces one of three outcomes — ``GOOD_QUALITY``, ``RECAPTURE_REQUIRED`` or
``UNGRADABLE`` — with a value, threshold and plain-language explanation for
every check. An ``UNGRADABLE`` image must never be passed to the DR model.

These are deterministic image-quality heuristics, not a clinical assessment.
A learned quality classifier can be added later when properly labelled quality
data exists; nothing here invents quality labels.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import cv2
import numpy as np

from .config import PreprocessingConfig
from .retinal_crop import RetinalRegion, detect_retinal_region

QUALITY_GOOD = "GOOD_QUALITY"
QUALITY_RECAPTURE = "RECAPTURE_REQUIRED"
QUALITY_UNGRADABLE = "UNGRADABLE"
QUALITY_RESULTS = (QUALITY_GOOD, QUALITY_RECAPTURE, QUALITY_UNGRADABLE)


@dataclass
class QualityCheck:
    name: str
    status: str  # "pass" | "warn" | "fail"
    value: Optional[float]
    threshold: str
    message: str
    critical: bool = False

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status,
            "value": self.value,
            "threshold": self.threshold,
            "message": self.message,
            "critical": self.critical,
        }


@dataclass
class QualityAssessment:
    result: str
    checks: List[QualityCheck] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)
    metrics: Dict[str, Optional[float]] = field(default_factory=dict)
    config_version: str = ""
    config_hash: str = ""

    def to_dict(self) -> dict:
        return {
            "result": self.result,
            "checks": [c.to_dict() for c in self.checks],
            "reasons": list(self.reasons),
            "metrics": dict(self.metrics),
            "config_version": self.config_version,
            "config_hash": self.config_hash,
        }


def _luminance(rgb: np.ndarray) -> np.ndarray:
    array = rgb.astype(np.float32)
    return 0.299 * array[:, :, 0] + 0.587 * array[:, :, 1] + 0.114 * array[:, :, 2]


def _masked_values(lum: np.ndarray, mask: Optional[np.ndarray]) -> np.ndarray:
    if mask is None:
        return lum.reshape(-1)
    selector = mask > 0
    if not selector.any():
        return lum.reshape(-1)
    return lum[selector]


def _blur_laplacian_variance(rgb: np.ndarray, mask: Optional[np.ndarray]) -> float:
    """Laplacian variance on a 512-px max-dimension copy so the threshold is scale-stable."""
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    height, width = gray.shape[:2]
    scale = 512.0 / float(max(height, width))
    if scale < 1.0:
        new_size = (max(1, int(round(width * scale))), max(1, int(round(height * scale))))
        gray = cv2.resize(gray, new_size, interpolation=cv2.INTER_AREA)
        if mask is not None:
            mask = cv2.resize(mask, new_size, interpolation=cv2.INTER_NEAREST)
    laplacian = cv2.Laplacian(gray, cv2.CV_32F)
    if mask is not None:
        selector = mask > 0
        if selector.any():
            return float(laplacian[selector].var())
    return float(laplacian.var())


def _glare_fraction(rgb: np.ndarray, mask: Optional[np.ndarray]) -> float:
    array = rgb.astype(np.float32)
    lum = _luminance(rgb)
    saturated = (lum >= 245.0) | ((array[:, :, 0] >= 250) & (array[:, :, 1] >= 250) & (array[:, :, 2] >= 250))
    values = saturated.reshape(-1) if mask is None else saturated[mask > 0]
    if values.size == 0:
        return 0.0
    return float(values.mean())


def assess_quality(
    rgb: np.ndarray,
    config: Optional[PreprocessingConfig] = None,
    region: Optional[RetinalRegion] = None,
) -> QualityAssessment:
    """Assess image quality and return the outcome with explanations."""
    cfg = config or PreprocessingConfig()
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError("assess_quality expects an RGB uint8 array of shape (H, W, 3)")

    height, width = rgb.shape[:2]
    if region is None:
        region = detect_retinal_region(rgb)
    mask = region.mask if region.found else None
    lum = _luminance(rgb)

    values = _masked_values(lum, mask)
    brightness_mean = float(values.mean()) if values.size else 0.0
    contrast_std = float(values.std()) if values.size else 0.0
    blur_var = _blur_laplacian_variance(rgb, mask)
    glare = _glare_fraction(rgb, mask)

    array = rgb.astype(np.float32)
    if mask is not None:
        selector = mask > 0
        mean_r = float(array[:, :, 0][selector].mean()) if selector.any() else 0.0
        mean_g = float(array[:, :, 1][selector].mean()) if selector.any() else 0.0
        mean_b = float(array[:, :, 2][selector].mean()) if selector.any() else 0.0
    else:
        mean_r = float(array[:, :, 0].mean())
        mean_g = float(array[:, :, 1].mean())
        mean_b = float(array[:, :, 2].mean())

    checks: List[QualityCheck] = []

    # 1. Resolution
    min_side = min(width, height)
    if min_side < cfg.min_hard_dimension:
        checks.append(
            QualityCheck(
                "resolution",
                "fail",
                float(min_side),
                f">= {cfg.min_hard_dimension}px (hard), >= {cfg.min_good_dimension}px (recommended)",
                f"Image is {width}x{height}px; too small to analyse reliably.",
                critical=True,
            )
        )
    elif min_side < cfg.min_good_dimension:
        checks.append(
            QualityCheck(
                "resolution",
                "warn",
                float(min_side),
                f">= {cfg.min_good_dimension}px recommended",
                f"Image is {width}x{height}px; below the recommended {cfg.min_good_dimension}px minimum — recapture at higher resolution if possible.",
            )
        )
    else:
        checks.append(
            QualityCheck(
                "resolution",
                "pass",
                float(min_side),
                f">= {cfg.min_good_dimension}px recommended",
                "Resolution is sufficient.",
            )
        )

    # 2. Retinal region present
    if not region.found:
        checks.append(
            QualityCheck(
                "retinal_region",
                "fail",
                0.0,
                f"retinal area >= {cfg.min_retina_area_fraction:.2f} of the frame",
                "Retinal region not detected — the image appears blank, too dark, or is not a fundus photograph.",
                critical=True,
            )
        )
    else:
        checks.append(
            QualityCheck(
                "retinal_region",
                "pass",
                float(region.area_fraction),
                f"retinal area >= {cfg.min_retina_area_fraction:.2f} of the frame",
                "Retinal region detected.",
            )
        )

        # 3. Framing — coverage
        if region.area_fraction < cfg.min_good_retina_area_fraction:
            checks.append(
                QualityCheck(
                    "framing_coverage",
                    "warn",
                    float(region.area_fraction),
                    f">= {cfg.min_good_retina_area_fraction:.2f} of the frame",
                    f"Retinal region covers {region.area_fraction * 100:.0f}% of the frame; it is small in the frame — move closer or zoom so the retina fills most of the image.",
                )
            )
        else:
            checks.append(
                QualityCheck(
                    "framing_coverage",
                    "pass",
                    float(region.area_fraction),
                    f">= {cfg.min_good_retina_area_fraction:.2f} of the frame",
                    "Retinal region fills the frame adequately.",
                )
            )

        # 4. Framing — centring
        if region.center_offset > cfg.max_center_offset:
            checks.append(
                QualityCheck(
                    "framing_centre",
                    "warn",
                    float(region.center_offset),
                    f"<= {cfg.max_center_offset:.2f} (0 = centred)",
                    f"Retinal region is off-centre (offset {region.center_offset:.2f}); centre the eye in the frame.",
                )
            )
        else:
            checks.append(
                QualityCheck(
                    "framing_centre",
                    "pass",
                    float(region.center_offset),
                    f"<= {cfg.max_center_offset:.2f} (0 = centred)",
                    "Retinal region is well centred.",
                )
            )

        # 5. Framing — shape plausibility
        if region.circularity < cfg.min_circularity:
            checks.append(
                QualityCheck(
                    "framing_shape",
                    "warn",
                    float(region.circularity),
                    f">= {cfg.min_circularity:.2f} (1.0 = circle)",
                    f"Retinal region shape is irregular (circularity {region.circularity:.2f}) — possible incomplete capture or eyelid/artefact occlusion.",
                )
            )
        else:
            checks.append(
                QualityCheck(
                    "framing_shape",
                    "pass",
                    float(region.circularity),
                    f">= {cfg.min_circularity:.2f} (1.0 = circle)",
                    "Retinal region shape is plausible.",
                )
            )

    # 6. Brightness (exposure)
    if brightness_mean < cfg.brightness_hard_dark or brightness_mean > cfg.brightness_hard_bright:
        checks.append(
            QualityCheck(
                "brightness",
                "fail",
                brightness_mean,
                f"between {cfg.brightness_hard_dark:.0f} and {cfg.brightness_hard_bright:.0f} (hard), "
                f"{cfg.brightness_min_good:.0f}-{cfg.brightness_max_good:.0f} recommended",
                "Image is severely under-exposed." if brightness_mean < cfg.brightness_hard_dark else "Image is severely over-exposed.",
                critical=True,
            )
        )
    elif brightness_mean < cfg.brightness_min_good or brightness_mean > cfg.brightness_max_good:
        checks.append(
            QualityCheck(
                "brightness",
                "warn",
                brightness_mean,
                f"between {cfg.brightness_min_good:.0f} and {cfg.brightness_max_good:.0f} (mean luminance)",
                "Image is too dark." if brightness_mean < cfg.brightness_min_good else "Image is too bright.",
            )
        )
    else:
        checks.append(
            QualityCheck(
                "brightness",
                "pass",
                brightness_mean,
                f"between {cfg.brightness_min_good:.0f} and {cfg.brightness_max_good:.0f} (mean luminance)",
                "Exposure is acceptable.",
            )
        )

    # 7. Contrast
    if contrast_std < cfg.contrast_min_good:
        checks.append(
            QualityCheck(
                "contrast",
                "warn",
                contrast_std,
                f">= {cfg.contrast_min_good:.0f} (luminance std. dev.)",
                "Low contrast — retinal detail may be hard to see; recapture with better focus and illumination.",
            )
        )
    else:
        checks.append(
            QualityCheck(
                "contrast",
                "pass",
                contrast_std,
                f">= {cfg.contrast_min_good:.0f} (luminance std. dev.)",
                "Contrast is acceptable.",
            )
        )

    # 8. Blur (Laplacian variance)
    if blur_var < cfg.blur_hard_min:
        checks.append(
            QualityCheck(
                "blur",
                "fail",
                blur_var,
                f">= {cfg.blur_hard_min:.0f} (hard), >= {cfg.blur_min_good:.0f} recommended",
                "Image is too blurred to analyse — refocus and recapture.",
                critical=True,
            )
        )
    elif blur_var < cfg.blur_min_good:
        checks.append(
            QualityCheck(
                "blur",
                "warn",
                blur_var,
                f">= {cfg.blur_min_good:.0f} recommended",
                "Image looks soft or slightly out of focus — refocus and recapture if possible.",
            )
        )
    else:
        checks.append(
            QualityCheck(
                "blur",
                "pass",
                blur_var,
                f">= {cfg.blur_min_good:.0f} recommended",
                "Sharpness is acceptable.",
            )
        )

    # 9. Glare
    if glare > cfg.glare_fail_fraction:
        checks.append(
            QualityCheck(
                "glare",
                "warn",
                glare,
                f"<= {cfg.glare_fail_fraction:.2f} of retinal pixels saturated",
                f"Strong glare/reflection covers {glare * 100:.1f}% of the retina — reduce illumination or reposition.",
            )
        )
    elif glare > cfg.glare_warn_fraction:
        checks.append(
            QualityCheck(
                "glare",
                "warn",
                glare,
                f"<= {cfg.glare_warn_fraction:.2f} of retinal pixels saturated",
                f"Possible glare/reflection on {glare * 100:.1f}% of the retina — check the image before analysis.",
            )
        )
    else:
        checks.append(
            QualityCheck(
                "glare",
                "pass",
                glare,
                f"<= {cfg.glare_warn_fraction:.2f} of retinal pixels saturated",
                "No significant glare detected.",
            )
        )

    # 10. Colour plausibility (fundus photographs are red-dominant)
    if mean_b > mean_r:
        checks.append(
            QualityCheck(
                "colour_balance",
                "warn",
                float(mean_r - mean_b),
                "mean red channel >= mean blue channel",
                "Unusual colour balance (red channel is not dominant) — check this is a retinal photograph.",
            )
        )
    else:
        checks.append(
            QualityCheck(
                "colour_balance",
                "pass",
                float(mean_r - mean_b),
                "mean red channel >= mean blue channel",
                "Colour balance is consistent with a retinal photograph.",
            )
        )

    critical_fail = any(c.status == "fail" and c.critical for c in checks)
    any_issue = any(c.status in ("warn", "fail") for c in checks)
    if critical_fail:
        result = QUALITY_UNGRADABLE
    elif any_issue:
        result = QUALITY_RECAPTURE
    else:
        result = QUALITY_GOOD

    reasons = [c.message for c in checks if c.status != "pass"]
    metrics: Dict[str, Optional[float]] = {
        "width": float(width),
        "height": float(height),
        "brightness_mean": brightness_mean,
        "contrast_std": contrast_std,
        "blur_laplacian_var": blur_var,
        "glare_fraction": glare,
        "mean_r": mean_r,
        "mean_g": mean_g,
        "mean_b": mean_b,
        **region.to_metrics(),
    }

    return QualityAssessment(
        result=result,
        checks=checks,
        reasons=reasons,
        metrics=metrics,
        config_version=cfg.version,
        config_hash=cfg.config_hash(),
    )
