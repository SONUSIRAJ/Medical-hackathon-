import { escapeHtml, showToast } from '../utils/dom.js';
import { renderProvenanceBadge } from '../components/ProvenanceBadge.js';
import { renderSafetyBanner } from '../components/SafetyBanner.js';
import { closeModal, openModal } from '../components/Modal.js';
import { PrescriptionScannerModal } from '../components/PrescriptionScannerModal.js';
import { apiClient } from '../services/apiClient.js';

export function renderPrescriptionSummaryPage(state) {
  return `
    ${renderSafetyBanner('default', 'Prescription summaries organize entered or extracted medicines for readability. Never invent dosages or alter instructions without consulting a qualified prescriber or pharmacist.')}

    <section class="surface-card">
      <div class="card-header">
        <div>
          <h1 class="card-title" style="font-size:var(--text-xl);">Prescription Summary &amp; Verification</h1>
          <p class="card-subtitle">Enter, edit, and verify medication details. Numeric dosages remain locked across language views.</p>
        </div>
        <div style="display:flex;gap:var(--space-2);align-items:center;flex-wrap:wrap;">
          <label for="rx-lang-select" class="sr-only">Instruction Language</label>
          <select id="rx-lang-select" class="field__select" style="width:auto;">
            <option value="en" ${state.preferredLanguage === 'en' ? 'selected' : ''}>English</option>
            <option value="hi" ${state.preferredLanguage === 'hi' ? 'selected' : ''}>Hindi (हिन्दी)</option>
            <option value="te" ${state.preferredLanguage === 'te' ? 'selected' : ''}>Telugu (తెలుగు)</option>
          </select>
          <button type="button" class="btn btn--teal btn--sm" id="rx-scan-open">Scan Prescription</button>
          <button type="button" class="btn btn--primary btn--sm" id="rx-add-open">+ Add Prescription</button>
        </div>
      </div>

      <div class="grid-2">
        ${state.prescriptions
          .map((rx) => {
            const note =
              state.preferredLanguage === 'hi' && rx.hindiNote
                ? rx.hindiNote
                : state.preferredLanguage === 'te' && rx.teluguNote
                ? rx.teluguNote
                : rx.instruction;
            const sched = rx.schedule || {};
            return `
            <article class="surface-card surface-card--subtle">
              <div style="display:flex;justify-content:space-between;gap:var(--space-2);flex-wrap:wrap;margin-block-end:var(--space-2);">
                <h2 class="card-title">${escapeHtml(rx.medication)}</h2>
                <div style="display:flex;gap:6px;flex-wrap:wrap;">
                  ${renderProvenanceBadge(rx.provenance)}
                  <span class="badge ${rx.verified ? 'badge--clinician' : 'badge--warning'}">
                    ${rx.verified ? 'Verified' : 'Needs Verification'}
                  </span>
                </div>
              </div>
              <p style="font-size:var(--text-sm);margin-block-end:var(--space-2);">
                <strong>Dosage:</strong> <span class="badge badge--extracted">${escapeHtml(rx.dosage)}</span>
                ${rx.frequency ? `<span class="card-subtitle"> • ${escapeHtml(rx.frequency)}</span>` : ''}
                ${rx.duration ? `<span class="card-subtitle"> • ${escapeHtml(rx.duration)}</span>` : ''}
              </p>
              <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;margin-block-end:var(--space-3);">
                <span class="badge ${sched.morning ? 'badge--evidence' : 'badge--demo'}">Morning: ${sched.morning ? 'Yes' : '—'}</span>
                <span class="badge ${sched.afternoon ? 'badge--evidence' : 'badge--demo'}">Afternoon: ${sched.afternoon ? 'Yes' : '—'}</span>
                <span class="badge ${sched.night ? 'badge--evidence' : 'badge--demo'}">Night: ${sched.night ? 'Yes' : '—'}</span>
                ${sched.prn ? '<span class="badge badge--warning">PRN (As Needed)</span>' : ''}
              </div>
              <p style="font-size:var(--text-sm);padding:var(--space-3);border-radius:var(--radius-sm);background:var(--color-bg-canvas);border:1px solid var(--color-border);margin-block-end:var(--space-3);">
                ${escapeHtml(note)}
              </p>
              <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;">
                <button type="button" class="btn btn--sm" data-rx-edit="${escapeHtml(rx.id)}">Edit Details</button>
                ${
                  state.role === 'clinician'
                    ? `<button type="button" class="btn btn--teal btn--sm" data-rx-verify="${escapeHtml(rx.id)}">${rx.verified ? 'Mark Unverified' : 'Confirm as Clinician'}</button>`
                    : ''
                }
              </div>
            </article>`;
          })
          .join('')}
      </div>
    </section>
  `;
}

export function bindPrescriptionSummaryPage(root, store) {
  root.querySelector('#rx-lang-select')?.addEventListener('change', (e) => {
    store.setLanguage(e.target.value);
  });

  root.querySelector('#rx-scan-open')?.addEventListener('click', () => {
    new PrescriptionScannerModal({
      onComplete: async () => {
        await store.refreshFromBackend?.();
        showToast('Prescription scan saved for clinical review.');
      },
    });
  });

  root.querySelector('#rx-add-open')?.addEventListener('click', () => {
    openModal({
      title: 'Add Prescription Entry',
      bodyHtml: `
        <form id="rx-create-form" class="form-grid">
          <div class="field field--full">
            <label class="field__label" for="rx-med">Medicine Name</label>
            <input class="field__input" id="rx-med" name="medication" required>
          </div>
          <div class="field">
            <label class="field__label" for="rx-dose">Exact Dosage (from prescription)</label>
            <input class="field__input" id="rx-dose" name="dosage" placeholder="e.g., 500 mg (1 tablet)" required>
          </div>
          <div class="field">
            <label class="field__label" for="rx-freq">Frequency</label>
            <input class="field__input" id="rx-freq" name="frequency" placeholder="e.g., Once daily" required>
          </div>
          <div class="field field--full">
            <label class="field__label" for="rx-dur">Duration</label>
            <input class="field__input" id="rx-dur" name="duration" value="14 days">
          </div>
          <div class="field field--full" style="flex-direction:row;gap:var(--space-4);flex-wrap:wrap;">
            <label><input type="checkbox" name="morning"> Morning</label>
            <label><input type="checkbox" name="afternoon"> Afternoon</label>
            <label><input type="checkbox" name="night"> Night</label>
            <label><input type="checkbox" name="prn"> PRN (As needed)</label>
          </div>
          <div class="field field--full">
            <label class="field__label" for="rx-inst">Instructions</label>
            <textarea class="field__textarea" id="rx-inst" name="instruction" rows="2" required></textarea>
          </div>
          <div class="field field--full">
            <button type="submit" class="btn btn--primary">Save Prescription</button>
          </div>
        </form>
      `
    });

    document.getElementById('rx-create-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const payload = {
        medication: String(fd.get('medication') || '').trim(),
        dosage: String(fd.get('dosage') || '').trim(),
        frequency: String(fd.get('frequency') || '').trim(),
        duration: String(fd.get('duration') || 'As prescribed').trim(),
        instruction: String(fd.get('instruction') || '').trim(),
        morning: Boolean(fd.get('morning')),
        afternoon: Boolean(fd.get('afternoon')),
        night: Boolean(fd.get('night')),
        prn: Boolean(fd.get('prn'))
      };
      try {
        if (store.getState().backendOnline) {
          const res = await apiClient.createPrescription(payload);
          store.addPrescription(res.prescription);
        } else {
          const isClin = store.getState().role === 'clinician';
          store.addPrescription({
            id: `rx-${Date.now()}`,
            ...payload,
            schedule: { morning: payload.morning, afternoon: payload.afternoon, night: payload.night, prn: payload.prn },
            provenance: isClin ? 'clinician_confirmed' : 'patient_provided',
            verified: isClin
          });
        }
        closeModal();
        showToast('Prescription entry saved.');
      } catch (err) {
        showToast(err.message);
      }
    });
  });

  root.querySelectorAll('[data-rx-edit]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const id = btn.getAttribute('data-rx-edit');
      const rx = store.getState().prescriptions.find((r) => r.id === id);
      if (!rx) return;
      openModal({
        title: `Edit Prescription — ${rx.medication}`,
        bodyHtml: `
          <form id="rx-edit-form" class="form-grid">
            <div class="field field--full">
              <label class="field__label" for="rx-e-med">Medicine Name</label>
              <input class="field__input" id="rx-e-med" name="medication" value="${escapeHtml(rx.medication)}" required>
            </div>
            <div class="field">
              <label class="field__label" for="rx-e-dose">Dosage</label>
              <input class="field__input" id="rx-e-dose" name="dosage" value="${escapeHtml(rx.dosage)}" required>
            </div>
            <div class="field">
              <label class="field__label" for="rx-e-freq">Frequency</label>
              <input class="field__input" id="rx-e-freq" name="frequency" value="${escapeHtml(rx.frequency || 'As directed')}" required>
            </div>
            <div class="field field--full">
              <label class="field__label" for="rx-e-inst">Instructions</label>
              <textarea class="field__textarea" id="rx-e-inst" name="instruction" rows="2" required>${escapeHtml(rx.instruction)}</textarea>
            </div>
            <div class="field field--full">
              <button type="submit" class="btn btn--primary">Update Prescription</button>
            </div>
          </form>
        `
      });
      document.getElementById('rx-edit-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const updates = {
          medication: String(fd.get('medication')).trim(),
          dosage: String(fd.get('dosage')).trim(),
          frequency: String(fd.get('frequency')).trim(),
          instruction: String(fd.get('instruction')).trim()
        };
        try {
          if (store.getState().backendOnline) {
            const res = await apiClient.updatePrescription(id, updates);
            store.updatePrescription(id, res.prescription);
          } else {
            store.updatePrescription(id, updates);
          }
          closeModal();
          showToast('Prescription updated.');
        } catch (err) {
          showToast(err.message);
        }
      });
    });
  });

  root.querySelectorAll('[data-rx-verify]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const id = btn.getAttribute('data-rx-verify');
      const rx = store.getState().prescriptions.find((r) => r.id === id);
      if (!rx) return;
      const nextVerified = !rx.verified;
      try {
        if (store.getState().backendOnline) {
          const res = await apiClient.updatePrescription(id, { verified: nextVerified });
          store.updatePrescription(id, res.prescription);
        } else {
          store.updatePrescription(id, {
            verified: nextVerified,
            provenance: nextVerified ? 'clinician_confirmed' : 'extracted'
          });
        }
        showToast(nextVerified ? 'Prescription confirmed by clinician.' : 'Verification removed.');
      } catch (err) {
        showToast(err.message);
      }
    });
  });
}
