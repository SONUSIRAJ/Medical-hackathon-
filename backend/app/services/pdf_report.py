"""
Medical Report PDF Generator (Phase G) using ReportLab.
Clearly separates Patient-Provided, Extracted, AI-Suggested, and Clinician-Confirmed data.
"""

import io
from datetime import datetime, timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def generate_patient_summary_pdf(case_state: dict) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title="SUB ROSA Patient Summary")
    styles = getSampleStyleSheet()
    story = []

    patient = case_state.get("patient", {})
    story.append(Paragraph("<b>SUB ROSA — Pre-Visit Patient Summary</b>", styles["Title"]))
    story.append(
        Paragraph(
            f"Patient: {patient.get('fullName', 'Demo')} ({patient.get('id', '')}) | "
            f"Age/Sex: {patient.get('age', '')}/{patient.get('sex', '')} | "
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 10))
    story.append(
        Paragraph(
            "<font color='#991b1b'><b>CLINICAL CAUTION:</b> Prototype decision-support summary only. "
            "Not a medical diagnosis or substitute for qualified clinical judgment.</font>",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 14))

    story.append(Paragraph("<b>1. Patient-Provided Symptoms & History [patient_provided]</b>", styles["Heading2"]))
    for sym in case_state.get("symptomsAndHistory", []):
        story.append(
            Paragraph(
                f"• <b>{sym.get('title', '')}</b> ({sym.get('duration', '')}, {sym.get('severity', '')}) — {sym.get('notes', '')}",
                styles["Normal"],
            )
        )
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>2. Extracted Document Summaries & Gaps [extracted]</b>", styles["Heading2"]))
    for d in case_state.get("documents", []):
        story.append(
            Paragraph(
                f"• <b>{d.get('name', '')}</b> [{d.get('status', '')}]: {d.get('summary', '')} "
                f"<i>(Gap: {d.get('missingNote', 'None')})</i>",
                styles["Normal"],
            )
        )
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>3. Prescriptions & Verification Status</b>", styles["Heading2"]))
    for rx in case_state.get("prescriptions", []):
        ver = "Clinician Confirmed" if rx.get("verified") else "Pending Clinician Verification"
        story.append(
            Paragraph(
                f"• <b>{rx.get('medication', '')}</b> — {rx.get('dosage', '')} | {rx.get('instruction', '')} [{ver}]",
                styles["Normal"],
            )
        )
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>4. Review Observations & Uncertainty</b>", styles["Heading2"]))
    for obs in case_state.get("riskObservations", []):
        story.append(
            Paragraph(
                f"• <b>{obs.get('title', '')}</b> [Provenance: {obs.get('provenance', '')} | Status: {obs.get('status', '')}]<br/>"
                f"Uncertainty: {obs.get('uncertainty', '')}",
                styles["Normal"],
            )
        )

    doc.build(story)
    return buffer.getvalue()
