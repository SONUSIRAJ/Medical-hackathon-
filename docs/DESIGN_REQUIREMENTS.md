# SUB ROSA — Design Requirements

> Derived directly from the visual language, layout hierarchy, and clinical safety indicators of the 6-page reference PDF (`SUB_ROSA_Medical_Hackathon_Illustrated_Refined.pdf`).

## 1. Brand & Color System (From Reference PDF)

| Token Name | Role | Visual Reference from PDF |
|---|---|---|
| `--color-bg-canvas` | Page backdrop | Warm off-white / soft cream canvas with subtle pastel corner accents |
| `--color-bg-surface` | Primary cards & containers | Crisp white (`#FFFFFF`) rounded cards with soft layered shadows |
| `--color-bg-tint-teal` | Innovation 01 / info tint | Very soft mint/teal surface (`01 EARLY RISK IDENTIFICATION` panel) |
| `--color-bg-tint-peach` | Innovation 02 / warning tint | Very soft warm peach surface (`02 CONTACTLESS HEART RATE` panel) |
| `--color-bg-tint-sky` | Camera / retrieval panels | Soft sky-blue tint (`RAG`, `CAMERA`, `WHY CONTACTLESS`) |
| `--color-bg-tint-lavender` | Uncertainty / filter panels | Soft lavender tint (`UNCERTAINTY`, `SIGNAL FILTER`) |
| `--color-primary-navy` | Headings, hub circle, primary CTA | Deep clinical navy (high contrast on white) |
| `--color-accent-teal` | Innovation 01 & positive flow | Calm medical teal |
| `--color-accent-coral` | Innovation 02, dividers, highlights | Warm coral/orange |
| `--color-caution-red` | Clinical caution & safety notices | Muted terracotta/red used on disclaimer text & caution card |
| `--color-text-muted` | Supporting copy & captions | Cool slate gray |

> Exact hex values will be standardized as CSS custom properties in `src/styles/tokens.css` during UI scaffolding.

## 2. Typography & Geometry
- **Style:** Clean, approachable geometric sans-serif headings paired with highly legible body text (high x-height for medical readability).
- **Hierarchy:** Clear section numbers (`01`, `02`), uppercase micro-labels (`INNOVATION 01 • AI-ASSISTED EARLY RISK REVIEW`), concise bullet points, and scannable cards.
- **Containers:** Generous border-radius (`16px–24px` cards, pill badges), subtle elevation shadows, generous whitespace to avoid cognitive overload for anxious patients.

## 3. Mandatory Clinical Safety & Provenance UI Patterns
1. **Persistent Prototype Disclaimer:** Every patient and clinician view displaying AI summaries or rPPG outputs must include a visible non-diagnostic notice (`Prototype support only: not a substitute for diagnosis, emergency assessment, or validated medical testing`).
2. **5-Tier Provenance Badges:** Distinct badge styling for:
   - `Patient Provided`
   - `Extracted from File`
   - `Evidence Supported` (with clickable citation drawer)
   - `AI Suggested`
   - `Clinician Confirmed`
3. **Uncertainty & Missing Data Cards:** Dedicated high-visibility cards (never buried in footnotes) showing what information is missing or low-confidence.
4. **rPPG Limitations Banner:** Always accompanies BPM output (`Accuracy depends on lighting, stillness, camera quality and signal quality. Validate against a clinical device.`).

## 4. Responsiveness & Accessibility (Medical Grade)
- **Mobile-first breakpoints:** Mobile (`360px+` for phone camera rPPG & quick uploads), Tablet (`768px+`), Desktop (`1024px+` for split-screen clinician document + summary review).
- **WCAG AA minimum:** ≥4.5:1 text contrast (verify muted slate & terracotta against tinted cards), full keyboard navigation, semantic landmarks (`<main>`, `<nav>`, `<section>`), `aria-live` status announcements for upload/rPPG progress, and descriptive alt text on all medical/workflow graphics.
- **Multilingual readiness:** Flexible card heights to accommodate longer translated strings without clipping.
