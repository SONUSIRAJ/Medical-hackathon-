"""Safe retinal image loading and validation for EyeScan (PIL + NumPy).

Validates the actual file content, not only the declared MIME type, before any
pixel work happens. Raises ``ImageLoadError`` with a machine-readable ``code``
so the API layer can return a useful 4xx without leaking internals.
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Optional, Tuple, Union

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

DEFAULT_MAX_BYTES = 25 * 1024 * 1024  # 25 MB
DEFAULT_ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
DEFAULT_MIN_DIMENSION = 64


class ImageLoadError(ValueError):
    """Raised when an image cannot be accepted; ``code`` identifies the reason."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class LoadedImage:
    image: np.ndarray  # RGB uint8, shape (H, W, 3)
    width: int
    height: int
    format: str
    mode: str
    size_bytes: int
    source: str

    def to_metadata(self) -> dict:
        return {
            "width": self.width,
            "height": self.height,
            "format": self.format,
            "mode": self.mode,
            "size_bytes": self.size_bytes,
            "source": self.source,
        }


def _to_rgb(img: Image.Image) -> Image.Image:
    """Convert any decoded PIL image to RGB, compositing transparency on black."""
    if img.mode == "RGB":
        return img
    if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (0, 0, 0))
        background.paste(rgba, mask=rgba.split()[-1])
        return background
    if img.mode == "P":
        return img.convert("RGB")
    return img.convert("RGB")


def load_image(
    source: Union[str, Path, bytes, bytearray],
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    allowed_formats: Optional[frozenset] = DEFAULT_ALLOWED_FORMATS,
    min_dimension: int = DEFAULT_MIN_DIMENSION,
) -> LoadedImage:
    """Load and validate an image from a path or raw bytes.

    Checks: non-empty, size limit, real decodable image (``PIL.Image.verify``
    plus a full decode), allowed container format, minimum dimensions,
    EXIF orientation applied, RGB output.
    """
    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
        source_label = "bytes"
    else:
        path = Path(source)
        source_label = str(path)
        if not path.is_file():
            raise ImageLoadError("file_not_found", f"Image file not found: {path}")
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise ImageLoadError("read_error", f"Cannot read image file: {exc}") from exc

    if len(data) == 0:
        raise ImageLoadError("empty_file", "Uploaded image is empty.")
    if len(data) > max_bytes:
        raise ImageLoadError(
            "file_too_large",
            f"Image is {len(data) / (1024 * 1024):.1f} MB; maximum is {max_bytes / (1024 * 1024):.1f} MB.",
        )

    try:
        with Image.open(BytesIO(data)) as probe:
            detected_format = (probe.format or "").upper()
            if allowed_formats and detected_format not in allowed_formats:
                raise ImageLoadError(
                    "unsupported_format",
                    f"File format '{detected_format or 'unknown'}' is not supported; allowed: {sorted(allowed_formats)}.",
                )
            probe.verify()

        with Image.open(BytesIO(data)) as img:
            img = ImageOps.exif_transpose(img)
            img.load()
            mode = img.mode
            width, height = img.size
            if width < min_dimension or height < min_dimension:
                raise ImageLoadError(
                    "image_too_small",
                    f"Image is {width}x{height}px; minimum accepted dimension is {min_dimension}px.",
                )
            rgb = _to_rgb(img)
            rgb.load()
            array = np.asarray(rgb, dtype=np.uint8)
    except ImageLoadError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise ImageLoadError("invalid_image", f"The file is not a readable image: {exc}") from exc

    if array.ndim != 3 or array.shape[2] != 3:
        raise ImageLoadError("invalid_image", f"Unexpected decoded shape: {array.shape}")

    return LoadedImage(
        image=np.ascontiguousarray(array),
        width=int(array.shape[1]),
        height=int(array.shape[0]),
        format=detected_format,
        mode=mode,
        size_bytes=len(data),
        source=source_label,
    )
