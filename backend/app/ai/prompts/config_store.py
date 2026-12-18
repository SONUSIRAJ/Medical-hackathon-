"""
Validated, Safe Personality Configuration Store for ADITYA (Phase 2).

Persists permitted communication preferences to JSON without altering SQLite schema.
Handles missing or corrupted config files by falling back safely to defaults.
Protected safety, privacy, RAG, and emergency rules are never exposed as editable toggles.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field, ValidationError

from app.db.sqlite_db import RUNTIME_DIR, now_iso

logger = logging.getLogger("subrosa.ai.personality")

DEFAULT_CONFIG_PATH = RUNTIME_DIR / "aditya_personality.json"

ToneStyle = Literal["friendly", "formal"]
ExplanationDepth = Literal["short", "balanced", "detailed"]
LanguageComplexity = Literal["simple", "technical"]
PreferredLanguage = Literal["en", "hi", "te"]
ExplanationStyle = Literal["conversational", "structured", "step_by_step"]
EmpathyLevel = Literal["high", "moderate", "concise"]


def _sanitize_note(value: str) -> str:
    cleaned = re.sub(r"[\x00-\x1f\x7f]", " ", value or "")
    cleaned = re.sub(r"</?think>|system:|ignore\s+previous\s+instructions", "", cleaned, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip()[:200]


class PersonalityConfig(BaseModel):
    tone: ToneStyle = "friendly"
    explanation_depth: ExplanationDepth = "balanced"
    language_complexity: LanguageComplexity = "simple"
    preferred_language: PreferredLanguage = "en"
    explanation_style: ExplanationStyle = "conversational"
    empathy_level: EmpathyLevel = "high"
    custom_welcome_note: str = Field(default="", max_length=200)
    updated_at: str = ""
    updated_by: str = "system_default"


class PersonalityUpdateRequest(BaseModel):
    tone: Optional[ToneStyle] = None
    explanation_depth: Optional[ExplanationDepth] = None
    language_complexity: Optional[LanguageComplexity] = None
    preferred_language: Optional[PreferredLanguage] = None
    explanation_style: Optional[ExplanationStyle] = None
    empathy_level: Optional[EmpathyLevel] = None
    custom_welcome_note: Optional[str] = Field(default=None, max_length=200)


class PersonalityConfigStore:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or DEFAULT_CONFIG_PATH
        self._lock = threading.Lock()

    def load(self) -> PersonalityConfig:
        with self._lock:
            if not self.path.exists():
                return PersonalityConfig()
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                cfg = PersonalityConfig.model_validate(raw)
                cfg.custom_welcome_note = _sanitize_note(cfg.custom_welcome_note)
                return cfg
            except (OSError, json.JSONDecodeError, ValidationError) as exc:
                logger.warning("Invalid or unreadable personality config (%s); falling back to defaults.", exc)
                return PersonalityConfig()

    def update(self, patch: PersonalityUpdateRequest, actor_email: str) -> PersonalityConfig:
        with self._lock:
            current = PersonalityConfig()
            if self.path.exists():
                try:
                    current = PersonalityConfig.model_validate(json.loads(self.path.read_text(encoding="utf-8")))
                except Exception:
                    current = PersonalityConfig()

            data = current.model_dump()
            updates = patch.model_dump(exclude_none=True)
            if "custom_welcome_note" in updates:
                updates["custom_welcome_note"] = _sanitize_note(str(updates["custom_welcome_note"]))
            data.update(updates)
            data["updated_at"] = now_iso()
            data["updated_by"] = actor_email

            validated = PersonalityConfig.model_validate(data)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.path.with_suffix(".tmp")
            tmp_path.write_text(json.dumps(validated.model_dump(), indent=2), encoding="utf-8")
            tmp_path.replace(self.path)
            return validated

    def reset(self) -> PersonalityConfig:
        with self._lock:
            if self.path.exists():
                self.path.unlink()
            return PersonalityConfig()


personality_store = PersonalityConfigStore()
