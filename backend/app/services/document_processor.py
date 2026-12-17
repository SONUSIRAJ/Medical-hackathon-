"""
Document validation & extraction service (Phase C & D).

Preserves original uploaded files untouched and honestly reports extraction
capabilities (PDF stream parsing + Pillow image checks + optional Tesseract OCR).
"""

import io
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image
from app.services.rag import extract_pdf_with_pypdf

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp",
}
MAX_FILE_BYTES = 15 * 1024 * 1024


def validate_upload(filename: str, content_type: str, data: bytes) -> Tuple[bool, str]:
    if not filename:
        return False, "Missing filename."
    if len(data) == 0:
        return False, "Uploaded file is empty."
    if len(data) > MAX_FILE_BYTES:
        return False, f"File exceeds maximum allowed size of {MAX_FILE_BYTES // (1024 * 1024)} MB."
    ext = Path(filename).suffix.lower()
    if content_type not in ALLOWED_MIME_TYPES and ext not in {".pdf", ".png", ".jpg", ".jpeg", ".webp"}:
        return False, "Unsupported file format. Upload PDF, PNG, JPG, or WEBP."
    if ext == ".pdf" or content_type == "application/pdf":
        if not data.startswith(b"%PDF"):
            return False, "Invalid PDF signature (%PDF header missing)."
    return True, "ok"


def _extract_pdf_text_streams(data: bytes) -> str:
    """Lightweight stdlib parser for uncompressed PDF text operators."""
    raw = data.decode("latin-1", errors="ignore")
    chunks: List[str] = []
    for match in re.finditer(r"\(([^()\\]{2,200})\)\s*Tj", raw):
        cleaned = re.sub(r"\s+", " ", match.group(1)).strip()
        if cleaned:
            chunks.append(cleaned)
    return " ".join(chunks).strip()


def process_document_bytes(filename: str, content_type: str, data: bytes) -> Dict[str, object]:
    ext = Path(filename).suffix.lower()
    is_pdf = ext == ".pdf" or content_type == "application/pdf"

    if is_pdf:
        text = extract_pdf_with_pypdf(data) or _extract_pdf_text_streams(data)
        if text:
            return {
                "status": "processed",
                "ocr_engine": "pdf-stream-parser",
                "extracted_text": text[:4000],
                "summary": f"Extracted {len(text)} characters from digital PDF (verify against original).",
                "missingNote": "Machine-extracted PDF text — verify numeric values and units on original file.",
                "extractedFields": [{"key": "Extracted Characters", "value": str(len(text)), "flag": "Extracted"}],
            }
        return {
            "status": "needs_retry",
            "ocr_engine": "unavailable" if not shutil.which("pdftotext") else "pdftotext",
            "extracted_text": "",
            "summary": "No embedded digital text found (likely a scanned PDF; OCR engine required).",
            "missingNote": "Scanned PDF requires OCR or clinician manual review of the original file.",
            "extractedFields": [],
        }

    # Image validation & optional Tesseract OCR
    try:
        img = Image.open(io.BytesIO(data))
        width, height = img.size
        img_format = img.format or "IMAGE"
    except Exception as exc:
        return {
            "status": "needs_retry",
            "ocr_engine": "pillow-error",
            "extracted_text": "",
            "summary": f"Image could not be decoded ({exc}).",
            "missingNote": "Re-upload a valid PNG/JPG image.",
            "extractedFields": [],
        }

    tesseract_bin = shutil.which("tesseract")
    if tesseract_bin:
        with tempfile.NamedTemporaryFile(suffix=ext or ".png") as tmp:
            tmp.write(data)
            tmp.flush()
            proc = subprocess.run(
                [tesseract_bin, tmp.name, "stdout"],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            ocr_text = proc.stdout.strip()
        return {
            "status": "processed" if ocr_text else "needs_retry",
            "ocr_engine": "tesseract",
            "extracted_text": ocr_text[:4000],
            "summary": f"{img_format} ({width}x{height}px) processed with Tesseract OCR.",
            "missingNote": "Machine OCR output — verify medicine names and numbers against original image.",
            "extractedFields": [
                {"key": "Resolution", "value": f"{width}x{height}px", "flag": "Verified Image"}
            ],
        }

    return {
        "status": "processed",
        "ocr_engine": "image-metadata-only (tesseract not installed)",
        "extracted_text": "",
        "summary": f"Original {img_format} image stored safely ({width}x{height}px). Local OCR binary is not installed; ready for visual clinician review.",
        "missingNote": "OCR engine not installed on host — visual verification required.",
        "extractedFields": [
            {"key": "Image Format", "value": img_format, "flag": "Stored"},
            {"key": "Resolution", "value": f"{width}x{height}px", "flag": "Stored"},
        ],
    }
