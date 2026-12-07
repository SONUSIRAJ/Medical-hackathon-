# SUB ROSA — User Workflows & Roles

> Defines user roles, permissions, and step-by-step operational flows across Innovation 01, Innovation 02, and platform services.

## 1. Role Matrix (RBAC)

| Capability | Patient | Clinician | Care Team / Admin |
|---|---|---|---|
| Manage own profile, history & symptoms | Read / Write | Read (assigned) | No clinical edits |
| Upload / delete own medical documents | Read / Write | Read (assigned) | Metadata audit only |
| Run contactless rPPG pulse check | Yes (own) | View logged readings | No |
| View AI pattern flags & uncertainty | Read (clearly labeled) | Read / Evaluate | No |
| Confirm / dismiss findings & set next steps | No | Read / Write | No |
| Trigger care-team-led Discharge SMS | Receive only | Approve / Trigger | Manage templates/logs |
| Manage user roles & system health | No | No | Yes |

---

## 2. Core End-to-End Flow (`Upload → Understand → Review → Follow up`)

```
[Patient] 1. Register / Login & complete baseline profile
    |
    v
[Patient] 2. Enter symptoms & history + Upload reports/prescriptions/images  (Upload)
    |
    v
[System]  3. Validate files -> Extract text (PDF/OCR) -> Detect missing info
             -> Retrieve trusted medical references (RAG)
             -> Produce cautious summary: Pattern Flags + Uncertainty + Next-Step Prompts  (Understand)
    |
    v
[Clinician] 4. Inspect organized record + source snippets + RAG citations
               -> Confirm / dismiss flags -> Add clinical notes & tests to discuss  (Review)
    |
    v
[Patient & Care Team] 5. Receive reviewed summary + downloadable PDF
                         -> Multilingual Q&A support -> Care-team SMS follow-up  (Follow up)
```

### Workflow State Machine (Innovation 01 Case)
1. `draft` — Patient filling symptoms/history or uploading files.
2. `submitted` — Patient submits case for processing.
3. `processed` — Extraction + RAG review completed; uncertainty & missing info flagged.
4. `in_review` — Clinician opened and is evaluating the case.
5. `reviewed` — Clinician signed off findings and next steps.
6. `follow_up_scheduled` — Summary PDF available; care-team follow-up/SMS triggered if enabled.

---

## 3. Isolated Innovation 02 Flow (Contactless rPPG Pulse Check)

1. Patient opens **Pulse Check (rPPG)** module and reads the prototype limitation notice.
2. Browser requests camera permission (video stays local in browser memory; not uploaded/stored).
3. **Preflight check:** System checks face detection, forehead/cheek ROI visibility, ambient lighting, and stillness.
4. **Capture window (10–15s):** Extracts RGB colour signal from skin ROI, applies bandpass filtering, computes signal quality index (SQI).
5. **Outcome branching:**
   - **Good/Moderate SQI:** Displays estimated BPM (`*Illustrative / Prototype estimate`), confidence level, and "Validate against a clinical device" prompt. Optional save to measurement log (numbers only, no video).
   - **Low SQI / Poor Lighting / Motion:** Refuses to show unreliable BPM; prompts user to improve lighting or stay still and retry.
6. Optional comparison input: Patient/clinician enters reference pulse oximeter BPM for accuracy tracking.

---

## 4. Clinician Review Safeguards
- Clinician UI **never** auto-approves AI pattern flags.
- Missing information (e.g., undated lab report, unreadable prescription) is pinned at the top of the review panel.
- Every AI observation shows its provenance badge (`ai_suggested` / `evidence_supported`) and source citation link before clinician sign-off converts the final plan to `clinician_confirmed`.
