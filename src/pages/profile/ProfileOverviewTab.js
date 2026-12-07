import { escapeHtml } from '../../utils/dom.js';
import { renderProvenanceBadge } from '../../components/ProvenanceBadge.js';

export function renderProfileOverviewTab(profile, state) {
  const id = profile.identity || {};
  const cnt = profile.contact || {};
  const ec = (profile.emergency_contacts || [])[0];
  const comp = profile.completion || { percentage: 100, completed_sections: [], incomplete_sections: [], missing_fields: [] };
  const allergies = profile.allergies || [];
  const meds = profile.medications || [];
  const vitals = profile.vitals || [];
  const clinicians = profile.care_team || [];
  const docs = profile.documents || [];
  const timeline = profile.timeline || [];
  const followUps = state.suggestedFollowUps || [];

  const latestValidatedVital = vitals.find((v) => v.device_source !== 'rppg_estimate') || vitals[0];
  const latestRppg = vitals.find((v) => v.device_source === 'rppg_estimate');

  return `
    <section class="surface-card" aria-labelledby="completion-engine-title">
      <div class="card-header" style="margin-block-end:var(--space-3);">
        <div>
          <h2 id="completion-engine-title" class="card-title">Dynamic Profile Completion &amp; Verification Status</h2>
          <p class="card-subtitle">${escapeHtml(comp.verification_note || 'Required core profile fields only; optional histories do not penalize completion.')}</p>
        </div>
        <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;">
          <span class="badge badge--evidence">${comp.percentage}% Core Complete</span>
          <span class="badge ${id.verification_status === 'clinician_verified' ? 'badge--clinician' : 'badge--warning'}">
            Verification: ${escapeHtml(String(id.verification_status || 'unverified').replace('_', ' '))}
          </span>
        </div>
      </div>

      <div class="progress-track" role="progressbar" aria-valuenow="${comp.percentage}" aria-valuemin="0" aria-valuemax="100" style="margin-block-end:var(--space-3);">
        <div class="progress-fill" style="width:${comp.percentage}%"></div>
      </div>

      <div class="grid-2">
        <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
          <strong style="font-size:var(--text-xs);text-transform:uppercase;color:var(--color-teal-700);">Completed Sections (${comp.completed_sections?.length || 0})</strong>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-block-start:6px;">
            ${(comp.completed_sections || []).map((s) => `<span class="badge badge--evidence">${escapeHtml(s.section_title)}</span>`).join('') || '<span class="card-subtitle">None yet</span>'}
          </div>
        </div>
        <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
          <strong style="font-size:var(--text-xs);text-transform:uppercase;color:var(--color-warning);">Missing Required Fields (${comp.missing_fields?.length || 0})</strong>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-block-start:6px;">
            ${
              (comp.missing_fields || []).length
                ? comp.missing_fields
                    .map(
                      (m) => `<button type="button" class="btn btn--sm" data-jump-profile-tab="${escapeHtml(m.tab)}" data-jump-section="${escapeHtml(m.section_id)}">Complete ${escapeHtml(m.field)} →</button>`
                    )
                    .join('')
                : '<span class="badge badge--evidence">All required core fields filled</span>'
            }
          </div>
        </div>
      </div>
    </section>

    <div class="grid-2">
      <!-- 1. Patient Information Summary -->
      <section class="surface-card">
        <div class="card-header">
          <h2 class="card-title">Patient Information Summary</h2>
          <button type="button" class="btn btn--sm" data-jump-profile-tab="personal">Edit Personal</button>
        </div>
        <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--space-2);font-size:var(--text-sm);">
          <div><strong>Age / Sex:</strong> ${escapeHtml(id.age ?? '—')} / ${escapeHtml(id.sex_at_birth || '—')}</div>
          <div><strong>Blood Group:</strong> ${escapeHtml(id.blood_group || '—')}</div>
          <div><strong>Language:</strong> ${escapeHtml(id.primary_language || 'English')}</div>
          <div><strong>Phone:</strong> ${escapeHtml(cnt.primary_phone || '—')}</div>
          <div style="grid-column:1/-1;"><strong>Email:</strong> ${escapeHtml(cnt.email || '—')}</div>
        </div>
      </section>

      <!-- 2. Emergency Contact Card -->
      <section class="surface-card surface-card--sky">
        <div class="card-header">
          <h2 class="card-title">Primary Emergency Contact</h2>
          <button type="button" class="btn btn--sm" data-jump-profile-tab="personal" data-jump-section="emergency_contacts">Manage</button>
        </div>
        ${
          ec
            ? `<p style="font-size:var(--text-sm);"><strong>${escapeHtml(ec.contact_name)}</strong> (${escapeHtml(ec.relationship)})</p>
               <p class="card-subtitle">Phone: ${escapeHtml(ec.primary_phone)} • Priority #${escapeHtml(ec.priority_order)}</p>`
            : '<p class="card-subtitle">No emergency contact added yet.</p>'
        }
      </section>

      <!-- 3. Medical Alerts & Allergies -->
      <section class="surface-card surface-card--red">
        <div class="card-header">
          <h2 class="card-title">Medical Alerts &amp; Allergies (${allergies.length})</h2>
          <button type="button" class="btn btn--sm" data-jump-profile-tab="medical" data-jump-section="allergies">View All</button>
        </div>
        ${
          allergies.length
            ? allergies.slice(0, 3).map((a) => `<div style="font-size:var(--text-sm);margin-block-end:4px;"><strong>${escapeHtml(a.allergen)}</strong> (${escapeHtml(a.severity)}) — ${escapeHtml(a.reaction)}</div>`).join('')
            : '<p class="card-subtitle">No known allergies recorded.</p>'
        }
      </section>

      <!-- 4. Current Medications -->
      <section class="surface-card">
        <div class="card-header">
          <h2 class="card-title">Current Medications (${meds.length})</h2>
          <button type="button" class="btn btn--sm" data-jump-profile-tab="medical" data-jump-section="medications">Manage</button>
        </div>
        ${
          meds.length
            ? meds.slice(0, 3).map((m) => `<div style="display:flex;justify-content:space-between;gap:8px;font-size:var(--text-sm);margin-block-end:6px;"><span><strong>${escapeHtml(m.medication_name)}</strong> — ${escapeHtml(m.dosage)}</span>${renderProvenanceBadge(m.source || 'patient_provided')}</div>`).join('')
            : '<p class="card-subtitle">No medications recorded.</p>'
        }
      </section>

      <!-- 5. Latest Vital Measurements -->
      <section class="surface-card">
        <div class="card-header">
          <h2 class="card-title">Latest Vital Measurements</h2>
          <button type="button" class="btn btn--sm" data-jump-profile-tab="medical" data-jump-section="vitals">Log Vitals</button>
        </div>
        ${
          latestValidatedVital
            ? `<p style="font-size:var(--text-sm);"><strong>Validated / Clinical:</strong> BP ${escapeHtml(latestValidatedVital.bp_systolic || '—')}/${escapeHtml(latestValidatedVital.bp_diastolic || '—')} mmHg • Pulse ${escapeHtml(latestValidatedVital.pulse_bpm || '—')} BPM • SpO2 ${escapeHtml(latestValidatedVital.spo2_pct || '—')}% • BMI ${escapeHtml(latestValidatedVital.bmi || '—')}</p>`
            : '<p class="card-subtitle">No clinical vitals logged.</p>'
        }
        ${
          latestRppg
            ? `<p class="card-subtitle" style="margin-block-start:4px;"><strong>Contactless rPPG Estimate:</strong> ${escapeHtml(latestRppg.pulse_bpm)} BPM* (${escapeHtml(latestRppg.signal_quality || 'Estimate')})</p>`
            : ''
        }
      </section>

      <!-- 6. Connected Clinicians -->
      <section class="surface-card">
        <div class="card-header">
          <h2 class="card-title">Connected Clinicians (${clinicians.length})</h2>
          <button type="button" class="btn btn--sm" data-jump-profile-tab="care-team">Care Team</button>
        </div>
        ${
          clinicians.length
            ? clinicians.slice(0, 2).map((c) => `<div style="font-size:var(--text-sm);margin-block-end:6px;"><strong>${escapeHtml(c.full_name)}</strong> — ${escapeHtml(c.specialty)} <span class="badge badge--evidence">${escapeHtml(c.status)}</span></div>`).join('')
            : '<p class="card-subtitle">No connected clinicians yet.</p>'
        }
      </section>

      <!-- 7. Recent Documents -->
      <section class="surface-card">
        <div class="card-header">
          <h2 class="card-title">Recent Medical Documents (${docs.length})</h2>
          <a href="#/documents" class="btn btn--sm">Open Repository</a>
        </div>
        ${
          docs.slice(0, 3).map((d) => `<div style="font-size:var(--text-sm);margin-block-end:6px;"><strong>${escapeHtml(d.file_name || d.name)}</strong> <span class="badge badge--demo">${escapeHtml(d.category)}</span></div>`).join('') || '<p class="card-subtitle">No documents uploaded.</p>'
        }
      </section>

      <!-- 8. Recent Timeline & Pending Actions -->
      <section class="surface-card">
        <div class="card-header">
          <h2 class="card-title">Recent Timeline &amp; Pending Actions</h2>
          <button type="button" class="btn btn--sm" data-jump-profile-tab="history" data-jump-section="timeline">Full Timeline</button>
        </div>
        ${timeline.slice(0, 2).map((t) => `<div style="font-size:var(--text-sm);margin-block-end:6px;"><strong>${escapeHtml(t.section)}:</strong> ${escapeHtml(t.summary)}</div>`).join('')}
        ${followUps.slice(0, 2).map((f) => `<div class="card-subtitle">• Pending: ${escapeHtml(f.text)}</div>`).join('')}
      </section>
    </div>
  `;
}
