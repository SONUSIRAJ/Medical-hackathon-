"""PyTorch dataset over the EyeScan manifest using the Milestone 2 preprocessing pipeline.

Images are always read from the manifest's ``relative_path`` (resolved against
the repository root unless absolute), preprocessed with ``preprocess_image`` and
returned as ImageNet-normalised float32 tensors shaped (3, image_size, image_size).
"""

from __future__ import annotations

import csv
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.eyescan.preprocessing import PreprocessingConfig, preprocess_image  # noqa: E402
from app.services.eyescan.preprocessing.transforms import normalize_imagenet, to_float01  # noqa: E402

_REPO_ROOT_STR = str(REPO_ROOT)
if _REPO_ROOT_STR not in sys.path:
    sys.path.insert(0, _REPO_ROOT_STR)
from ml.eyescan.training.splits import (  # noqa: E402
    TEST_PARTITION_NAMES,
    VAL_PARTITION_NAMES,
    load_split_map,
    read_manifest_rows,
)


def _resolve(path_value: str) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else (REPO_ROOT / path)


def rows_for_split(
    manifest_path: str | Path,
    dataset: str,
    split: str,
    split_csv: Optional[str | Path] = None,
) -> List[Dict[str, str]]:
    """Return manifest rows for one dataset and split.

    If ``split_csv`` is given, the split assignment comes from that file.
    Otherwise it falls back to the manifest's own ``partition`` column.
    """
    rows = [r for r in read_manifest_rows(manifest_path) if (r.get("dataset") or "").strip().lower() == dataset.strip().lower()]
    if split_csv is not None:
        mapping = load_split_map(split_csv)
        selected = [r for r in rows if mapping.get((r.get("dataset", ""), r["image_id"])) == split]
    else:
        wanted = split.strip().lower()
        if wanted == "train":
            selected = [r for r in rows if (r.get("partition") or "").strip().lower() == "train"]
        elif wanted == "val":
            selected = [r for r in rows if (r.get("partition") or "").strip().lower() in VAL_PARTITION_NAMES]
        elif wanted == "test":
            selected = [r for r in rows if (r.get("partition") or "").strip().lower() in TEST_PARTITION_NAMES]
        else:
            raise ValueError(f"Unknown split '{split}'")
    selected.sort(key=lambda r: r["image_id"].lower())
    return selected


def _augment(rgb: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Deterministic, label-preserving augmentation for retinal photos."""
    out = rgb
    if rng.random() < 0.5:
        out = np.ascontiguousarray(out[:, ::-1])

    angle = float(rng.uniform(-10.0, 10.0))
    if abs(angle) > 0.5:
        height, width = out.shape[:2]
        matrix = cv2.getRotationMatrix2D((width / 2.0, height / 2.0), angle, 1.0)
        out = cv2.warpAffine(out, matrix, (width, height), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    contrast = float(rng.uniform(0.90, 1.10))
    brightness = float(rng.uniform(-12.0, 12.0))
    out = np.clip(out.astype(np.float32) * contrast + brightness, 0, 255).astype(np.uint8)
    return out


class ManifestRetinalDataset:
    """Map-style dataset: item = {"image": tensor, "label": int, "image_id": str}."""

    def __init__(
        self,
        rows: Sequence[Dict[str, str]],
        *,
        image_size: int = 384,
        augment: bool = False,
        seed: int = 42,
        preprocessing_config: Optional[PreprocessingConfig] = None,
        max_samples: Optional[int] = None,
        cache_dir: Optional[str | Path] = None,
    ):
        self.rows = list(rows)
        if max_samples is not None:
            self.rows = self.rows[: int(max_samples)]
        if not self.rows:
            raise ValueError("ManifestRetinalDataset received no rows")
        self.image_size = int(image_size)
        self.augment = bool(augment)
        self.seed = int(seed)
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self._base_config = preprocessing_config or PreprocessingConfig()
        # Respect the requested image size unless the caller passed an explicit config.
        if preprocessing_config is None:
            self._base_config = PreprocessingConfig(output_size=self.image_size)
        self._epoch = 0

        import torch  # local import so metrics-only users do not need torch

        self._torch = torch
        self.labels = [int(float(row["label"])) for row in self.rows]

    def set_epoch(self, epoch: int) -> None:
        self._epoch = int(epoch)

    def __len__(self) -> int:
        return len(self.rows)

    def _rng(self, index: int) -> np.random.Generator:
        return np.random.default_rng(self.seed + index + self._epoch * 1_000_003)

    def cache_path(self, row: Dict[str, str]) -> Optional[Path]:
        """Location of the cached preprocessed image for a manifest row (None when caching is off)."""
        if self.cache_dir is None:
            return None
        dataset = (row.get("dataset") or "dataset").strip() or "dataset"
        return self.cache_dir / dataset / f"{row['image_id']}_{self.image_size}.npz"

    def _write_cache(self, path: Path, rgb: np.ndarray, quality_result: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp.npz")
        np.savez(tmp, image=rgb, quality=np.array(quality_result))
        os.replace(tmp, path)

    def __getitem__(self, index: int) -> Dict[str, object]:
        row = self.rows[index]
        cache_path = self.cache_path(row)
        rgb: Optional[np.ndarray] = None
        quality_result: Optional[str] = None
        if cache_path is not None and cache_path.exists():
            try:
                with np.load(cache_path) as cached:
                    candidate = cached["image"]
                    if candidate.shape == (self.image_size, self.image_size, 3) and candidate.dtype == np.uint8:
                        rgb = candidate
                        quality_result = str(cached["quality"]) if "quality" in cached.files else "CACHED"
            except Exception:  # corrupt or partial cache entry: fall back to the source image
                rgb = None
        if rgb is None:
            path = _resolve(row["relative_path"])
            result = preprocess_image(path, self._base_config)
            rgb = result.image
            quality_result = result.quality.result
            if cache_path is not None:
                self._write_cache(cache_path, rgb, quality_result)
        if self.augment:
            rgb = _augment(rgb, self._rng(index))
        tensor = self._torch.from_numpy(normalize_imagenet(rgb).transpose(2, 0, 1).astype(np.float32))
        return {
            "image": tensor,
            "label": int(float(row["label"])),
            "image_id": row["image_id"],
            "quality_result": quality_result,
        }

    def label_counts(self) -> Dict[int, int]:
        counts: Dict[int, int] = {}
        for label in self.labels:
            counts[label] = counts.get(label, 0) + 1
        return counts
