"""
Multilingual Language Detection Engine (Phase 3).

Supports:
- English (`en`)
- Telugu script (`te`) & Romanized Telugu (`te_roman`)
- Hindi script (`hi`) & Romanized Hindi (`hi_roman`)
- Mixed English + Telugu (`en_te`) & Mixed English + Hindi (`en_hi`)

Handles short/misspelled messages, explicit language-switch commands, and
conversation continuity without unnecessary language flipping.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional

_TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
_HINDI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_WORD_RE = re.compile(r"[a-z]{2,}")

# Romanized Telugu cues (including common spelling variations)
_ROMAN_TE_CUES = {
    "naaku", "naku", "naa", "undi", "undhi", "unnadi", "unna", "unnayi",
    "ledu", "ledhu", "kaadu", "kadu", "kaadhu", "avunu", "avnu",
    "cheppu", "cheppandi", "cheyyali", "cheyali", "chesanu", "chesthunna",
    "eppudu", "epudu", "ela", "elaga", "emiti", "enti", "enduku", "endhuku",
    "talanoppi", "thalanoppi", "jwaram", "jvaram", "noppi", "noppiga",
    "mandulu", "mandu", "vaadali", "vadali", "vaaduthunna", "chupinchali",
    "ekkuva", "ekuvasari", "thakkuva", "takkuva", "chala", "chaala",
    "roju", "rojulu", "vellali", "velthunna", "thinnanu", "tinnanu",
    "gunde", "chathi", "chaati", "oopiri", "upiri", "raavatledu", "ravatledu",
    "kadupu", "thala", "tala", "kallu", "cheyi", "kaalu", "baagundi", "bagundi",
    "baaledu", "baledu", "ardham", "ardam", "telugu", "telugulo", "ga", "ni", "ki", "lo",
}

# Romanized Hindi cues (including common spelling variations)
_ROMAN_HI_CUES = {
    "mujhe", "mujhko", "mera", "meri", "mere", "hum", "aap", "aapka",
    "hai", "hain", "ho", "raha", "rahi", "rahe", "tha", "thi", "the",
    "nahi", "nahin", "mat", "kya", "kab", "kaise", "kese", "kyu", "kyun", "kyon",
    "dard", "bukhar", "bukhaar", "khansi", "khaansi", "jukam", "zukam",
    "dawai", "dava", "dawa", "goli", "lena", "leni", "chahiye", "chahie",
    "dikhao", "dikhana", "dikha", "saans", "sans", "seene", "chhati", "chhaati",
    "bahut", "bohot", "kam", "jyada", "zyada", "pet", "sir", "sar", "thakan",
    "paani", "pani", "khana", "subah", "raat", "dopahar", "batao", "bataiye",
    "samjhao", "samjhaiye", "kripya", "mein", "me", "ko", "se", "ka", "ki", "ke",
    "karna", "karni", "kare", "karen", "hindi", "hindimein", "matlab",
}

_ENGLISH_STRONG_CUES = {
    "what", "when", "where", "which", "how", "why", "explain", "summary",
    "summarize", "please", "should", "could", "would", "have", "has", "had",
    "feeling", "pain", "headache", "fever", "cough", "chest", "breathing",
    "blood", "report", "medicine", "tablet", "prescription", "doctor",
    "consult", "mean", "means", "about", "today", "yesterday", "week", "days",
    "not", "dont", "don't", "cannot", "can't", "with", "from", "this", "that",
}

_SWITCH_PATTERNS = {
    "te": re.compile(r"\b(speak|reply|talk|explain|answer)\s+in\s+telugu\b|\btelugu\s*(?:lo|mein|please)\b|తెలుగులో", re.IGNORECASE),
    "hi": re.compile(r"\b(speak|reply|talk|explain|answer)\s+in\s+hindi\b|\bhindi\s*(?:mein|me|lo|please)\b|हिन्दी\s*में|हिंदी\s*में", re.IGNORECASE),
    "en": re.compile(r"\b(speak|reply|talk|explain|answer)\s+in\s+(?:simple\s+)?english\b|\benglish\s+please\b", re.IGNORECASE),
}


@dataclass(frozen=True)
class LanguageDetectionResult:
    detected_code: str          # "en" | "te" | "hi" | "te_roman" | "hi_roman" | "en_te" | "en_hi"
    response_language: str      # Primary reply language: "en" | "te" | "hi"
    style: str                  # "standard" | "romanized" | "mixed" | "romanized_mixed"
    explicit_switch: bool
    confidence: float
    reason: str


def _normalize_roman_token(tok: str) -> str:
    # Collapse repeated vowels/letters for noisy spellings (e.g. "naaaku" -> "naaku", "pleeease" -> "please")
    return re.sub(r"(.)\1{2,}", r"\1\1", tok.lower())


def detect_language(
    message: str,
    preferred_language: str = "en",
    history: Optional[List[dict]] = None,
) -> LanguageDetectionResult:
    text = (message or "").strip()
    pref = preferred_language if preferred_language in ("en", "hi", "te") else "en"

    # 1. Explicit language-switch command takes top priority
    for lang, pat in _SWITCH_PATTERNS.items():
        if pat.search(text):
            return LanguageDetectionResult(
                detected_code=lang,
                response_language=lang,
                style="standard",
                explicit_switch=True,
                confidence=0.98,
                reason=f"Explicit request to communicate in {lang}.",
            )

    # 2. Native Unicode script counts
    te_chars = len(_TELUGU_RE.findall(text))
    hi_chars = len(_HINDI_RE.findall(text))
    latin_words = [_normalize_roman_token(w) for w in _LATIN_WORD_RE.findall(text)]

    if te_chars > 0:
        is_mixed = len(latin_words) >= 1
        return LanguageDetectionResult(
            detected_code="en_te" if is_mixed else "te",
            response_language="te",
            style="mixed" if is_mixed else "standard",
            explicit_switch=False,
            confidence=0.97,
            reason="Telugu Unicode script detected" + (" with English terms." if is_mixed else "."),
        )

    if hi_chars > 0:
        is_mixed = len(latin_words) >= 1
        return LanguageDetectionResult(
            detected_code="en_hi" if is_mixed else "hi",
            response_language="hi",
            style="mixed" if is_mixed else "standard",
            explicit_switch=False,
            confidence=0.97,
            reason="Devanagari (Hindi) Unicode script detected" + (" with English terms." if is_mixed else "."),
        )

    # 3. Romanized Telugu / Hindi / Mixed Latin analysis
    te_hits = [w for w in latin_words if w in _ROMAN_TE_CUES]
    hi_hits = [w for w in latin_words if w in _ROMAN_HI_CUES]
    en_hits = [w for w in latin_words if w in _ENGLISH_STRONG_CUES]

    # Disambiguate shared short particles ("ki", "ni") by checking stronger lexical hits
    te_score = sum(2 if w not in {"ga", "ni", "ki", "lo"} else 1 for w in te_hits)
    hi_score = sum(2 if w not in {"me", "ko", "se", "ka", "ki", "ke", "ho"} else 1 for w in hi_hits)
    en_score = len(en_hits)

    if te_score >= 2 and te_score >= hi_score:
        is_mixed = en_score >= 1 or (len(latin_words) > len(te_hits) and en_score > 0)
        return LanguageDetectionResult(
            detected_code="en_te" if is_mixed else "te_roman",
            response_language="te",
            style="romanized_mixed" if is_mixed else "romanized",
            explicit_switch=False,
            confidence=min(0.95, 0.65 + 0.08 * te_score),
            reason="Romanized Telugu cues detected" + (" mixed with English." if is_mixed else "."),
        )

    if hi_score >= 2 and hi_score > te_score:
        is_mixed = en_score >= 1 or (len(latin_words) > len(hi_hits) and en_score > 0)
        return LanguageDetectionResult(
            detected_code="en_hi" if is_mixed else "hi_roman",
            response_language="hi",
            style="romanized_mixed" if is_mixed else "romanized",
            explicit_switch=False,
            confidence=min(0.95, 0.65 + 0.08 * hi_score),
            reason="Romanized Hindi cues detected" + (" mixed with English." if is_mixed else "."),
        )

    # 4. Short / ambiguous messages preserve active conversation language before falling back
    last_conv_lang = None
    if history:
        for item in reversed(history):
            item_lang = item.get("language")
            if item_lang in ("en", "hi", "te"):
                last_conv_lang = item_lang
                break

    if en_score >= 1 or len(latin_words) >= 3:
        return LanguageDetectionResult(
            detected_code="en",
            response_language="en",
            style="standard",
            explicit_switch=False,
            confidence=0.85,
            reason="English phrasing detected.",
        )

    sticky_lang = last_conv_lang or pref
    return LanguageDetectionResult(
        detected_code=sticky_lang,
        response_language=sticky_lang,
        style="standard",
        explicit_switch=False,
        confidence=0.60,
        reason="Short or numeric input preserved active conversation/preferred language.",
    )
