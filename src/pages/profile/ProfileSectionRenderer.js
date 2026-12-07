import { escapeHtml } from '../../utils/dom.js';
import { renderProvenanceBadge } from '../../components/ProvenanceBadge.js';
import { PROFILE_SECTIONS } from '../../services/profileSchemas.js';

function secHeader(secId, actionBtnHtml = '') {
  const meta = PROFILE_SECTIONS.find((s) => s.id === secId) || { num: '', title: secId, desc: '' };
  return `
    <div class="card-header" id="sec-${escapeHtml(secId)}">
      <div>
        <h2 class="card-title">${meta.num ? `${meta.num}. ` : ''}${escapeHtml(meta.title)}</h2>
        <p class="card-subtitle">${escapeHtml(meta.desc)}</p>
      </div>
      <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;">${actionBtnHtml}</div>
    </div>
  `;
}

export function renderProfileTabSections(tab, profile, state) {
  const isClinician = state.role === 'clinician';
  const verifyBtn = (table, id, verified) =>
    isClinician
      ? `<button type="button" class="btn btn--teal btn--sm" data-verify-table="${escapeHtml(table)}" data-verify-id="${escapeHtml(id)}" data-verify-next="${!verified}">${verified ? 'Unverify' : 'Verify'}</button>`
      : '';

  if (tab === 'personal') {
    const id = profile.identity || {};
    const cnt = profile.contact || {};
    const addr = (profile.addresses || [])[0] || {};
    const ecs = profile.emergency_contacts || [];
    const identifiers = profile.identifiers || [];

    return `
      <section class="surface-card">
        ${secHeader('identity', `<button type="button" class="btn btn--sm" data-edit-sec="identity">Edit Identity</button>`)}
        <div class="grid-3" style="font-size:var(--text-sm);">
          <div><strong>Full Name:</strong> ${escapeHtml(id.full_name || '—')}</div>
          <div><strong>Preferred Name:</strong> ${escapeHtml(id.preferred_name || '—')}</div>
          <div><strong>DOB / Age:</strong> ${escapeHtml(id.date_of_birth || '—')} (${escapeHtml(id.age ?? '—')} yrs)</div>
          <div><strong>Sex at Birth:</strong> ${escapeHtml(id.sex_at_birth || '—')}</div>
          <div><strong>Blood Group:</strong> ${escapeHtml(id.blood_group || '—')}</div>
          <div><strong>Language:</strong> ${escapeHtml(id.primary_language || '—')}</div>
        </div>
        <div style="margin-block-start:var(--space-4);display:flex;gap:var(--space-2);flex-wrap:wrap;">
          ${identifiers.map((i) => `<span class="badge badge--extracted">${escapeHtml(i.id_type)}: ${escapeHtml(i.masked_value)}</span>`).join('')}
        </div>
      </section>

      <section class="surface-card">
        ${secHeader('contact', `<button type="button" class="btn btn--sm" data-edit-sec="contact">Edit Contact &amp; Address</button>`)}
        <div class="grid-2" style="font-size:var(--text-sm);">
          <div><strong>Primary Phone:</strong> ${escapeHtml(cnt.primary_phone || '—')}</div>
          <div><strong>Email:</strong> ${escapeHtml(cnt.email || '—')}</div>
          <div style="grid-column:1/-1;"><strong>Address (${escapeHtml(addr.address_type || 'Home')}):</strong> ${escapeHtml([addr.line1, addr.line2, addr.city, addr.state, addr.postal_code, addr.country].filter(Boolean).join(', ') || '—')}</div>
        </div>
      </section>

      <section class="surface-card">
        ${secHeader('emergency_contacts', `<button type="button" class="btn btn--primary btn--sm" data-add-sec="emergency_contacts">+ Add Emergency Contact</button>`)}
        ${
          ecs.length
            ? `<div class="grid-2">${ecs
                .map(
                  (ec) => `
                <article class="surface-card surface-card--subtle" style="padding:var(--space-3);">
                  <div style="display:flex;justify-content:space-between;gap:8px;">
                    <strong>#${escapeHtml(ec.priority_order)} ${escapeHtml(ec.contact_name)}</strong>
                    <span class="badge badge--patient">${escapeHtml(ec.relationship)}</span>
                  </div>
                  <p class="card-subtitle">Phone: ${escapeHtml(ec.primary_phone)}</p>
                  <div style="display:flex;gap:var(--space-2);margin-block-start:var(--space-2);">
                    <button type="button" class="btn btn--sm" data-edit-item="emergency_contacts" data-item-id="${escapeHtml(ec.id)}">Edit</button>
                    <button type="button" class="btn btn--danger btn--sm" data-archive-path="/emergency-contacts/${escapeHtml(ec.id)}" data-archive-label="${escapeHtml(ec.contact_name)}">Archive</button>
                  </div>
                </article>`
                )
                .join('')}</div>`
            : '<div class="empty-state"><p class="card-subtitle">No emergency contacts added.</p></div>'
        }
      </section>
    `;
  }

  if (tab === 'medical') {
    const bg = profile.medical_background || {};
    const allergies = profile.allergies || [];
    const conditions = profile.conditions || [];
    const meds = profile.medications || [];
    const vitals = profile.vitals || [];

    return `
      <section class="surface-card">
        ${secHeader('medical_background', `<button type="button" class="btn btn--sm" data-edit-sec="medical_background">Edit Background</button> ${verifyBtn('medical_histories', bg.id || 'mh-1', bg.verified_by_clinician)}`)}
        <p style="font-size:var(--text-sm);margin-block-end:var(--space-2);">${escapeHtml(bg.summary_notes || 'No medical background summary recorded.')}</p>
        <div style="display:flex;gap:var(--space-3);flex-wrap:wrap;font-size:var(--text-xs);color:var(--color-text-secondary);">
          <span><strong>Mobility:</strong> ${escapeHtml(bg.mobility_status || '—')}</span>
          <span><strong>Transfusion Pref:</strong> ${escapeHtml(bg.blood_transfusion_pref || '—')}</span>
          <span><strong>Hospitalizations:</strong> ${escapeHtml(bg.hospitalization_history || 'None noted')}</span>
        </div>
      </section>

      <section class="surface-card">
        ${secHeader('allergies', `<button type="button" class="btn btn--primary btn--sm" data-add-sec="allergies">+ Add Allergy</button>`)}
        ${
          allergies.length
            ? `<div class="data-table-wrap"><table class="data-table"><thead><tr><th>Allergen</th><th>Category</th><th>Reaction</th><th>Severity</th><th>Source</th><th>Actions</th></tr></thead><tbody>
                ${allergies
                  .map(
                    (a) => `<tr>
                      <td><strong>${escapeHtml(a.allergen)}</strong></td>
                      <td>${escapeHtml(a.category)}</td>
                      <td>${escapeHtml(a.reaction)}</td>
                      <td><span class="badge ${a.severity === 'Severe' || a.severity === 'Life-Threatening' ? 'badge--critical' : 'badge--warning'}">${escapeHtml(a.severity)}</span></td>
                      <td>${renderProvenanceBadge(a.source)}</td>
                      <td style="display:flex;gap:6px;">
                        <button type="button" class="btn btn--sm" data-edit-item="allergies" data-item-id="${escapeHtml(a.id)}">Edit</button>
                        ${verifyBtn('allergies', a.id, a.verified_by_clinician)}
                        <button type="button" class="btn btn--danger btn--sm" data-archive-path="/allergies/${escapeHtml(a.id)}" data-archive-label="${escapeHtml(a.allergen)}">Archive</button>
                      </td>
                    </tr>`
                  )
                  .join('')}
              </tbody></table></div>`
            : '<div class="empty-state"><p class="card-subtitle">No known allergies recorded.</p></div>'
        }
      </section>

      <section class="surface-card">
        ${secHeader('conditions', `<input class="field__input" id="cond-search-input" placeholder="Filter conditions..." style="width:180px;"> <button type="button" class="btn btn--primary btn--sm" data-add-sec="conditions">+ Add Condition</button>`)}
        ${
          conditions.length
            ? `<div class="data-table-wrap"><table class="data-table" id="conditions-table"><thead><tr><th>Condition</th><th>Code</th><th>Status</th><th>Source</th><th>Actions</th></tr></thead><tbody>
                ${conditions
                  .map(
                    (c) => `<tr data-search-row="${escapeHtml(c.condition_name.toLowerCase())}">
                      <td><strong>${escapeHtml(c.condition_name)}</strong><div class="card-subtitle">${escapeHtml(c.notes)}</div></td>
                      <td>${escapeHtml(c.clinical_code || '—')}</td>
                      <td><span class="badge badge--patient">${escapeHtml(c.clinical_status)}</span></td>
                      <td>${renderProvenanceBadge(c.source)}</td>
                      <td style="display:flex;gap:6px;">
                        <button type="button" class="btn btn--sm" data-edit-item="conditions" data-item-id="${escapeHtml(c.id)}">Edit</button>
                        ${verifyBtn('conditions', c.id, c.verified_by_clinician)}
                        <button type="button" class="btn btn--danger btn--sm" data-archive-path="/conditions/${escapeHtml(c.id)}" data-archive-label="${escapeHtml(c.condition_name)}">Archive</button>
                      </td>
                    </tr>`
                  )
                  .join('')}
              </tbody></table></div>`
            : '<div class="empty-state"><p class="card-subtitle">No conditions recorded.</p></div>'
        }
      </section>

      <section class="surface-card">
        ${secHeader('medications', `<a href="#/prescriptions" class="btn btn--sm">Rx Summary View</a> <button type="button" class="btn btn--primary btn--sm" data-add-sec="medications">+ Add Medication</button>`)}
        ${
          meds.length
            ? `<div class="data-table-wrap"><table class="data-table"><thead><tr><th>Medication</th><th>Dosage</th><th>Frequency</th><th>Status</th><th>Source</th><th>Actions</th></tr></thead><tbody>
                ${meds
                  .map(
                    (m) => `<tr>
                      <td><strong>${escapeHtml(m.medication_name)}</strong></td>
                      <td>${escapeHtml(m.dosage)}</td>
                      <td>${escapeHtml(m.frequency)}</td>
                      <td><span class="badge badge--demo">${escapeHtml(m.status)}</span></td>
                      <td>${renderProvenanceBadge(m.source)}</td>
                      <td style="display:flex;gap:6px;">
                        <button type="button" class="btn btn--sm" data-edit-item="medications" data-item-id="${escapeHtml(m.id)}">Edit</button>
                        ${verifyBtn('medications', m.id, m.verified_by_clinician)}
                        <button type="button" class="btn btn--danger btn--sm" data-archive-path="/medications/${escapeHtml(m.id)}" data-archive-label="${escapeHtml(m.medication_name)}">Archive</button>
                      </td>
                    </tr>`
                  )
                  .join('')}
              </tbody></table></div>`
            : '<div class="empty-state"><p class="card-subtitle">No active medications listed.</p></div>'
        }
      </section>

      <section class="surface-card">
        ${secHeader('vitals', `<a href="#/heart-rate" class="btn btn--sm">Open rPPG Camera</a> <button type="button" class="btn btn--primary btn--sm" data-add-sec="vitals">+ Log Vitals</button>`)}
        <div class="data-table-wrap"><table class="data-table"><thead><tr><th>Timestamp</th><th>BP</th><th>Pulse</th><th>SpO2</th><th>BMI</th><th>Source Classification</th></tr></thead><tbody>
          ${vitals
            .map(
              (v) => `<tr>
                <td>${escapeHtml(v.measured_at.slice(0, 16).replace('T', ' '))}</td>
                <td>${v.bp_systolic ? `${escapeHtml(v.bp_systolic)}/${escapeHtml(v.bp_diastolic)}` : '—'}</td>
                <td><strong>${v.pulse_bpm ? `${escapeHtml(v.pulse_bpm)} BPM` : '—'}</strong></td>
                <td>${v.spo2_pct ? `${escapeHtml(v.spo2_pct)}%` : '—'}</td>
                <td>${v.bmi ?? '—'}</td>
                <td><span class="badge ${v.device_source === 'rppg_estimate' ? 'badge--warning' : 'badge--evidence'}">${v.device_source === 'rppg_estimate' ? 'rPPG Estimate (Non-Clinical)' : escapeHtml(v.device_source)}</span></td>
              </tr>`
            )
            .join('')}
        </tbody></table></div>
      </section>
    `;
  }

  if (tab === 'history') {
    const procs = profile.procedures || [];
    const fam = profile.family_history || [];
    const lf = profile.lifestyle || {};
    const imm = profile.immunizations || [];
    const timeline = profile.timeline || [];

    return `
      <section class="surface-card">
        ${secHeader('procedures', `<button type="button" class="btn btn--primary btn--sm" data-add-sec="procedures">+ Add Procedure</button>`)}
        ${procs.map((p) => `<div class="surface-card surface-card--subtle" style="padding:var(--space-3);margin-block-end:var(--space-2);display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;"><div><strong>${escapeHtml(p.procedure_name)}</strong> (${escapeHtml(p.procedure_date || 'Date N/A')})<div class="card-subtitle">${escapeHtml(p.facility)} • ${escapeHtml(p.outcome_notes)}</div></div><button type="button" class="btn btn--danger btn--sm" data-archive-path="/procedures/${escapeHtml(p.id)}" data-archive-label="${escapeHtml(p.procedure_name)}">Archive</button></div>`).join('') || '<p class="card-subtitle">No surgeries/procedures recorded (optional).</p>'}
      </section>

      <section class="surface-card">
        ${secHeader('family_history', `<button type="button" class="btn btn--primary btn--sm" data-add-sec="family_history">+ Add Family History</button>`)}
        ${fam.map((f) => `<div class="surface-card surface-card--subtle" style="padding:var(--space-3);margin-block-end:var(--space-2);display:flex;justify-content:space-between;flex-wrap:wrap;"><div><strong>${escapeHtml(f.relationship)}:</strong> ${escapeHtml(f.condition_name)} (${escapeHtml(f.living_status)})</div><button type="button" class="btn btn--danger btn--sm" data-archive-path="/family-history/${escapeHtml(f.id)}" data-archive-label="${escapeHtml(f.condition_name)}">Archive</button></div>`).join('') || '<p class="card-subtitle">No family history entries.</p>'}
      </section>

      <section class="surface-card">
        ${secHeader('lifestyle', `<button type="button" class="btn btn--sm" data-edit-sec="lifestyle">Edit Lifestyle</button>`)}
        <div class="grid-3" style="font-size:var(--text-sm);">
          <div><strong>Tobacco:</strong> ${escapeHtml(lf.tobacco_use || '—')}</div>
          <div><strong>Alcohol:</strong> ${escapeHtml(lf.alcohol_use || '—')}</div>
          <div><strong>Activity:</strong> ${escapeHtml(lf.physical_activity || '—')}</div>
          <div><strong>Diet:</strong> ${escapeHtml(lf.diet_pattern || '—')}</div>
          <div><strong>Sleep Avg:</strong> ${escapeHtml(lf.sleep_hours_avg ?? '—')} hrs</div>
          <div><strong>Notes:</strong> ${escapeHtml(lf.notes || '—')}</div>
        </div>
      </section>

      <section class="surface-card">
        ${secHeader('immunizations', `<button type="button" class="btn btn--primary btn--sm" data-add-sec="immunizations">+ Add Immunization</button>`)}
        ${imm.map((i) => `<div class="surface-card surface-card--subtle" style="padding:var(--space-3);margin-block-end:var(--space-2);display:flex;justify-content:space-between;flex-wrap:wrap;"><div><strong>${escapeHtml(i.vaccine_name)}</strong> (${escapeHtml(i.dose_number)}) — ${escapeHtml(i.administered_date)}</div><button type="button" class="btn btn--danger btn--sm" data-archive-path="/immunizations/${escapeHtml(i.id)}" data-archive-label="${escapeHtml(i.vaccine_name)}">Archive</button></div>`).join('') || '<p class="card-subtitle">No immunizations recorded.</p>'}
      </section>

      <section class="surface-card">
        ${secHeader('timeline')}
        <div class="timeline">
          ${timeline.map((t) => `<article class="timeline-item"><div style="font-size:var(--text-xs);color:var(--color-text-muted);">${escapeHtml(t.created_at.slice(0, 16).replace('T', ' '))} • ${escapeHtml(t.actor_role)}</div><strong>${escapeHtml(t.section)}:</strong> ${escapeHtml(t.summary)} ${renderProvenanceBadge(t.provenance)}</article>`).join('')}
        </div>
      </section>
    `;
  }

  if (tab === 'documents') {
    const docs = profile.documents || [];
    return `
      <section class="surface-card">
        ${secHeader('documents', `<a href="#/documents" class="btn btn--primary btn--sm">Upload / Manage Documents →</a>`)}
        <div class="data-table-wrap"><table class="data-table"><thead><tr><th>Document</th><th>Category</th><th>Status</th><th>Extraction Summary</th><th>Source</th></tr></thead><tbody>
          ${docs.map((d) => `<tr><td><strong>${escapeHtml(d.file_name || d.name)}</strong></td><td>${escapeHtml(d.category)}</td><td><span class="badge badge--evidence">${escapeHtml(d.processing_status || d.status)}</span></td><td>${escapeHtml(d.summary)}</td><td>${renderProvenanceBadge(d.provenance)}</td></tr>`).join('')}
        </tbody></table></div>
      </section>
    `;
  }

  if (tab === 'care-team') {
    const clinicians = profile.care_team || [];
    const caregivers = profile.caregivers || [];
    const ins = profile.insurance || [];
    const apts = profile.appointments || [];

    return `
      <section class="surface-card">
        ${secHeader('care_team', `<button type="button" class="btn btn--primary btn--sm" data-add-sec="caregivers">+ Authorize Caregiver</button>`)}
        <h3 class="card-title" style="font-size:var(--text-sm);margin-block-end:var(--space-2);">Connected Clinicians</h3>
        <div class="grid-2" style="margin-block-end:var(--space-4);">
          ${clinicians.map((c) => `<div class="surface-card surface-card--subtle" style="padding:var(--space-3);"><div style="display:flex;justify-content:space-between;"><strong>${escapeHtml(c.full_name)}</strong><span class="badge ${c.status === 'active' ? 'badge--evidence' : 'badge--demo'}">${escapeHtml(c.status)}</span></div><div class="card-subtitle">${escapeHtml(c.specialty)} • ${escapeHtml(c.facility)}</div><div class="card-subtitle">Scope: ${escapeHtml(c.permission_scope)} • Expires: ${escapeHtml((c.expires_at || '').slice(0, 10) || 'No expiry')}</div>${c.status === 'active' ? `<button type="button" class="btn btn--danger btn--sm" style="margin-block-start:8px;" data-archive-path="/care-team/${escapeHtml(c.id)}" data-archive-label="${escapeHtml(c.full_name)}">Revoke Access</button>` : ''}</div>`).join('') || '<p class="card-subtitle">No connected clinicians.</p>'}
        </div>

        <h3 class="card-title" style="font-size:var(--text-sm);margin-block-end:var(--space-2);">Authorized Caregivers</h3>
        <div class="grid-2">
          ${caregivers.map((cg) => `<div class="surface-card surface-card--subtle" style="padding:var(--space-3);"><div style="display:flex;justify-content:space-between;"><strong>${escapeHtml(cg.full_name)} (${escapeHtml(cg.relationship)})</strong><span class="badge ${cg.status === 'active' ? 'badge--patient' : 'badge--demo'}">${escapeHtml(cg.status)}</span></div><div class="card-subtitle">Scope: ${escapeHtml(cg.permission_scope)} • Expires: ${escapeHtml((cg.expires_at || '').slice(0, 10))}</div>${cg.status === 'active' ? `<button type="button" class="btn btn--danger btn--sm" style="margin-block-start:8px;" data-archive-path="/caregivers/${escapeHtml(cg.id)}" data-archive-label="${escapeHtml(cg.full_name)}">Revoke</button>` : ''}</div>`).join('') || '<p class="card-subtitle">No caregivers authorized.</p>'}
        </div>
      </section>

      <section class="surface-card">
        ${secHeader('insurance', `<button type="button" class="btn btn--primary btn--sm" data-add-sec="insurance">+ Add Policy</button>`)}
        ${ins.map((i) => `<div class="surface-card surface-card--subtle" style="padding:var(--space-3);margin-block-end:var(--space-2);display:flex;justify-content:space-between;flex-wrap:wrap;"><div><strong>${escapeHtml(i.provider_name)}</strong> — ${escapeHtml(i.plan_name)} (${escapeHtml(i.masked_policy_number)})<div class="card-subtitle">Holder: ${escapeHtml(i.policy_holder)} • Valid Until: ${escapeHtml(i.valid_until || '—')}</div></div><button type="button" class="btn btn--danger btn--sm" data-archive-path="/insurance/${escapeHtml(i.id)}" data-archive-label="${escapeHtml(i.provider_name)}">Archive</button></div>`).join('') || '<p class="card-subtitle">No insurance policies added.</p>'}
      </section>

      <section class="surface-card">
        ${secHeader('appointments', `<button type="button" class="btn btn--primary btn--sm" data-add-sec="appointments">+ Schedule Appointment</button>`)}
        ${apts.map((a) => `<div class="surface-card surface-card--subtle" style="padding:var(--space-3);margin-block-end:var(--space-2);display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;"><div><strong>${escapeHtml(a.title)}</strong> <span class="badge badge--patient">${escapeHtml(a.visit_mode)}</span><div class="card-subtitle">${escapeHtml(a.scheduled_at.slice(0, 16).replace('T', ' '))} • ${escapeHtml(a.location)}</div></div><span class="badge ${a.status === 'Completed' ? 'badge--evidence' : 'badge--warning'}">${escapeHtml(a.status)}</span></div>`).join('') || '<p class="card-subtitle">No upcoming appointments.</p>'}
      </section>
    `;
  }

  if (tab === 'privacy') {
    const consents = profile.consents || [];
    const audits = profile.audit_logs || [];
    return `
      <section class="surface-card">
        ${secHeader('consent_privacy')}
        <div style="display:flex;flex-direction:column;gap:var(--space-3);">
          ${consents
            .map(
              (c) => `
            <div class="surface-card surface-card--subtle" style="padding:var(--space-3);display:flex;justify-content:space-between;align-items:center;gap:var(--space-3);flex-wrap:wrap;">
              <div>
                <strong>${escapeHtml(c.consent_type)}</strong>
                <span class="badge ${c.granted ? 'badge--evidence' : 'badge--demo'}" style="margin-inline-start:6px;">${c.granted ? 'Granted' : 'Withdrawn'}</span>
                <p class="card-subtitle">${escapeHtml(c.purpose)} (${escapeHtml(c.regulatory_basis)})</p>
              </div>
              <button type="button" class="btn btn--sm ${c.granted ? 'btn--danger' : 'btn--teal'}" data-toggle-consent="${escapeHtml(c.id)}" data-consent-next="${!c.granted}">
                ${c.granted ? 'Withdraw Consent' : 'Grant Consent'}
              </button>
            </div>`
            )
            .join('')}
        </div>
      </section>

      <section class="surface-card">
        <div class="card-header"><h2 class="card-title">Security &amp; Access Audit Log</h2></div>
        <div class="data-table-wrap"><table class="data-table"><thead><tr><th>Time</th><th>Actor Role</th><th>Action</th><th>Resource</th><th>Outcome</th></tr></thead><tbody>
          ${audits.slice(0, 10).map((a) => `<tr><td>${escapeHtml(a.created_at.slice(0, 16).replace('T', ' '))}</td><td>${escapeHtml(a.actor_role)}</td><td>${escapeHtml(a.action)}</td><td>${escapeHtml(a.resource_type)}</td><td><span class="badge ${a.outcome === 'allowed' ? 'badge--evidence' : 'badge--critical'}">${escapeHtml(a.outcome)}</span></td></tr>`).join('')}
        </tbody></table></div>
      </section>
    `;
  }

  if (tab === 'settings') {
    const prefs = profile.preferences || {};
    const acc = profile.account || {};
    const sessions = profile.sessions || [];
    return `
      <section class="surface-card">
        ${secHeader('preferences')}
        <form id="profile-prefs-form" class="form-grid">
          <div class="field"><label class="field__label" for="pr-lang">Language</label>
            <select class="field__select" id="pr-lang" name="preferred_language">
              ${['en', 'hi', 'te', 'ta'].map((l) => `<option value="${l}" ${prefs.preferred_language === l ? 'selected' : ''}>${l.toUpperCase()}</option>`).join('')}
            </select>
          </div>
          <div class="field"><label class="field__label" for="pr-ch">Communication Channel</label>
            <input class="field__input" id="pr-ch" name="communication_channel" value="${escapeHtml(prefs.communication_channel || 'in_app')}">
          </div>
          <label style="display:flex;gap:8px;align-items:center;"><input type="checkbox" name="compact_density" ${prefs.compact_density ? 'checked' : ''}> Compact Density</label>
          <label style="display:flex;gap:8px;align-items:center;"><input type="checkbox" name="high_contrast" ${prefs.high_contrast ? 'checked' : ''}> High-Contrast Hints</label>
          <div class="field field--full"><button type="submit" class="btn btn--primary btn--sm">Save Preferences</button></div>
        </form>
      </section>

      <section class="surface-card">
        ${secHeader('account_auth')}
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:var(--space-3);margin-block-end:var(--space-4);">
          <div>
            <strong>Account Email:</strong> ${escapeHtml(acc.email || '—')} <span class="badge badge--patient">${escapeHtml(acc.role || state.role)}</span>
            <div class="card-subtitle">Two-Factor Auth: ${acc.two_factor_enabled ? `Enabled (${escapeHtml(acc.two_factor_method)})` : 'Disabled'}</div>
          </div>
          <button type="button" class="btn btn--sm ${acc.two_factor_enabled ? '' : 'btn--teal'}" id="toggle-2fa-btn" data-next-2fa="${!acc.two_factor_enabled}">
            ${acc.two_factor_enabled ? 'Disable 2FA' : 'Enable 2FA (Authenticator)'}
          </button>
        </div>

        <h3 class="card-title" style="font-size:var(--text-sm);margin-block-end:var(--space-2);">Active Authentication Sessions</h3>
        <div style="display:flex;flex-direction:column;gap:var(--space-2);">
          ${sessions.map((s) => `<div class="surface-card surface-card--subtle" style="padding:var(--space-3);display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;"><div><strong>${escapeHtml(s.device_label)}</strong><div class="card-subtitle">Created: ${escapeHtml(s.created_at.slice(0, 16))} • Status: ${s.revoked ? 'Revoked' : 'Active'}</div></div>${!s.revoked ? `<button type="button" class="btn btn--danger btn--sm" data-revoke-sess="${escapeHtml(s.id)}">Revoke Session</button>` : ''}</div>`).join('')}
        </div>
      </section>
    `;
  }

  return '';
}
