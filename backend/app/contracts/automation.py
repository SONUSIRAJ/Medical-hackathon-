"""
Future Automation Event & Workflow Contract (SET 03 Boundary — NOT Active Yet).

All future triggers (document processing, follow-up reminders, clinician alerts,
discharge SMS) must enforce user consent, RBAC permissions, and clinical oversight.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Literal, Protocol

AutomationEventType = Literal[
    "document.uploaded",
    "document.extraction_failed",
    "review.ready_for_clinician",
    "review.clinician_signed_off",
    "followup.discharge_sms_requested",
    "report.generated",
]


@dataclass
class AutomationEvent:
    event_type: AutomationEventType
    actor_id: str
    patient_id: str
    consent_verified: bool
    clinician_approved: bool
    payload: Dict[str, str] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class AutomationDispatcher(Protocol):
    def emit(self, event: AutomationEvent) -> dict:
        ...

    def list_pending(self) -> List[dict]:
        ...


class StubAutomationDispatcher:
    """Logs automation intent safely without sending external SMS or emails."""

    def __init__(self) -> None:
        self._events: List[dict] = []

    def emit(self, event: AutomationEvent) -> dict:
        if event.event_type == "followup.discharge_sms_requested" and not (
            event.consent_verified and event.clinician_approved
        ):
            return {
                "status": "blocked",
                "reason": "Discharge SMS requires both patient consent and clinician approval.",
            }
        record = {
            "event_type": event.event_type,
            "patient_id": event.patient_id,
            "status": "queued_stub_only",
            "created_at": event.created_at,
        }
        self._events.append(record)
        return record

    def list_pending(self) -> List[dict]:
        return list(self._events)
