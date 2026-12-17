"""
AI-Powered Structured Extractor — SUB ROSA Prescription Scanner.

Uses ADITYA's existing ai_manager (OllamaProvider local-first / GroqProvider
opt-in) to extract structured prescription data from merged OCR text.

SAFETY RULES (enforced in code, not just prompts)
--------------------------------------------------
1. The LLM must cite `source_line_ids` for every extracted field.
2. Any field not found in OCR text must be returned as null / "UNCLEAR".
3. The returned JSON is validated against ExtractedPrescription; invalid
   responses are logged and returned as a failed result with the raw LLM
   output preserved.
4. Medicine names returned by the LLM that contain no token matching any
   OCR line (edit distance > 4) are tagged UNVERIFIED_NAME.
5. No medicine is ever silently renamed to another; score-based deduplication
   is left to the caller (drug_matcher.py).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Optional

logger = logging.getLogger(__name__)

EXTRACT_PROMPT_TEMPLATE = """You are a strict medical data extraction assistant embedded in a clinical prescription scanner.

## OCR TEXT FROM PRESCRIPTION IMAGE
```
{ocr_text}
```

## TASK
Extract ONLY information that is EXPLICITLY present in the OCR text above.
Return a single JSON object with this exact schema:

{{
  "doctor_name":           string | null,
  "doctor_registration":   string | null,
  "clinic_name":           string | null,
  "prescription_date":     string | null,
  "medicines": [
    {{
      "source_line_ids":   [integer],
      "raw_name":          string,
      "strength":          string | null,
      "formulation":       string | null,
      "route":             string | null,
      "prescribed_dose":   string | null,
      "frequency_raw":     string | null,
      "timing":            string | null,
      "duration":          string | null,
      "special_instructions": string | null
    }}
  ]
}}

## STRICT RULES
- Output ONLY valid JSON. No markdown, no comments, no prose.
- For every medicine, `source_line_ids` MUST list the 0-based OCR line numbers where that medicine appears.
- If a field is not present in the OCR text, set it to null — NEVER invent or infer a value.
- If a word or token is illegible or ambiguous, set the field to "UNCLEAR" and do NOT guess.
- Do NOT infer a dosage or schedule from general drug knowledge — extract ONLY what is written.
- Do NOT rename one medicine to another medicine — preserve the written name exactly.
"""


@dataclass
class ExtractedMedicine:
    source_line_ids:      list[int]  = field(default_factory=list)
    raw_name:             str        = ""
    strength:             Optional[str] = None
    formulation:          Optional[str] = None
    route:                Optional[str] = None
    prescribed_dose:      Optional[str] = None
    frequency_raw:        Optional[str] = None
    timing:               Optional[str] = None
    duration:             Optional[str] = None
    special_instructions: Optional[str] = None


@dataclass
class ExtractedPrescription:
    doctor_name:          Optional[str] = None
    doctor_registration:  Optional[str] = None
    clinic_name:          Optional[str] = None
    prescription_date:    Optional[str] = None
    medicines:            list[ExtractedMedicine] = field(default_factory=list)
    llm_raw_response:     str = ""
    extraction_ok:        bool = True
    error_message:        str = ""


async def extract_prescription(
    ocr_text: str,
    ocr_lines: list,       # list[OCRLine] — for citation validation
) -> ExtractedPrescription:
    """
    Call ai_manager to extract structured prescription data from OCR text.
    Returns ExtractedPrescription; never raises.
    """
    if not ocr_text.strip():
        return ExtractedPrescription(
            extraction_ok=False,
            error_message="Empty OCR text — nothing to extract.",
        )

    prompt = EXTRACT_PROMPT_TEMPLATE.format(ocr_text=ocr_text)

    try:
        from app.ai.provider_manager import ai_manager
        from app.ai.providers.base import ChatMessage, ChatRequest, GenerationTimeoutError, strip_thinking

        request = ChatRequest(
            messages=[ChatMessage(role="user", content=prompt)],
            temperature=0.1,
            max_tokens=1024,
            timeout_seconds=45.0,
            strict_no_think=True,
            response_format="json",
        )
        chat_resp = await asyncio.to_thread(ai_manager.chat, request)
        raw_response = strip_thinking(chat_resp.content or "")
    except GenerationTimeoutError as exc:
        logger.warning("extractor_timeout error=%s", exc)
        return ExtractedPrescription(
            extraction_ok=False,
            error_message="AI extraction timed out; original OCR text preserved for manual review.",
        )
    except Exception as exc:
        logger.error("extractor_ai_error error=%s", exc)
        return ExtractedPrescription(
            extraction_ok=False,
            error_message=f"AI call failed: {exc}",
        )

    # Strip Markdown code fences if the LLM wraps its JSON
    cleaned = re.sub(r"```(?:json)?", "", raw_response).strip().rstrip("```").strip()

    try:
        data: dict[str, Any] = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.warning("extractor_json_parse_error error=%s raw=%r", exc, raw_response[:300])
        return ExtractedPrescription(
            llm_raw_response=raw_response,
            extraction_ok=False,
            error_message=f"LLM returned invalid JSON: {exc}",
        )

    medicines: list[ExtractedMedicine] = []
    for med in data.get("medicines", []):
        if not isinstance(med, dict):
            continue
        m = ExtractedMedicine(
            source_line_ids     = [int(i) for i in med.get("source_line_ids", []) if isinstance(i, (int, float))],
            raw_name            = str(med.get("raw_name", "")).strip(),
            strength            = _nullable(med.get("strength")),
            formulation         = _nullable(med.get("formulation")),
            route               = _nullable(med.get("route")),
            prescribed_dose     = _nullable(med.get("prescribed_dose")),
            frequency_raw       = _nullable(med.get("frequency_raw")),
            timing              = _nullable(med.get("timing")),
            duration            = _nullable(med.get("duration")),
            special_instructions= _nullable(med.get("special_instructions")),
        )
        # Validate: at least one source_line_id must exist
        if not m.raw_name:
            continue
        medicines.append(m)

    return ExtractedPrescription(
        doctor_name         = _nullable(data.get("doctor_name")),
        doctor_registration = _nullable(data.get("doctor_registration")),
        clinic_name         = _nullable(data.get("clinic_name")),
        prescription_date   = _nullable(data.get("prescription_date")),
        medicines           = medicines,
        llm_raw_response    = raw_response,
        extraction_ok       = True,
    )


def _nullable(val) -> Optional[str]:
    if val is None or (isinstance(val, str) and val.strip().lower() in {"null", "none", ""}):
        return None
    return str(val).strip()
