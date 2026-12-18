"""Unit tests for the EyeScan preprocessing and image-quality pipeline.

Fixtures are small synthetic images created in temporary folders; they are test
fixtures only and are never treated as clinical training data.
"""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.services.eyescan.preprocessing import (  # noqa: E402
    PREPROCESSING_VERSION,
    QUALITY_GOOD,
    QUALITY_RECAPTURE,
    QUALITY_UNGRADABLE,
    ImageLoadError,
    PreprocessingConfig,
    assess_quality,
    detect_retinal_region,
    load_image,
    preprocess_image,
    save_comparison_visualisation,
    save_preprocessing_visualisation,
)
from app.services.eyescan.preprocessing.enhancement import (  # noqa: E402
    apply_clahe,
    normalize_illumination,
)
from app.services.eyescan.preprocessing.image_quality import QualityAssessment  # noqa: E402
from app.services.eyescan.preprocessing.transforms import (  # noqa: E402
    crop_square,
    normalize_imagenet,
    pad_to_square,
    resize_image,
    to_float01,
)


def fundus_fixture(
    size=768,
    *,
    blur=0.0,
    brightness=1.0,
    glare=False,
    seed=0,
    color=(135, 55, 30),
) -> np.ndarray:
    """Return a synthetic RGB fundus-like disc with brighter spots (test fixture)."""
    image = np.zeros((size, size, 3), dtype=np.uint8)
    center = (size // 2, size // 2)
    radius = int(size * 0.40)
    cv2.circle(image, center, radius, color, thickness=-1)
    rng = np.random.default_rng(seed)
    for _ in range(24):
        angle = rng.uniform(0, 2 * np.pi)
        r = rng.uniform(0.1, 0.85) * radius
        cx = int(center[0] + np.cos(angle) * r)
        cy = int(center[1] + np.sin(angle) * r)
        spot = int(rng.uniform(0.03, 0.08) * radius)
        spot_color = (
            int(rng.uniform(30, 60)),
            int(rng.uniform(150, 230)),
            int(rng.uniform(60, 110)),
        )
        cv2.circle(image, (cx, cy), spot, spot_color, thickness=-1)
    if blur:
        image = cv2.GaussianBlur(image, (0, 0), blur)
    if brightness != 1.0:
        image = np.clip(image.astype(np.float32) * brightness, 0, 255).astype(np.uint8)
    if glare:
        cv2.circle(image, (center[0] + 60, center[1] - 40), int(radius * 0.22), (255, 255, 255), -1)
    return image


def save_png(path: Path, array: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(array).save(path)
    return path


class LoaderTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_load_valid_png_from_path_and_bytes(self):
        path = save_png(self.tmp / "good.png", fundus_fixture(256))
        loaded = load_image(path)
        self.assertEqual(loaded.image.shape, (256, 256, 3))
        self.assertEqual(loaded.image.dtype, np.uint8)
        self.assertEqual((loaded.width, loaded.height), (256, 256))
        self.assertEqual(loaded.format, "PNG")
        self.assertEqual(loaded.mode, "RGB")
        self.assertEqual(loaded.size_bytes, path.stat().st_size)
        self.assertEqual(loaded.source, str(path))

        loaded_bytes = load_image(path.read_bytes())
        self.assertTrue(np.array_equal(loaded.image, loaded_bytes.image))

    def test_empty_bytes_rejected(self):
        with self.assertRaises(ImageLoadError) as ctx:
            load_image(b"")
        self.assertEqual(ctx.exception.code, "empty_file")

    def test_non_image_bytes_rejected(self):
        with self.assertRaises(ImageLoadError) as ctx:
            load_image(b"this is not an image file")
        self.assertEqual(ctx.exception.code, "invalid_image")

    def test_file_too_large_rejected(self):
        path = save_png(self.tmp / "big.png", fundus_fixture(256))
        with self.assertRaises(ImageLoadError) as ctx:
            load_image(path, max_bytes=100)
        self.assertEqual(ctx.exception.code, "file_too_large")

    def test_unsupported_format_rejected(self):
        path = self.tmp / "image.bmp"
        Image.open(save_png(self.tmp / "src.png", fundus_fixture(128))).save(path)
        with self.assertRaises(ImageLoadError) as ctx:
            load_image(path)
        self.assertEqual(ctx.exception.code, "unsupported_format")

    def test_too_small_image_rejected(self):
        path = save_png(self.tmp / "tiny.png", fundus_fixture(32))
        with self.assertRaises(ImageLoadError) as ctx:
            load_image(path)
        self.assertEqual(ctx.exception.code, "image_too_small")

    def test_missing_file_rejected(self):
        with self.assertRaises(ImageLoadError) as ctx:
            load_image(self.tmp / "does_not_exist.png")
        self.assertEqual(ctx.exception.code, "file_not_found")

    def test_truncated_png_rejected(self):
        path = save_png(self.tmp / "good.png", fundus_fixture(256))
        raw = path.read_bytes()
        with self.assertRaises(ImageLoadError) as ctx:
            load_image(raw[: len(raw) // 3])
        self.assertEqual(ctx.exception.code, "invalid_image")

    def test_rgba_composited_on_black(self):
        rgba = np.zeros((128, 128, 4), dtype=np.uint8)
        rgba[32:96, 32:96] = (200, 100, 50, 255)
        path = self.tmp / "alpha.png"
        Image.fromarray(rgba, mode="RGBA").save(path)
        loaded = load_image(path)
        self.assertEqual(loaded.image.shape, (128, 128, 3))
        self.assertEqual(tuple(loaded.image[0, 0]), (0, 0, 0))
        self.assertEqual(tuple(loaded.image[64, 64]), (200, 100, 50))

    def test_grayscale_converted_to_rgb(self):
        path = self.tmp / "gray.png"
        Image.fromarray(np.full((96, 96), 90, dtype=np.uint8), mode="L").save(path)
        loaded = load_image(path)
        self.assertEqual(loaded.image.shape, (96, 96, 3))
        self.assertTrue(np.all(loaded.image[:, :, 0] == loaded.image[:, :, 1]))

    def test_exif_orientation_applied(self):
        # 160x80 with EXIF orientation 6 (rotate 90) becomes 80x160 after transpose.
        img = Image.new("RGB", (160, 80), (100, 50, 20))
        exif = img.getexif()
        exif[274] = 6
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", exif=exif)
        loaded = load_image(buffer.getvalue())
        self.assertEqual((loaded.width, loaded.height), (80, 160))


class RetinalCropTests(unittest.TestCase):
    def test_detects_fundus_disc(self):
        image = fundus_fixture(768)
        region = detect_retinal_region(image)
        self.assertTrue(region.found)
        self.assertIsNotNone(region.bbox)
        self.assertIsNotNone(region.mask)
        self.assertEqual(region.mask.shape, image.shape[:2])
        x, y, w, h = region.bbox
        self.assertAlmostEqual(w, 2 * 0.40 * 768, delta=14)
        self.assertAlmostEqual(h, 2 * 0.40 * 768, delta=14)
        self.assertAlmostEqual(region.area_fraction, 0.50, delta=0.05)
        self.assertGreater(region.circularity, 0.80)
        self.assertLess(region.center_offset, 0.02)
        self.assertEqual(region.reasons, [])

    def test_blank_image_not_detected(self):
        region = detect_retinal_region(np.zeros((256, 256, 3), dtype=np.uint8))
        self.assertFalse(region.found)
        self.assertIsNone(region.bbox)
        self.assertIsNone(region.mask)
        self.assertTrue(region.reasons)
        self.assertEqual(region.area_fraction, 0.0)

    def test_tiny_bright_speck_not_detected(self):
        image = np.zeros((480, 480, 3), dtype=np.uint8)
        cv2.circle(image, (240, 240), 10, (120, 60, 30), -1)  # ~0.13% of the frame
        region = detect_retinal_region(image)
        self.assertFalse(region.found)
        self.assertTrue(any("too small" in r for r in region.reasons))

    def test_metrics_dict_keys(self):
        region = detect_retinal_region(fundus_fixture(512))
        metrics = region.to_metrics()
        self.assertEqual(
            set(metrics),
            {"retina_found", "retina_area_fraction", "retina_circularity", "retina_center_offset"},
        )
        self.assertTrue(metrics["retina_found"])


class TransformAndEnhancementTests(unittest.TestCase):
    def test_resize_and_pad(self):
        image = fundus_fixture(300)
        resized = resize_image(image, 128)
        self.assertEqual(resized.shape, (128, 128, 3))

        patch = np.full((120, 80, 3), 50, dtype=np.uint8)
        square, offset = pad_to_square(patch)
        self.assertEqual(square.shape, (120, 120, 3))
        self.assertEqual(offset, (20, 0))
        self.assertEqual(int(square[0, 0, 0]), 0)
        self.assertEqual(int(square[0, 20, 0]), 50)

        cropped = crop_square(image, (50, 60, 200, 180), 96)
        self.assertEqual(cropped.shape, (96, 96, 3))

    def test_float_and_imagenet_normalisation(self):
        image = fundus_fixture(64)
        floats = to_float01(image)
        self.assertEqual(floats.dtype, np.float32)
        self.assertGreaterEqual(float(floats.min()), 0.0)
        self.assertLessEqual(float(floats.max()), 1.0)

        normalised = normalize_imagenet(image)
        self.assertEqual(normalised.shape, (64, 64, 3))
        self.assertEqual(normalised.dtype, np.float32)
        self.assertTrue(np.isfinite(normalised).all())

    def test_clahe_and_illumination_preserve_geometry(self):
        image = fundus_fixture(256)
        clahe = apply_clahe(image)
        self.assertEqual(clahe.shape, image.shape)
        self.assertEqual(clahe.dtype, np.uint8)
        self.assertFalse(np.array_equal(clahe, image))

        flat = normalize_illumination(image)
        self.assertEqual(flat.shape, image.shape)
        self.assertEqual(flat.dtype, np.uint8)
        self.assertFalse(np.array_equal(flat, image))

        self.assertTrue(np.array_equal(normalize_illumination(image, sigma=0), image))


class QualityTests(unittest.TestCase):
    def test_good_image_passes(self):
        assessment = assess_quality(fundus_fixture(768), PreprocessingConfig())
        self.assertEqual(assessment.result, QUALITY_GOOD)
        self.assertEqual(assessment.reasons, [])
        self.assertTrue(all(c.status == "pass" for c in assessment.checks))
        self.assertEqual(assessment.config_version, PREPROCESSING_VERSION)
        self.assertEqual(len(assessment.config_hash), 64)

    def test_soft_blur_is_recapture_and_severe_blur_is_ungradable(self):
        soft = assess_quality(fundus_fixture(768, blur=1.0), PreprocessingConfig())
        self.assertEqual(soft.result, QUALITY_RECAPTURE)
        self.assertTrue(any(c.name == "blur" and c.status == "warn" for c in soft.checks))

        severe = assess_quality(fundus_fixture(768, blur=2.0), PreprocessingConfig())
        self.assertEqual(severe.result, QUALITY_UNGRADABLE)
        self.assertTrue(any(c.name == "blur" and c.status == "fail" and c.critical for c in severe.checks))

    def test_dark_image_recapture_and_severely_dark_ungradable(self):
        dim = assess_quality(fundus_fixture(768, brightness=0.4), PreprocessingConfig())
        self.assertEqual(dim.result, QUALITY_RECAPTURE)

        black = assess_quality(fundus_fixture(768, brightness=0.15), PreprocessingConfig())
        self.assertEqual(black.result, QUALITY_UNGRADABLE)
        names = {c.name for c in black.checks if c.status == "fail"}
        self.assertIn("brightness", names)

    def test_blank_image_is_ungradable(self):
        assessment = assess_quality(np.zeros((512, 512, 3), dtype=np.uint8), PreprocessingConfig())
        self.assertEqual(assessment.result, QUALITY_UNGRADABLE)
        self.assertTrue(any(c.name == "retinal_region" and c.status == "fail" for c in assessment.checks))
        self.assertTrue(any("Retinal region not detected" in r for r in assessment.reasons))

    def test_resolution_gates(self):
        tiny = assess_quality(fundus_fixture(200), PreprocessingConfig())
        self.assertEqual(tiny.result, QUALITY_UNGRADABLE)
        low = assess_quality(fundus_fixture(400), PreprocessingConfig())
        self.assertEqual(low.result, QUALITY_RECAPTURE)
        self.assertTrue(any(c.name == "resolution" and c.status == "warn" for c in low.checks))

    def test_glare_triggers_recapture_with_reason(self):
        assessment = assess_quality(fundus_fixture(768, glare=True), PreprocessingConfig())
        self.assertEqual(assessment.result, QUALITY_RECAPTURE)
        self.assertTrue(any(c.name == "glare" and c.status == "warn" for c in assessment.checks))
        self.assertTrue(any("glare" in r.lower() for r in assessment.reasons))

    def test_off_centre_region_triggers_framing_reason(self):
        image = np.zeros((768, 768, 3), dtype=np.uint8)
        cv2.circle(image, (250, 384), 150, (135, 55, 30), -1)
        assessment = assess_quality(image, PreprocessingConfig())
        self.assertEqual(assessment.result, QUALITY_RECAPTURE)
        self.assertTrue(any(c.name == "framing_centre" and c.status == "warn" for c in assessment.checks))

    def test_blue_image_flagged_by_colour_balance(self):
        assessment = assess_quality(
            fundus_fixture(768, color=(30, 55, 135)), PreprocessingConfig()
        )
        self.assertIn(assessment.result, (QUALITY_RECAPTURE, QUALITY_UNGRADABLE))
        self.assertTrue(any(c.name == "colour_balance" and c.status == "warn" for c in assessment.checks))

    def test_every_issue_has_explanation_and_output_is_json_serialisable(self):
        assessment = assess_quality(fundus_fixture(768, blur=1.0, glare=True), PreprocessingConfig())
        for check in assessment.checks:
            self.assertTrue(check.message.strip())
            if check.status != "pass":
                self.assertIn(check.message, assessment.reasons)
        payload = json.loads(json.dumps(assessment.to_dict()))
        self.assertEqual(payload["result"], assessment.result)
        self.assertEqual(len(payload["checks"]), len(assessment.checks))

    def test_region_argument_matches_internal_detection(self):
        image = fundus_fixture(512)
        region = detect_retinal_region(image)
        a = assess_quality(image, PreprocessingConfig())
        b = assess_quality(image, PreprocessingConfig(), region)
        self.assertEqual(a.result, b.result)
        self.assertEqual(a.metrics, b.metrics)

    def test_invalid_shape_raises(self):
        with self.assertRaises(ValueError):
            assess_quality(np.zeros((64, 64), dtype=np.uint8), PreprocessingConfig())


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.image = fundus_fixture(768)
        self.path = save_png(self.tmp / "fundus.png", self.image)

    def tearDown(self):
        self._tmp.cleanup()

    def test_pipeline_outputs_and_trace(self):
        result = preprocess_image(self.path)
        self.assertEqual(result.image.shape, (512, 512, 3))
        self.assertEqual(result.image.dtype, np.uint8)
        self.assertEqual(result.output_size, (512, 512))
        self.assertEqual(result.original_size, (768, 768))
        self.assertEqual(result.quality.result, QUALITY_GOOD)
        self.assertTrue(result.proceed_to_model)
        self.assertEqual(result.config_version, PREPROCESSING_VERSION)
        self.assertEqual(len(result.config_hash), 64)
        step_names = [step["step"] for step in result.steps]
        self.assertEqual(
            step_names,
            ["load", "detect_retinal_region", "assess_quality", "crop_and_resize"],
        )

    def test_summary_is_json_serialisable_and_has_no_pixels(self):
        result = preprocess_image(self.path)
        summary = json.loads(json.dumps(result.to_summary()))
        self.assertEqual(summary["config_version"], PREPROCESSING_VERSION)
        self.assertTrue(summary["proceed_to_model"])
        self.assertEqual(summary["quality"]["result"], QUALITY_GOOD)
        self.assertEqual(summary["output_size"], {"width": 512, "height": 512})
        self.assertNotIn("image", summary)

    def test_custom_config_and_enhanced_preset(self):
        config = PreprocessingConfig(output_size=256)
        result = preprocess_image(self.path, config)
        self.assertEqual(result.image.shape, (256, 256, 3))
        self.assertNotIn("clahe", [s["step"] for s in result.steps])

        enhanced = PreprocessingConfig.enhanced()
        result2 = preprocess_image(self.path, enhanced)
        names = [s["step"] for s in result2.steps]
        self.assertIn("illumination_normalisation", names)
        self.assertIn("clahe", names)
        self.assertNotEqual(PreprocessingConfig().config_hash(), enhanced.config_hash())
        self.assertEqual(result2.config["apply_clahe"], True)

    def test_ungradable_image_does_not_proceed_and_uses_fallback_crop(self):
        blank_path = save_png(self.tmp / "blank.png", np.zeros((600, 600, 3), dtype=np.uint8))
        result = preprocess_image(blank_path)
        self.assertEqual(result.quality.result, QUALITY_UNGRADABLE)
        self.assertFalse(result.proceed_to_model)
        self.assertEqual(result.image.shape, (512, 512, 3))
        crop_step = [s for s in result.steps if s["step"] == "crop_and_resize"][0]
        self.assertEqual(crop_step["detail"].get("fallback"), "full_frame_padded")

    def test_pipeline_deterministic_from_bytes(self):
        a = preprocess_image(self.path.read_bytes())
        b = preprocess_image(self.path.read_bytes())
        self.assertTrue(np.array_equal(a.image, b.image))
        self.assertEqual(a.config_hash, b.config_hash)
        self.assertEqual(a.quality.metrics, b.quality.metrics)

    def test_pipeline_propagates_loader_error(self):
        with self.assertRaises(ImageLoadError) as ctx:
            preprocess_image(b"definitely not an image")
        self.assertEqual(ctx.exception.code, "invalid_image")

    def test_comparison_visualisation_written(self):
        result = preprocess_image(self.path)
        out = self.tmp / "visualisations" / "compare.png"
        written = save_preprocessing_visualisation(self.image, result, out, target_height=256)
        self.assertEqual(written, str(out))
        self.assertTrue(out.is_file())
        loaded = cv2.imread(str(out))
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.shape[0], 28 + 256)

        out2 = self.tmp / "visualisations" / "compare_direct.png"
        save_comparison_visualisation(self.image, result.image, out2, target_height=128)
        self.assertTrue(out2.is_file())
        loaded2 = cv2.imread(str(out2))
        self.assertEqual(loaded2.shape[0], 28 + 128)


if __name__ == "__main__":
    unittest.main()
