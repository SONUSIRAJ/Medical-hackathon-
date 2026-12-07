import { escapeHtml, showToast } from '../../utils/dom.js';
import { closeModal, openModal } from '../../components/Modal.js';
import { validateEmail, validatePhone } from '../../services/profileSchemas.js';

/**
 * Opens an accessible modal form with inline validation and unsaved-changes protection.
 */
export function openValidatedFormModal({ title, fieldsHtml, validateFn, onSubmit }) {
  openModal({
    title,
    bodyHtml: `
      <form id="profile-modal-form" class="form-grid" novalidate>
        ${fieldsHtml}
        <div id="profile-modal-err" class="field field--full field__error" hidden></div>
        <div class="field field--full" style="flex-direction:row;justify-content:flex-end;gap:var(--space-2);">
          <button type="button" class="btn" id="profile-modal-cancel">Cancel</button>
          <button type="submit" class="btn btn--primary" id="profile-modal-save">Save Record</button>
        </div>
      </form>
    `
  });

  const dialog = document.getElementById('app-modal');
  const form = document.getElementById('profile-modal-form');
  const errBox = document.getElementById('profile-modal-err');
  const cancelBtn = document.getElementById('profile-modal-cancel');
  const saveBtn = document.getElementById('profile-modal-save');
  let isDirty = false;

  form?.addEventListener('input', () => {
    isDirty = true;
  });
  form?.addEventListener('change', () => {
    isDirty = true;
  });

  const handleCloseAttempt = (e) => {
    if (isDirty && !window.confirm('You have unsaved changes in this form. Discard them?')) {
      e?.preventDefault();
      return false;
    }
    return true;
  };

  const onCancelEvt = (e) => handleCloseAttempt(e);
  dialog?.addEventListener('cancel', onCancelEvt);

  cancelBtn?.addEventListener('click', () => {
    if (handleCloseAttempt()) {
      dialog?.removeEventListener('cancel', onCancelEvt);
      closeModal();
    }
  });

  form?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(form);
    const values = Object.fromEntries(fd.entries());
    form.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
      values[cb.name] = cb.checked;
    });

    if (validateFn) {
      const msg = validateFn(values);
      if (msg) {
        errBox.hidden = false;
        errBox.textContent = msg;
        return;
      }
    }

    errBox.hidden = true;
    saveBtn.disabled = true;
    saveBtn.textContent = 'Saving...';
    try {
      await onSubmit(values);
      isDirty = false;
      dialog?.removeEventListener('cancel', onCancelEvt);
      closeModal();
    } catch (err) {
      errBox.hidden = false;
      errBox.textContent = err.message || 'Could not save record.';
      saveBtn.disabled = false;
      saveBtn.textContent = 'Save Record';
    }
  });
}

export function openProfileSectionEditor(sectionId, profile, apiAction, existingItem = null) {
  if (sectionId === 'identity') {
    const id = profile.identity || {};
    openValidatedFormModal({
      title: 'Edit Identity & Demographics',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="f-fn">Full Legal Name *</label><input class="field__input" id="f-fn" name="full_name" value="${escapeHtml(id.full_name || '')}" required></div>
        <div class="field"><label class="field__label" for="f-pn">Preferred Name</label><input class="field__input" id="f-pn" name="preferred_name" value="${escapeHtml(id.preferred_name || '')}"></div>
        <div class="field"><label class="field__label" for="f-dob">Date of Birth</label><input class="field__input" id="f-dob" name="date_of_birth" type="date" value="${escapeHtml(id.date_of_birth || '')}"></div>
        <div class="field"><label class="field__label" for="f-age">Age *</label><input class="field__input" id="f-age" name="age" type="number" min="0" max="125" value="${escapeHtml(id.age ?? '')}" required></div>
        <div class="field"><label class="field__label" for="f-sex">Sex at Birth *</label>
          <select class="field__select" id="f-sex" name="sex_at_birth">
            ${['Male', 'Female', 'Intersex', 'Prefer not to say'].map((o) => `<option value="${o}" ${id.sex_at_birth === o ? 'selected' : ''}>${o}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label class="field__label" for="f-bg">Blood Group</label><input class="field__input" id="f-bg" name="blood_group" value="${escapeHtml(id.blood_group || '')}"></div>
        <div class="field"><label class="field__label" for="f-lang">Primary Language *</label><input class="field__input" id="f-lang" name="primary_language" value="${escapeHtml(id.primary_language || 'English')}" required></div>
        <div class="field"><label class="field__label" for="f-nat">Nationality</label><input class="field__input" id="f-nat" name="nationality" value="${escapeHtml(id.nationality || 'Indian')}"></div>
      `,
      validateFn: (v) => (!v.full_name?.trim() ? 'Full legal name is required.' : ''),
      onSubmit: (v) => apiAction('/identity', 'PUT', { ...v, age: v.age ? Number(v.age) : null })
    });
    return;
  }

  if (sectionId === 'contact') {
    const c = profile.contact || {};
    const a = (profile.addresses || [])[0] || {};
    openValidatedFormModal({
      title: 'Edit Contact & Address',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="f-ph">Primary Phone *</label><input class="field__input" id="f-ph" name="primary_phone" value="${escapeHtml(c.primary_phone || '')}" required></div>
        <div class="field"><label class="field__label" for="f-em">Email *</label><input class="field__input" id="f-em" name="email" type="email" value="${escapeHtml(c.email || '')}" required></div>
        <div class="field field--full"><label class="field__label" for="f-l1">Address Line 1 *</label><input class="field__input" id="f-l1" name="line1" value="${escapeHtml(a.line1 || '')}" required></div>
        <div class="field"><label class="field__label" for="f-ct">City *</label><input class="field__input" id="f-ct" name="city" value="${escapeHtml(a.city || '')}" required></div>
        <div class="field"><label class="field__label" for="f-st">State *</label><input class="field__input" id="f-st" name="state" value="${escapeHtml(a.state || '')}" required></div>
        <div class="field"><label class="field__label" for="f-pc">Postal Code *</label><input class="field__input" id="f-pc" name="postal_code" value="${escapeHtml(a.postal_code || '')}" required></div>
        <div class="field"><label class="field__label" for="f-co">Country</label><input class="field__input" id="f-co" name="country" value="${escapeHtml(a.country || 'India')}"></div>
      `,
      validateFn: (v) => {
        if (!validatePhone(v.primary_phone)) return 'Enter a valid primary phone number.';
        if (!validateEmail(v.email)) return 'Enter a valid email address.';
        if (!v.line1?.trim() || !v.city?.trim() || !v.postal_code?.trim()) return 'Address line 1, city, and postal code are required.';
        return '';
      },
      onSubmit: (v) => apiAction('/contact', 'PUT', v)
    });
    return;
  }

  if (sectionId === 'emergency_contacts') {
    const it = existingItem || {};
    openValidatedFormModal({
      title: existingItem ? 'Edit Emergency Contact' : 'Add Emergency Contact',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="ec-name">Contact Name *</label><input class="field__input" id="ec-name" name="contact_name" value="${escapeHtml(it.contact_name || '')}" required></div>
        <div class="field"><label class="field__label" for="ec-rel">Relationship *</label><input class="field__input" id="ec-rel" name="relationship" value="${escapeHtml(it.relationship || '')}" required></div>
        <div class="field"><label class="field__label" for="ec-ph">Primary Phone *</label><input class="field__input" id="ec-ph" name="primary_phone" value="${escapeHtml(it.primary_phone || '')}" required></div>
        <div class="field"><label class="field__label" for="ec-pr">Priority Order</label><input class="field__input" id="ec-pr" name="priority_order" type="number" min="1" max="10" value="${escapeHtml(it.priority_order || 1)}"></div>
        <div class="field field--full"><label class="field__label" for="ec-notes">Notes</label><input class="field__input" id="ec-notes" name="notes" value="${escapeHtml(it.notes || '')}"></div>
      `,
      validateFn: (v) => (!v.contact_name?.trim() || !validatePhone(v.primary_phone) ? 'Valid contact name and phone number are required.' : ''),
      onSubmit: (v) =>
        apiAction(
          existingItem ? `/emergency-contacts/${encodeURIComponent(existingItem.id)}` : '/emergency-contacts',
          existingItem ? 'PUT' : 'POST',
          { ...v, priority_order: Number(v.priority_order || 1), can_receive_alerts: true }
        )
    });
    return;
  }

  if (sectionId === 'allergies') {
    const it = existingItem || {};
    openValidatedFormModal({
      title: existingItem ? 'Edit Allergy' : 'Add Allergy / Adverse Reaction',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="alg-n">Allergen / Substance *</label><input class="field__input" id="alg-n" name="allergen" value="${escapeHtml(it.allergen || '')}" required></div>
        <div class="field"><label class="field__label" for="alg-c">Category</label>
          <select class="field__select" id="alg-c" name="category">
            ${['Medication', 'Food', 'Environmental', 'Contrast/Latex', 'Other'].map((o) => `<option value="${o}" ${it.category === o ? 'selected' : ''}>${o}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label class="field__label" for="alg-r">Reaction *</label><input class="field__input" id="alg-r" name="reaction" value="${escapeHtml(it.reaction || '')}" required></div>
        <div class="field"><label class="field__label" for="alg-s">Severity</label>
          <select class="field__select" id="alg-s" name="severity">
            ${['Mild', 'Moderate', 'Severe', 'Life-Threatening'].map((o) => `<option value="${o}" ${it.severity === o ? 'selected' : ''}>${o}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label class="field__label" for="alg-d">Onset Date</label><input class="field__input" id="alg-d" name="onset_date" type="date" value="${escapeHtml(it.onset_date || '')}"></div>
        <div class="field"><label class="field__label" for="alg-st">Status</label>
          <select class="field__select" id="alg-st" name="status">
            ${['Active', 'Resolved'].map((o) => `<option value="${o}" ${it.status === o ? 'selected' : ''}>${o}</option>`).join('')}
          </select>
        </div>
      `,
      validateFn: (v) => (!v.allergen?.trim() || !v.reaction?.trim() ? 'Allergen and reaction are required.' : ''),
      onSubmit: (v) => apiAction(existingItem ? `/allergies/${encodeURIComponent(existingItem.id)}` : '/allergies', existingItem ? 'PUT' : 'POST', v)
    });
    return;
  }

  if (sectionId === 'conditions') {
    const it = existingItem || {};
    openValidatedFormModal({
      title: existingItem ? 'Edit Medical Condition' : 'Add Medical Condition / Diagnosis',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="cnd-n">Condition Name *</label><input class="field__input" id="cnd-n" name="condition_name" value="${escapeHtml(it.condition_name || '')}" required></div>
        <div class="field"><label class="field__label" for="cnd-code">Clinical Code (ICD/SNOMED optional)</label><input class="field__input" id="cnd-code" name="clinical_code" value="${escapeHtml(it.clinical_code || '')}"></div>
        <div class="field"><label class="field__label" for="cnd-st">Clinical Status</label>
          <select class="field__select" id="cnd-st" name="clinical_status">
            ${['Active', 'Chronic', 'In Remission', 'Resolved'].map((o) => `<option value="${o}" ${it.clinical_status === o ? 'selected' : ''}>${o}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label class="field__label" for="cnd-dt">Onset Date</label><input class="field__input" id="cnd-dt" name="onset_date" type="date" value="${escapeHtml(it.onset_date || '')}"></div>
        <div class="field field--full"><label class="field__label" for="cnd-nt">Notes</label><textarea class="field__textarea" id="cnd-nt" name="notes" rows="2">${escapeHtml(it.notes || '')}</textarea></div>
      `,
      validateFn: (v) => (!v.condition_name?.trim() ? 'Condition name is required.' : ''),
      onSubmit: (v) => apiAction(existingItem ? `/conditions/${encodeURIComponent(existingItem.id)}` : '/conditions', existingItem ? 'PUT' : 'POST', v)
    });
    return;
  }

  if (sectionId === 'medications') {
    const it = existingItem || {};
    openValidatedFormModal({
      title: existingItem ? 'Edit Medication' : 'Add Medication',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="m-n">Medication Name *</label><input class="field__input" id="m-n" name="medication_name" value="${escapeHtml(it.medication_name || '')}" required></div>
        <div class="field"><label class="field__label" for="m-d">Dosage *</label><input class="field__input" id="m-d" name="dosage" value="${escapeHtml(it.dosage || '')}" required></div>
        <div class="field"><label class="field__label" for="m-f">Frequency *</label><input class="field__input" id="m-f" name="frequency" value="${escapeHtml(it.frequency || '')}" required></div>
        <div class="field"><label class="field__label" for="m-r">Route</label><input class="field__input" id="m-r" name="route" value="${escapeHtml(it.route || 'Oral')}"></div>
        <div class="field"><label class="field__label" for="m-p">Prescriber</label><input class="field__input" id="m-p" name="prescriber" value="${escapeHtml(it.prescriber || '')}"></div>
        <div class="field"><label class="field__label" for="m-s">Status</label>
          <select class="field__select" id="m-s" name="status">
            ${['Active', 'Completed', 'Paused'].map((o) => `<option value="${o}" ${it.status === o ? 'selected' : ''}>${o}</option>`).join('')}
          </select>
        </div>
      `,
      validateFn: (v) => (!v.medication_name?.trim() || !v.dosage?.trim() || !v.frequency?.trim() ? 'Name, dosage, and frequency are required.' : ''),
      onSubmit: (v) => apiAction(existingItem ? `/medications/${encodeURIComponent(existingItem.id)}` : '/medications', existingItem ? 'PUT' : 'POST', v)
    });
    return;
  }

  if (sectionId === 'vitals') {
    openValidatedFormModal({
      title: 'Record Vital & Physical Measurements',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="v-ht">Height (cm)</label><input class="field__input" id="v-ht" name="height_cm" type="number" step="0.1"></div>
        <div class="field"><label class="field__label" for="v-wt">Weight (kg)</label><input class="field__input" id="v-wt" name="weight_kg" type="number" step="0.1"></div>
        <div class="field"><label class="field__label" for="v-sys">BP Systolic (mmHg)</label><input class="field__input" id="v-sys" name="bp_systolic" type="number"></div>
        <div class="field"><label class="field__label" for="v-dia">BP Diastolic (mmHg)</label><input class="field__input" id="v-dia" name="bp_diastolic" type="number"></div>
        <div class="field"><label class="field__label" for="v-pls">Pulse (BPM)</label><input class="field__input" id="v-pls" name="pulse_bpm" type="number"></div>
        <div class="field"><label class="field__label" for="v-spo">SpO2 (%)</label><input class="field__input" id="v-spo" name="spo2_pct" type="number"></div>
        <div class="field"><label class="field__label" for="v-src">Measurement Source</label>
          <select class="field__select" id="v-src" name="device_source">
            <option value="validated_device">Validated Medical Device</option>
            <option value="manual_entry">Manual Clinic/Home Entry</option>
            <option value="rppg_estimate">Contactless rPPG Estimate</option>
          </select>
        </div>
        <div class="field"><label class="field__label" for="v-nt">Notes</label><input class="field__input" id="v-nt" name="notes"></div>
      `,
      onSubmit: (v) =>
        apiAction('/vitals', 'POST', {
          height_cm: v.height_cm ? Number(v.height_cm) : null,
          weight_kg: v.weight_kg ? Number(v.weight_kg) : null,
          bp_systolic: v.bp_systolic ? Number(v.bp_systolic) : null,
          bp_diastolic: v.bp_diastolic ? Number(v.bp_diastolic) : null,
          pulse_bpm: v.pulse_bpm ? Number(v.pulse_bpm) : null,
          spo2_pct: v.spo2_pct ? Number(v.spo2_pct) : null,
          device_source: v.device_source,
          notes: v.notes || ''
        })
    });
    return;
  }

  if (sectionId === 'procedures') {
    openValidatedFormModal({
      title: 'Add Surgical / Procedural History',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="p-n">Procedure Name *</label><input class="field__input" id="p-n" name="procedure_name" required></div>
        <div class="field"><label class="field__label" for="p-d">Date</label><input class="field__input" id="p-d" name="procedure_date" type="date"></div>
        <div class="field"><label class="field__label" for="p-f">Hospital / Facility</label><input class="field__input" id="p-f" name="facility"></div>
        <div class="field"><label class="field__label" for="p-c">Surgeon / Clinician</label><input class="field__input" id="p-c" name="clinician_name"></div>
        <div class="field field--full"><label class="field__label" for="p-o">Outcome Notes</label><textarea class="field__textarea" id="p-o" name="outcome_notes" rows="2"></textarea></div>
      `,
      validateFn: (v) => (!v.procedure_name?.trim() ? 'Procedure name is required.' : ''),
      onSubmit: (v) => apiAction('/procedures', 'POST', v)
    });
    return;
  }

  if (sectionId === 'family_history') {
    openValidatedFormModal({
      title: 'Add Family Medical History',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="fh-r">Relative *</label><input class="field__input" id="fh-r" name="relationship" placeholder="e.g., Mother, Sibling" required></div>
        <div class="field"><label class="field__label" for="fh-c">Condition *</label><input class="field__input" id="fh-c" name="condition_name" required></div>
        <div class="field"><label class="field__label" for="fh-a">Age at Diagnosis</label><input class="field__input" id="fh-a" name="age_at_diagnosis" type="number" min="0" max="120"></div>
        <div class="field"><label class="field__label" for="fh-s">Living Status</label><input class="field__input" id="fh-s" name="living_status" value="Living"></div>
      `,
      validateFn: (v) => (!v.relationship?.trim() || !v.condition_name?.trim() ? 'Relationship and condition are required.' : ''),
      onSubmit: (v) => apiAction('/family-history', 'POST', { ...v, age_at_diagnosis: v.age_at_diagnosis ? Number(v.age_at_diagnosis) : null })
    });
    return;
  }

  if (sectionId === 'immunizations') {
    openValidatedFormModal({
      title: 'Add Immunization Record',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="im-v">Vaccine Name *</label><input class="field__input" id="im-v" name="vaccine_name" required></div>
        <div class="field"><label class="field__label" for="im-ds">Dose / Series</label><input class="field__input" id="im-ds" name="dose_number"></div>
        <div class="field"><label class="field__label" for="im-dt">Administered Date</label><input class="field__input" id="im-dt" name="administered_date" type="date"></div>
        <div class="field"><label class="field__label" for="im-nx">Next Due Date</label><input class="field__input" id="im-nx" name="next_due_date" type="date"></div>
        <div class="field field--full"><label class="field__label" for="im-pr">Provider / Facility</label><input class="field__input" id="im-pr" name="provider_facility"></div>
      `,
      validateFn: (v) => (!v.vaccine_name?.trim() ? 'Vaccine name is required.' : ''),
      onSubmit: (v) => apiAction('/immunizations', 'POST', v)
    });
    return;
  }

  if (sectionId === 'caregivers') {
    openValidatedFormModal({
      title: 'Authorize Caregiver Access',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="cg-n">Caregiver Name *</label><input class="field__input" id="cg-n" name="full_name" required></div>
        <div class="field"><label class="field__label" for="cg-r">Relationship *</label><input class="field__input" id="cg-r" name="relationship" required></div>
        <div class="field"><label class="field__label" for="cg-p">Phone *</label><input class="field__input" id="cg-p" name="phone" required></div>
        <div class="field"><label class="field__label" for="cg-sc">Permission Scope</label>
          <select class="field__select" id="cg-sc" name="permission_scope">
            <option value="view_summary">View Summary Only</option>
            <option value="upload_documents">Upload Documents + View</option>
            <option value="full_assist">Full Assist</option>
          </select>
        </div>
        <div class="field"><label class="field__label" for="cg-exp">Access Expiry (Days)</label><input class="field__input" id="cg-exp" name="expires_days" type="number" min="1" max="365" value="30"></div>
      `,
      validateFn: (v) => (!v.full_name?.trim() || !validatePhone(v.phone) ? 'Valid name and phone required.' : ''),
      onSubmit: (v) => apiAction('/caregivers', 'POST', { ...v, expires_days: Number(v.expires_days || 30) })
    });
    return;
  }

  if (sectionId === 'insurance') {
    openValidatedFormModal({
      title: 'Add Insurance Policy',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="in-p">Insurer Name *</label><input class="field__input" id="in-p" name="provider_name" required></div>
        <div class="field"><label class="field__label" for="in-pl">Plan Name</label><input class="field__input" id="in-pl" name="plan_name"></div>
        <div class="field"><label class="field__label" for="in-num">Masked Policy Number *</label><input class="field__input" id="in-num" name="masked_policy_number" placeholder="XXXX-****-1234" required></div>
        <div class="field"><label class="field__label" for="in-h">Policy Holder *</label><input class="field__input" id="in-h" name="policy_holder" required></div>
        <div class="field"><label class="field__label" for="in-vf">Valid Until</label><input class="field__input" id="in-vf" name="valid_until" type="date"></div>
        <div class="field"><label class="field__label" for="in-hl">Pre-Auth Helpline</label><input class="field__input" id="in-hl" name="emergency_helpline"></div>
      `,
      validateFn: (v) => (!v.provider_name?.trim() || !v.masked_policy_number?.trim() ? 'Provider and masked policy number are required.' : ''),
      onSubmit: (v) => apiAction('/insurance', 'POST', v)
    });
    return;
  }

  if (sectionId === 'appointments') {
    openValidatedFormModal({
      title: 'Schedule Appointment / Follow-up',
      fieldsHtml: `
        <div class="field field--full"><label class="field__label" for="ap-t">Appointment Reason / Title *</label><input class="field__input" id="ap-t" name="title" required></div>
        <div class="field"><label class="field__label" for="ap-m">Visit Mode</label>
          <select class="field__select" id="ap-m" name="visit_mode">
            <option value="In-Person">In-Person</option>
            <option value="Telehealth">Telehealth</option>
            <option value="Lab Visit">Lab Visit</option>
          </select>
        </div>
        <div class="field"><label class="field__label" for="ap-dt">Date &amp; Time *</label><input class="field__input" id="ap-dt" name="scheduled_at" type="datetime-local" required></div>
        <div class="field field--full"><label class="field__label" for="ap-loc">Location / Link</label><input class="field__input" id="ap-loc" name="location"></div>
      `,
      validateFn: (v) => (!v.title?.trim() || !v.scheduled_at ? 'Title and date/time are required.' : ''),
      onSubmit: (v) => apiAction('/appointments', 'POST', v)
    });
    return;
  }

  if (sectionId === 'medical_background') {
    const bg = profile.medical_background || {};
    openValidatedFormModal({
      title: 'Edit Medical Background',
      fieldsHtml: `
        <div class="field field--full"><label class="field__label" for="mb-sum">Baseline Summary Notes</label><textarea class="field__textarea" id="mb-sum" name="summary_notes" rows="3">${escapeHtml(bg.summary_notes || '')}</textarea></div>
        <div class="field"><label class="field__label" for="mb-tr">Blood Transfusion Preference</label><input class="field__input" id="mb-tr" name="blood_transfusion_pref" value="${escapeHtml(bg.blood_transfusion_pref || 'Standard medical care')}"></div>
        <div class="field"><label class="field__label" for="mb-or">Organ Donor Status</label><input class="field__input" id="mb-or" name="organ_donor_status" value="${escapeHtml(bg.organ_donor_status || 'Not specified')}"></div>
        <div class="field field--full"><label class="field__label" for="mb-hs">Prior Hospitalizations</label><textarea class="field__textarea" id="mb-hs" name="hospitalization_history" rows="2">${escapeHtml(bg.hospitalization_history || '')}</textarea></div>
      `,
      onSubmit: (v) => apiAction('/medical-background', 'PUT', v)
    });
    return;
  }

  if (sectionId === 'lifestyle') {
    const lf = profile.lifestyle || {};
    openValidatedFormModal({
      title: 'Edit Lifestyle & Social History',
      fieldsHtml: `
        <div class="field"><label class="field__label" for="lf-tb">Tobacco Use</label><input class="field__input" id="lf-tb" name="tobacco_use" value="${escapeHtml(lf.tobacco_use || 'Never')}"></div>
        <div class="field"><label class="field__label" for="lf-al">Alcohol Use</label><input class="field__input" id="lf-al" name="alcohol_use" value="${escapeHtml(lf.alcohol_use || 'None')}"></div>
        <div class="field"><label class="field__label" for="lf-pa">Physical Activity</label><input class="field__input" id="lf-pa" name="physical_activity" value="${escapeHtml(lf.physical_activity || 'Moderate')}"></div>
        <div class="field"><label class="field__label" for="lf-sl">Average Sleep (hours)</label><input class="field__input" id="lf-sl" name="sleep_hours_avg" type="number" step="0.5" min="0" max="24" value="${escapeHtml(lf.sleep_hours_avg ?? 7)}"></div>
        <div class="field field--full"><label class="field__label" for="lf-nt">Notes</label><textarea class="field__textarea" id="lf-nt" name="notes" rows="2">${escapeHtml(lf.notes || '')}</textarea></div>
      `,
      onSubmit: (v) => apiAction('/lifestyle', 'PUT', { ...v, sleep_hours_avg: v.sleep_hours_avg ? Number(v.sleep_hours_avg) : 7.0 })
    });
    return;
  }

  showToast(`Editor ready for ${sectionId}`);
}
