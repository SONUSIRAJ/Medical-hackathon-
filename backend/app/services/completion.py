"""
Dynamic Profile Completion Engine.

Calculates completion strictly from required core profile sections.
Optional clinical histories (e.g., surgeries, immunizations, family history)
never penalize the completion percentage simply for being empty or N/A.
Never equates completion percentage with clinical verification.
"""

from typing import Any, Dict, List


def compute_profile_completion(full_profile: Dict[str, Any]) -> Dict[str, object]:
    identity = full_profile.get("identity") or {}
    contact = full_profile.get("contact") or {}
    addresses = full_profile.get("addresses") or []
    emergency = [e for e in (full_profile.get("emergency_contacts") or []) if not e.get("archived")]
    med_bg = full_profile.get("medical_background") or {}
    consents = full_profile.get("consents") or []
    prefs = full_profile.get("preferences") or {}

    primary_addr = addresses[0] if addresses else {}
    care_consent = any(c.get("granted") for c in consents)

    checks = [
        {
            "section_id": "identity",
            "section_title": "Identity & Demographics",
            "tab": "personal",
            "fields": [
                ("Full Name", bool(str(identity.get("full_name", "")).strip())),
                ("Date of Birth or Age", bool(identity.get("date_of_birth") or identity.get("age"))),
                ("Sex at Birth", bool(str(identity.get("sex_at_birth", "")).strip())),
                ("Primary Language", bool(str(identity.get("primary_language", "")).strip())),
            ],
        },
        {
            "section_id": "contact",
            "section_title": "Contact & Address",
            "tab": "personal",
            "fields": [
                ("Primary Phone", bool(str(contact.get("primary_phone", "")).strip())),
                ("Email Address", bool(str(contact.get("email", "")).strip())),
                ("Street / City / Postal Code", bool(primary_addr.get("line1") and primary_addr.get("city") and primary_addr.get("postal_code"))),
            ],
        },
        {
            "section_id": "emergency_contacts",
            "section_title": "Emergency Contacts",
            "tab": "personal",
            "fields": [
                ("At least 1 Emergency Contact", len(emergency) > 0),
            ],
        },
        {
            "section_id": "medical_background",
            "section_title": "Medical Background",
            "tab": "medical",
            "fields": [
                ("Baseline Medical Summary", bool(str(med_bg.get("summary_notes", "")).strip())),
            ],
        },
        {
            "section_id": "consent_privacy",
            "section_title": "Consent & Privacy",
            "tab": "privacy",
            "fields": [
                ("Explicit Processing Consent", care_consent),
            ],
        },
        {
            "section_id": "preferences",
            "section_title": "Patient Preferences & Accessibility",
            "tab": "settings",
            "fields": [
                ("Preferred Language", bool(str(prefs.get("preferred_language", "")).strip())),
            ],
        },
    ]

    total_required = 0
    total_present = 0
    completed_sections: List[dict] = []
    incomplete_sections: List[dict] = []
    missing_fields: List[dict] = []

    for sec in checks:
        sec_total = len(sec["fields"])
        sec_missing = [label for label, ok in sec["fields"] if not ok]
        sec_present = sec_total - len(sec_missing)
        total_required += sec_total
        total_present += sec_present

        entry = {
            "section_id": sec["section_id"],
            "section_title": sec["section_title"],
            "tab": sec["tab"],
            "missing_count": len(sec_missing),
        }
        if not sec_missing:
            completed_sections.append(entry)
        else:
            incomplete_sections.append(entry)
            for label in sec_missing:
                missing_fields.append(
                    {
                        "section_id": sec["section_id"],
                        "section_title": sec["section_title"],
                        "tab": sec["tab"],
                        "field": label,
                    }
                )

    pct = round((total_present / total_required) * 100) if total_required else 100
    verification_status = identity.get("verification_status", "unverified")

    return {
        "percentage": pct,
        "completed_required": total_present,
        "total_required": total_required,
        "completed_sections": completed_sections,
        "incomplete_sections": incomplete_sections,
        "missing_fields": missing_fields,
        "clinical_verification_status": verification_status,
        "verification_note": "Profile completion reflects required patient fields only; clinical verification requires an authorized clinician review.",
    }
