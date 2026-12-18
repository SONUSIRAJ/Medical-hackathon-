"""EyeScan preprocessing package (OpenCV, NumPy, Pillow — no torch dependency)."""

from .config import PREPROCESSING_VERSION, PreprocessingConfig
from .image_loader import (
    DEFAULT_ALLOWED_FORMATS,
    DEFAULT_MAX_BYTES,
    LoadedImage,
    ImageLoadError,
    load_image,
)
from .image_quality import (
    QUALITY_GOOD,
    QUALITY_RECAPTURE,
    QUALITY_UNGRADABLE,
    QUALITY_RESULTS,
    QualityAssessment,
    QualityCheck,
    assess_quality,
)
from .pipeline import (
    PreprocessingResult,
    preprocess_image,
    save_comparison_visualisation,
    save_preprocessing_visualisation,
)
from .retinal_crop import RetinalRegion, detect_retinal_region

__all__ = [
    "PREPROCESSING_VERSION",
    "PreprocessingConfig",
    "LoadedImage",
    "ImageLoadError",
    "load_image",
    "DEFAULT_ALLOWED_FORMATS",
    "DEFAULT_MAX_BYTES",
    "RetinalRegion",
    "detect_retinal_region",
    "QualityCheck",
    "QualityAssessment",
    "assess_quality",
    "QUALITY_GOOD",
    "QUALITY_RECAPTURE",
    "QUALITY_UNGRADABLE",
    "QUALITY_RESULTS",
    "PreprocessingResult",
    "preprocess_image",
    "save_comparison_visualisation",
    "save_preprocessing_visualisation",
]
