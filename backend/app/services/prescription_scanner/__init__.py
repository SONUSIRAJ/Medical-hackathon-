"""
Prescription Scanner & Medicine Intelligence — SUB ROSA ADITYA Module.

Sub-packages
------------
quality     — Image quality assessment (blur, brightness, resolution)
preprocess  — EXIF orient, deskew, CLAHE, denoise, threshold
ocr_engine  — PaddleOCR wrapper (lazy-loaded) for text detection + recognition
htr_engine  — Selective TrOCR wrapper for low-confidence handwritten crops
extractor   — AI-powered structured JSON extraction via ai_manager
drug_matcher— RapidFuzz fuzzy drug-name matching against medicine_catalog
confidence  — Deterministic per-item confidence scorer
pipeline    — Orchestrates all stages into a single async run() call
"""
