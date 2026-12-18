# EyeScan — image preprocessing and quality pipeline

**Milestone 2 documentation.** Code lives in `backend/app/services/eyescan/preprocessing/` (OpenCV, NumPy, Pillow — no PyTorch and no new dependencies). Tests: `tests/test_eyescan_preprocessing.py` (36 tests).

This is a research-prototype preprocessing pipeline. Quality assessment is heuristic image-quality checking, **not** a clinical assessment; no DR prediction exists yet and none of these thresholds has been validated on real clinical data (none is available in the project yet).

## Pipeline order

```
load_image → detect_retinal_region → assess_quality → crop_square → [optional enhance] → resize → PreprocessingResult
```

| Step | Module | What it does |
|---|---|---|
| 1. Load & validate | `image_loader.py` | Accepts a path or raw bytes. Checks: non-empty, ≤ 25 MB, real decodable image (`PIL.Image.verify` + full decode), allowed format (JPEG / PNG / WEBP by default), minimum dimensions (64 px), applies EXIF orientation, composites alpha on black, converts to RGB uint8. Raises `ImageLoadError` with a machine-readable `code`. |
| 2. Retinal region | `retinal_crop.py` | Grayscale threshold (> 12) → morphological close/open → largest connected component → filled contour mask → bounding box. Computes area fraction, circularity (`4πA/P²`) and normalised centre offset. Returns `found=False` with a reason if no adequate region exists (blank/dark/non-fundus image). |
| 3. Quality assessment | `image_quality.py` | 10 deterministic checks (below) → `GOOD_QUALITY` / `RECAPTURE_REQUIRED` / `UNGRADABLE`, with value, threshold and explanation for every check. |
| 4. Crop & resize | `transforms.py` | Crop the retinal bbox, pad to a square with black, resize to `output_size` (default 512×512, `INTER_AREA` when shrinking). If no retinal region was found, the full frame is padded and resized (fallback, flagged in the trace). |
| 5. Optional enhancement | `enhancement.py` | Off by default. `apply_clahe` (LAB L channel, clip 2.0, 8×8 grid) and `normalize_illumination` (subtract Gaussian blur, σ = 25). A `PreprocessingConfig.enhanced()` preset switches both on. |
| 6. Result | `pipeline.py` | `PreprocessingResult` with processed RGB array, quality assessment, region, config version + hash, full step trace, source metadata, original/output sizes, and `proceed_to_model` (True **only** for `GOOD_QUALITY`). `to_summary()` returns a JSON-serialisable dict with no pixel arrays. |
| 7. Visualisation | `pipeline.py` | `save_comparison_visualisation(original_rgb, processed_rgb, out_path)` / `save_preprocessing_visualisation(original_rgb, result, out_path)` writes a side-by-side PNG labelled `Original WxH` / `Processed WxH` for manual inspection. |

## Quality checks and thresholds

Configured in `PreprocessingConfig` (`config.py`); change `version` when any value changes.

| Check | Value | Hard fail (→ UNGRADABLE) | Soft fail (→ RECAPTURE_REQUIRED) |
|---|---|---|---|
| `resolution` | smaller side in px | < 300 | < 512 |
| `retinal_region` | region detected and area ≥ 0.08 | no region | — |
| `framing_coverage` | area fraction of the frame | — | < 0.15 |
| `framing_centre` | centre offset (0 = centred) | — | > 0.20 |
| `framing_shape` | circularity (1 = circle) | — | < 0.55 |
| `brightness` | mean luminance inside the retina | < 25 or > 235 | < 45 or > 205 |
| `contrast` | luminance std. dev. inside the retina | — | < 8 |
| `blur` | Laplacian variance on a 512-px max-dimension copy | < 12 | < 60 |
| `glare` | fraction of retinal pixels saturated (lum ≥ 245 or all channels ≥ 250) | — | > 0.02 (strong glare > 0.08) |
| `colour_balance` | mean red vs mean blue inside the retina | — | mean blue > mean red |

Decision rule: any check with `status=fail` and `critical=true` → **UNGRADABLE**; otherwise any `warn`/`fail` → **RECAPTURE_REQUIRED**; otherwise **GOOD_QUALITY**. `reasons` collects the explanation of every non-pass check.

**Never forced into prediction:** `PreprocessingResult.proceed_to_model` is True only for `GOOD_QUALITY`; an `UNGRADABLE` (or `RECAPTURE_REQUIRED`) image must not be passed to the DR classifier when it exists.

## Version tracking

- `PreprocessingConfig.version` = `"1.0.0"` and `PreprocessingConfig.config_hash()` = SHA-256 of the sorted config dict.
- Every `QualityAssessment` and `PreprocessingResult` carries `config_version` and `config_hash`; `to_summary()` includes the full config and the ordered step trace. This is what the API layer will store in the scan/prediction row when backend integration happens (Milestone 6).
- An input file's SHA-256 is recorded at manifest-build time (`ml/eyescan/tools/build_manifest.py`); the pipeline never mutates the source file.

## Threshold calibration — honest note

The default thresholds above were chosen and checked against **synthetic test fixtures** (a generated disc with brighter spots, plus blurred, dark, glared, blank, small and off-centre variants — see the test file). They are **not** tuned on real fundus photographs, because no dataset has been downloaded yet. Once APTOS/IDRiD images are available (Milestone 3) the thresholds and the crop detector should be re-checked on real images and, if changed, recorded with a new config version. The pipeline exposes `PreprocessingConfig` so experiments can compare defaults vs `enhanced()` without editing code.

## Tests

`tests/test_eyescan_preprocessing.py` — 36 unit tests, run with the repo command:

```bash
python -m unittest discover -s tests -p "test_*.py"
```

Coverage: loader (valid PNG path/bytes, empty file, non-image bytes, truncated PNG, oversize, unsupported BMP, too small, missing file, RGBA→RGB composite, grayscale→RGB, EXIF orientation); retinal region (disc detection geometry, blank image, speck too small, metrics keys); transforms (resize, pad-to-square offsets, crop_square; float and ImageNet normalisation); enhancement (CLAHE, illumination normalisation, identity at σ=0); quality (GOOD pass, soft/severe blur, dim/severely dark, blank, resolution gates, glare, off-centre framing, blue colour balance, explanations present and JSON serialisable, region argument consistency, invalid shape); pipeline (output shape 512, step trace, summary JSON without pixels, custom size and enhanced preset, UNGRADABLE fallback path and `proceed_to_model=False`, determinism from bytes, loader error propagation, comparison visualisation written and readable).

## What is NOT in this milestone

- No learned quality CNN (Phase 4 optional classifier) — that needs properly labelled quality data; labels are never invented.
- No model loading, no DR classification, no Grad-CAM (Milestones 3–5).
- No FastAPI routes, SQLite tables, upload handling or frontend pages (Milestones 6–7) — the existing backend code is untouched.
- No real fundus images have been used yet; no clinical claims.
