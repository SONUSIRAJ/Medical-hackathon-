import { renderSafetyBanner } from '../components/SafetyBanner.js';

export function renderHelpSupportPage() {
  return `
    ${renderSafetyBanner()}

    <section class="surface-card">
      <div class="card-header">
        <div>
          <h1 class="card-title" style="font-size:var(--text-xl);">Help, Safety Boundaries &amp; Project Info</h1>
          <p class="card-subtitle">Team SUB ROSA • MVGR College of Engineering • Student Healthcare Innovation Prototype</p>
        </div>
      </div>

      <div class="grid-2">
        <div class="surface-card surface-card--subtle">
          <h2 class="card-title">Innovation 01: Early Risk Review</h2>
          <p class="card-subtitle" style="margin-block-start:6px;">
            Combines symptoms, history, prescriptions, and uploaded reports into an organized summary with explicit uncertainty and reference links for qualified clinician evaluation.
          </p>
        </div>

        <div class="surface-card surface-card--subtle">
          <h2 class="card-title">Innovation 02: Contactless rPPG</h2>
          <p class="card-subtitle" style="margin-block-start:6px;">
            Runs independently from Innovation 01. Estimates pulse from forehead skin colour fluctuations when lighting and stillness are suitable; must be validated against clinical equipment.
          </p>
        </div>

        <div class="surface-card surface-card--subtle">
          <h2 class="card-title">5-Layer Provenance Tags</h2>
          <p class="card-subtitle" style="margin-block-start:6px;">
            Every data point is labeled <em>Patient Provided</em>, <em>Extracted from File</em>, <em>Evidence Supported</em>, <em>AI Suggested</em>, or <em>Clinician Confirmed</em> so responsibility is always transparent.
          </p>
        </div>

        <div class="surface-card surface-card--subtle">
          <h2 class="card-title">Current Prototype Scope (SET 02)</h2>
          <p class="card-subtitle" style="margin-block-start:6px;">
            This phase delivers the interactive frontend workspace using clearly labelled synthetic data. Live Python OCR, RAG vector retrieval, Supabase RLS, and Discharge SMS are scheduled in subsequent phases.
          </p>
        </div>
      </div>
    </section>
  `;
}
