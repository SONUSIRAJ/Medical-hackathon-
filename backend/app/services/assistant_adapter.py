"""
Multilingual Assistant Service Adapter (Phase 1 + Phase 2 + Phase 3).

Integrates:
- Phase 1: Centralized `ai_manager` (Ollama `qwen3:4b`, zero paid APIs, safe offline fallback).
- Phase 2: 14-module `instruction_assembler` with trust-boundary separation.
- Phase 3: Multilingual language detection (EN/HI/TE/Romanized/Mixed), conversation
  language continuity, medical terminology protection, and independent multilingual
  emergency + negation detection.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Dict, Iterator, List, Optional

from app.ai import AIProviderError, ChatChunk, ChatMessage, ChatRequest, ai_manager
from app.ai.intelligence import (
    LanguageDetectionResult,
    check_multilingual_emergency,
    detect_language,
)
from app.ai.prompts import instruction_assembler
from app.config import settings

DIAGNOSTIC_REFUSAL_KEYWORDS = (
    "diagnose",
    "cancer",
    "do i have",
    "probability",
    "chance of",
    "prescribe",
    "निदान",
    "दवा लिख",
    "నిర్ధారణ",
    "మందులు సూచించ",
)


class AssistantProviderAdapter:
    @property
    def provider_name(self) -> str:
        """Return the active provider name dynamically (Groq or Ollama)."""
        try:
            if (
                getattr(settings, "cloud_ai_enabled", False)
                and getattr(settings, "groq_enabled", False)
                and getattr(settings, "groq_api_key", "")
            ):
                return f"groq:{settings.groq_model}"
        except Exception:
            pass
        return f"ollama:{settings.ollama_model}"

    def _lang_meta(self, lang_res: LanguageDetectionResult, emergency: bool = False) -> Dict[str, object]:
        meta = asdict(lang_res)
        meta["emergency_triggered"] = emergency
        return meta

    def _emergency_response(
        self,
        lang_res: LanguageDetectionResult,
        matched_categories: List[str],
        reply: str,
    ) -> Dict[str, object]:
        return {
            "reply": reply,
            "language": lang_res.response_language,
            "language_meta": self._lang_meta(lang_res, emergency=True),
            "emergency_triggered": True,
            "emergency_categories": matched_categories,
            "provider": "subrosa-emergency-guard",
            "model": "deterministic-emergency-guard",
            "provenance": "ai_suggested",
            "rag_active": False,
            "fallback_used": False,
            "citations": [],
        }

    def _refusal_response(self, lang_res: LanguageDetectionResult) -> Dict[str, object]:
        refusal = {
            "en": "I cannot diagnose medical conditions, calculate disease probabilities, or prescribe treatment. I can cite your uploaded records and help prepare questions for your clinician.",
            "hi": "मैं किसी बीमारी का निदान नहीं कर सकता और दवा नहीं लिख सकता। कृपया डॉक्टर से परामर्श लें।",
            "te": "నేను వ్యాధి నిర్ధారణ చేయలేను లేదా మందులు సూచించలేను. దయచేసి అర్హులైన వైద్యుని సంప్రదించండి.",
        }
        return {
            "reply": refusal.get(lang_res.response_language, refusal["en"]),
            "language": lang_res.response_language,
            "language_meta": self._lang_meta(lang_res),
            "emergency_triggered": False,
            "provider": "subrosa-safety-guard",
            "model": "deterministic-guard",
            "provenance": "ai_suggested",
            "rag_active": True,
            "fallback_used": False,
            "citations": [],
        }

    def _build_citations(self, rag_chunks: List[dict]) -> List[Dict[str, object]]:
        return [
            {
                "document_id": c["document_id"],
                "file_name": c["file_name"],
                "chunk_index": c["chunk_index"],
                "snippet": c["text"][:160],
                "score": c["score"],
                "provenance": "extracted",
            }
            for c in rag_chunks[:3]
        ]

    def _build_system_prompt(
        self,
        lang_res: LanguageDetectionResult,
        case_context: dict,
        rag_chunks: List[dict],
        memories: List[dict],
    ) -> str:
        assembled = instruction_assembler.assemble(
            language=lang_res.response_language,
            language_style=lang_res.style,
            voice_mode=False,
            case_context=case_context,
            rag_chunks=rag_chunks,
            memories=memories,
        )
        return assembled.combined_system_prompt()

    def _build_history(self, history: Optional[List[dict]]) -> List[ChatMessage]:
        if not history:
            return []
        out: List[ChatMessage] = []
        for item in history[-6:]:
            role = item.get("role")
            content = str(item.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                out.append(ChatMessage(role=role, content=content[:1000]))
        return out

    def _fallback_response(
        self,
        message: str,
        lang_res: LanguageDetectionResult,
        case_context: dict,
        citations: List[Dict[str, object]],
        memories: List[dict],
        reason: str,
    ) -> Dict[str, object]:
        text = message.strip().lower()
        docs = case_context.get("documents", [])
        rxs = case_context.get("prescriptions", [])
        language = lang_res.response_language

        if citations and any(k in text for k in ("hb", "hemoglobin", "blood", "report", "lab", "ferritin", "document", "pdf", "explain")):
            top = citations[0]
            mem_note = f" (Using your preference: {memories[0]['memory']})" if memories else ""
            replies = {
                "en": f"From uploaded document '{top['file_name']}' (chunk #{top['chunk_index']}, extracted text): \"{top['snippet']}...\". Please verify these extracted values with your clinician.{mem_note}",
                "hi": f"आपके अपलोड किए गए दस्तावेज़ '{top['file_name']}' से निकाली गई जानकारी: \"{top['snippet']}...\". कृपया डॉक्टर से सत्यापित करें।",
                "te": f"మీరు అప్‌లోడ్ చేసిన '{top['file_name']}' పత్రం నుండి సేకరించిన సమాచారం: \"{top['snippet']}...\". దయచేసి వైద్యునితో నిర్ధారించుకోండి.",
            }
            reply = replies.get(language, replies["en"])
            provenance = "extracted"
        elif any(k in text for k in ("rx", "prescription", "tablet", "medicine", "inhaler", "dose")):
            rx_summary = "; ".join(f"{r['medication']} ({r['dosage']})" for r in rxs[:3]) or "none logged"
            reply = f"Recorded medications/prescriptions ({len(rxs)}): {rx_summary}. Always verify exact dosages against your signed physical prescription."
            provenance = "patient_provided"
        else:
            defaults = {
                "en": f"Local AI model is temporarily unavailable ({reason}), so I am answering in safe offline summary mode. Your record has {len(docs)} documents, {len(rxs)} prescriptions, and {len(memories)} saved memories.",
                "hi": f"स्थानीय AI मॉडल अभी उपलब्ध नहीं है ({reason})। आपकी प्रोफ़ाइल में {len(docs)} दस्तावेज़ और {len(rxs)} नुस्खे जुड़े हैं।",
                "te": f"స్థానిక AI మోడల్ ప్రస్తుతం అందుబాటులో లేదు ({reason}). మీ ప్రొఫైల్‌లో {len(docs)} పత్రాలు మరియు {len(rxs)} ప్రిస్క్రిప్షన్లు ఉన్నాయి.",
            }
            reply = defaults.get(language, defaults["en"])
            provenance = "ai_suggested"

        return {
            "reply": reply,
            "language": language,
            "language_meta": self._lang_meta(lang_res),
            "emergency_triggered": False,
            "provider": "subrosa-offline-fallback",
            "model": "none",
            "provenance": provenance,
            "rag_active": True,
            "fallback_used": True,
            "fallback_reason": reason,
            "citations": citations,
        }

    def prepare_request(
        self,
        message: str,
        lang_res: LanguageDetectionResult,
        case_context: dict,
        rag_chunks: Optional[List[dict]] = None,
        memories: Optional[List[dict]] = None,
        history: Optional[List[dict]] = None,
    ) -> ChatRequest:
        sys_prompt = self._build_system_prompt(lang_res, case_context, rag_chunks or [], memories or [])
        msgs = self._build_history(history)
        msgs.append(ChatMessage(role="user", content=message.strip()))
        return ChatRequest(
            messages=msgs,
            system_prompt=sys_prompt,
            model=settings.ollama_model,
            temperature=0.4,
            max_tokens=6144,
        )

    def respond(
        self,
        message: str,
        language: str,
        case_context: dict,
        rag_chunks: List[dict] | None = None,
        memories: List[dict] | None = None,
        history: List[dict] | None = None,
    ) -> Dict[str, object]:
        lang_res = detect_language(message, preferred_language=language, history=history)
        emg_res = check_multilingual_emergency(message, response_language=lang_res.response_language)
        if emg_res.triggered:
            return self._emergency_response(lang_res, emg_res.matched_categories, emg_res.reply)

        text = message.strip().lower()
        rag_chunks = rag_chunks or []
        memories = memories or []

        if any(k in text for k in DIAGNOSTIC_REFUSAL_KEYWORDS):
            return self._refusal_response(lang_res)

        citations = self._build_citations(rag_chunks)
        req = self.prepare_request(message, lang_res, case_context, rag_chunks, memories, history)

        try:
            res = ai_manager.chat(req)
            return {
                "reply": res.content,
                "language": lang_res.response_language,
                "language_meta": self._lang_meta(lang_res),
                "emergency_triggered": False,
                "provider": res.provider,
                "model": res.model,
                "request_id": res.request_id,
                "telemetry": res.telemetry,
                "provenance": "evidence_supported" if citations else "ai_suggested",
                "rag_active": True,
                "fallback_used": False,
                "citations": citations,
            }
        except AIProviderError as exc:
            return self._fallback_response(message, lang_res, case_context, citations, memories, exc.user_message)

    def stream_respond(
        self,
        message: str,
        language: str,
        case_context: dict,
        rag_chunks: List[dict] | None = None,
        memories: List[dict] | None = None,
        history: List[dict] | None = None,
    ) -> tuple[Optional[ChatRequest], Optional[Dict[str, object]], List[Dict[str, object]], Iterator[ChatChunk] | None]:
        """Prepare a streaming generation, or return an immediate emergency/refusal guard."""
        lang_res = detect_language(message, preferred_language=language, history=history)
        emg_res = check_multilingual_emergency(message, response_language=lang_res.response_language)
        if emg_res.triggered:
            return None, self._emergency_response(lang_res, emg_res.matched_categories, emg_res.reply), [], None

        text = message.strip().lower()
        rag_chunks = rag_chunks or []
        memories = memories or []
        if any(k in text for k in DIAGNOSTIC_REFUSAL_KEYWORDS):
            return None, self._refusal_response(lang_res), [], None

        citations = self._build_citations(rag_chunks)
        req = self.prepare_request(message, lang_res, case_context, rag_chunks, memories, history)
        return req, None, citations, ai_manager.stream_chat(req)


assistant_adapter = AssistantProviderAdapter()
