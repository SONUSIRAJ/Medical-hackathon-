import { escapeHtml, showToast } from '../utils/dom.js';
import { getInitials } from '../utils/format.js';
import { apiClient } from '../services/apiClient.js';
import { PROFILE_SECTIONS, PROFILE_TABS, computeClientCompletion } from '../services/profileSchemas.js';
import { renderProfileOverviewTab } from './profile/ProfileOverviewTab.js';
import { renderProfileTabSections } from './profile/ProfileSectionRenderer.js';
import { openProfileSectionEditor, openValidatedFormModal } from './profile/ProfileFormsModal.js';
import { closeModal, openModal } from '../components/Modal.js';

export function renderPatientProfilePage(state) {
  const profile = state.fullProfile;
  if (!profile) {
    return `
      <section class="surface-card">
        <div class="card-header">
          <h1 class="card-title">Loading Master Patient Profile...</h1>
        </div>
        <div class="skeleton" style="height:120px;margin-block-end:var(--space-3);"></div>
        <div class="skeleton" style="height:200px;"></div>
      </section>
    `;
  }

  if (profile.admin_only) {
    return `
      <section class="surface-card">
        <div class="card-header"><h1 class="card-title">Administrator Security &amp; Audit View</h1></div>
        <p class="card-subtitle">Administrators do not access raw patient clinical records without clinical authorization.</p>
      </section>
    `;
  }

  const id = profile.identity || {};
  const counts = profile.summary_counts || {};
  const comp = computeClientCompletion(profile);
  const activeTab = state.activeProfileTab || 'overview';
  const isClinician = state.role === 'clinician';

  return `
    ${
      isClinician && profile.clinician_profile
        ? `
      <section class="surface-card surface-card--sky" aria-label="Authenticated Clinician View">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:var(--space-3);flex-wrap:wrap;">
          <div>
            <span class="badge badge--clinician">Clinician Professional View</span>
            <strong style="margin-inline-start:8px;">${escapeHtml(profile.clinician_profile.full_name)}</strong>
            <span class="card-subtitle"> • ${escapeHtml(profile.clinician_profile.specialty)} (${escapeHtml(profile.clinician_profile.registration_number)})</span>
          </div>
          <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;">
            <button type="button" class="btn btn--teal btn--sm" id="clinician-verify-profile-btn">
              ${id.verification_status === 'clinician_verified' ? 'Profile Clinically Verified ✓' : 'Verify Patient Profile'}
            </button>
            <button type="button" class="btn btn--sm" id="clinician-missing-info-btn">Request Missing Info</button>
          </div>
        </div>
      </section>`
        : ''
    }

    <!-- Top Identity Section -->
    <section class="surface-card" aria-labelledby="master-profile-name">
      <div class="profile-hero">
        <div class="profile-identity-cluster">
          <div class="profile-avatar-lg" aria-hidden="true">${escapeHtml(getInitials(id.full_name))}</div>
          <div>
            <div style="display:flex;align-items:center;gap:var(--space-2);flex-wrap:wrap;">
              <h1 id="master-profile-name" style="font-size:var(--text-xl);font-weight:800;">${escapeHtml(id.full_name || state.patient.fullName)}</h1>
              <span class="badge badge--demo">${escapeHtml(profile.patient_id)}</span>
              <span class="badge badge--evidence">${escapeHtml(id.profile_status || 'active')}</span>
              <span class="badge ${id.verification_status === 'clinician_verified' ? 'badge--clinician' : 'badge--warning'}">
                ${escapeHtml(String(id.verification_status || 'unverified').replace('_', ' '))}
              </span>
            </div>
            <p class="card-subtitle" style="margin-block-start:4px;">
              Registered: ${escapeHtml((id.registered_at || '').slice(0, 10) || '—')} • Last Updated: ${escapeHtml((id.updated_at || '').slice(0, 10) || '—')} • Core Completion: <strong>${comp.percentage}%</strong>
            </p>
          </div>
        </div>

        <div style="display:flex;gap:var(--space-2);align-items:center;flex-wrap:wrap;">
          <button type="button" class="btn btn--primary btn--sm" id="hero-edit-profile-btn">Edit Profile</button>
          <div class="dropdown-wrap">
            <button type="button" class="btn btn--sm" id="hero-more-actions-btn" aria-expanded="false" aria-controls="hero-more-menu">More Actions ▾</button>
            <div class="dropdown-menu" id="hero-more-menu" hidden>
              <button type="button" class="dropdown-menu__item" data-hero-action="export-json">Export Permitted Data (JSON)</button>
              <button type="button" class="dropdown-menu__item" data-hero-action="download-pdf">Download Summary PDF</button>
              <button type="button" class="dropdown-menu__item" data-hero-action="print">Print Profile</button>
              <button type="button" class="dropdown-menu__item" data-hero-action="privacy">Manage Consents</button>
            </div>
          </div>
        </div>
      </div>

      <!-- 6 Summary Cards -->
      <div class="summary-grid-6" style="margin-block-start:var(--space-5);">
        <button type="button" class="surface-card surface-card--subtle is-interactive" style="padding:var(--space-3);text-align:start;" data-jump-profile-tab="medical" data-jump-section="conditions">
          <div class="card-subtitle">Conditions</div><strong style="font-size:var(--text-lg);">${counts.conditions ?? 0}</strong>
        </button>
        <button type="button" class="surface-card surface-card--subtle is-interactive" style="padding:var(--space-3);text-align:start;" data-jump-profile-tab="medical" data-jump-section="allergies">
          <div class="card-subtitle">Known Allergies</div><strong style="font-size:var(--text-lg);">${counts.allergies ?? 0}</strong>
        </button>
        <button type="button" class="surface-card surface-card--subtle is-interactive" style="padding:var(--space-3);text-align:start;" data-jump-profile-tab="medical" data-jump-section="medications">
          <div class="card-subtitle">Medications</div><strong style="font-size:var(--text-lg);">${counts.medications ?? 0}</strong>
        </button>
        <button type="button" class="surface-card surface-card--subtle is-interactive" style="padding:var(--space-3);text-align:start;" data-jump-profile-tab="documents">
          <div class="card-subtitle">Documents</div><strong style="font-size:var(--text-lg);">${counts.documents ?? 0}</strong>
        </button>
        <a href="#/early-risk" class="surface-card surface-card--subtle is-interactive" style="padding:var(--space-3);">
          <div class="card-subtitle">Pending Reviews</div><strong style="font-size:var(--text-lg);">${counts.pending_reviews ?? 0}</strong>
        </a>
        <button type="button" class="surface-card surface-card--subtle is-interactive" style="padding:var(--space-3);text-align:start;" data-jump-profile-tab="care-team" data-jump-section="appointments">
          <div class="card-subtitle">Follow-ups</div><strong style="font-size:var(--text-lg);">${counts.upcoming_followups ?? 0}</strong>
        </button>
      </div>
    </section>

    <!-- 8-Tab Navigation + 20-Section Quick Jump -->
    <section class="surface-card" style="padding:var(--space-4);">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:var(--space-3);flex-wrap:wrap;">
        <div class="tab-bar" role="tablist" aria-label="Patient profile sections" style="border-block-end:0;padding-block-end:0;">
          ${PROFILE_TABS.map((t) => `<button type="button" role="tab" aria-selected="${t.id === activeTab}" class="tab-btn ${t.id === activeTab ? 'is-active' : ''}" data-profile-tab="${t.id}">${escapeHtml(t.label)}</button>`).join('')}
        </div>
        <div style="min-inline-size:220px;">
          <label for="section-quick-jump" class="sr-only">Jump to any of 20 profile sections</label>
          <select id="section-quick-jump" class="field__select">
            <option value="">Jump to section (1–20)...</option>
            ${PROFILE_SECTIONS.map((s) => `<option value="${s.tab}:${s.id}">${s.num}. ${escapeHtml(s.title)}</option>`).join('')}
          </select>
        </div>
      </div>
    </section>

    <div id="profile-tab-body" style="display:flex;flex-direction:column;gap:var(--space-5);">
      ${activeTab === 'overview' ? renderProfileOverviewTab(profile, state) : renderProfileTabSections(activeTab, profile, state)}
    </div>
  `;
}

export function bindPatientProfilePage(root, store) {
  const profile = store.getState().fullProfile;
  if (!profile || profile.admin_only) return;

  const runProfileApi = async (path, method = 'POST', payload = null) => {
    const updated = await apiClient.profileAction(path, method, payload);
    store.setFullProfile(updated);
    showToast('Profile record saved.');
  };

  // Tabs & Quick Jump
  root.querySelectorAll('[data-profile-tab]').forEach((btn) => {
    btn.addEventListener('click', () => store.setProfileTab(btn.getAttribute('data-profile-tab')));
  });

  root.querySelectorAll('[data-jump-profile-tab]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const tab = btn.getAttribute('data-jump-profile-tab');
      const sec = btn.getAttribute('data-jump-section');
      store.setProfileTab(tab);
      if (sec) {
        setTimeout(() => document.getElementById(`sec-${sec}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60);
      }
    });
  });

  root.querySelector('#section-quick-jump')?.addEventListener('change', (e) => {
    const val = e.target.value;
    if (!val) return;
    const [tab, sec] = val.split(':');
    store.setProfileTab(tab);
    setTimeout(() => document.getElementById(`sec-${sec}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60);
  });

  // Hero Edit & More Actions
  root.querySelector('#hero-edit-profile-btn')?.addEventListener('click', () => {
    openProfileSectionEditor('identity', profile, runProfileApi);
  });

  const moreBtn = root.querySelector('#hero-more-actions-btn');
  const moreMenu = root.querySelector('#hero-more-menu');
  moreBtn?.addEventListener('click', () => {
    const next = !moreMenu.hidden;
    moreMenu.hidden = next;
    moreBtn.setAttribute('aria-expanded', String(!next));
  });

  root.querySelectorAll('[data-hero-action]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      if (moreMenu) moreMenu.hidden = true;
      const act = btn.getAttribute('data-hero-action');
      if (act === 'print') window.print();
      else if (act === 'privacy') store.setProfileTab('privacy');
      else if (act === 'download-pdf') {
        const blob = await apiClient.downloadSummaryPdf();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `SUB_ROSA_Profile_${profile.patient_id}.pdf`;
        a.click();
        URL.revokeObjectURL(url);
      } else if (act === 'export-json') {
        const data = await apiClient.exportProfile();
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `SUB_ROSA_Export_${profile.patient_id}.json`;
        a.click();
        URL.revokeObjectURL(url);
        showToast('Permitted profile export downloaded.');
      }
    });
  });

  // Section Add / Edit / Archive / Verify
  root.querySelectorAll('[data-edit-sec], [data-add-sec]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const sec = btn.getAttribute('data-edit-sec') || btn.getAttribute('data-add-sec');
      openProfileSectionEditor(sec, profile, runProfileApi);
    });
  });

  root.querySelectorAll('[data-edit-item]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const sec = btn.getAttribute('data-edit-item');
      const id = btn.getAttribute('data-item-id');
      const list = profile[sec] || [];
      const item = list.find((x) => x.id === id) || null;
      openProfileSectionEditor(sec, profile, runProfileApi, item);
    });
  });

  root.querySelectorAll('[data-archive-path]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const path = btn.getAttribute('data-archive-path');
      const label = btn.getAttribute('data-archive-label');
      openModal({
        title: 'Confirm Archive / Revoke',
        bodyHtml: `<p>Are you sure you want to archive or revoke <strong>${escapeHtml(label)}</strong>?</p>`,
        footerHtml: `
          <button type="button" class="btn" data-modal-close autofocus>Cancel</button>
          <button type="button" class="btn btn--danger" id="confirm-archive-btn">Confirm</button>
        `
      });
      document.getElementById('confirm-archive-btn')?.addEventListener('click', async () => {
        await runProfileApi(path, 'DELETE');
        closeModal();
      });
    });
  });

  // Filter conditions table
  root.querySelector('#cond-search-input')?.addEventListener('input', (e) => {
    const q = e.target.value.trim().toLowerCase();
    root.querySelectorAll('#conditions-table tbody tr').forEach((tr) => {
      tr.hidden = !tr.getAttribute('data-search-row').includes(q);
    });
  });

  // Consents
  root.querySelectorAll('[data-toggle-consent]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const id = btn.getAttribute('data-toggle-consent');
      const granted = btn.getAttribute('data-consent-next') === 'true';
      await runProfileApi(`/consents/${encodeURIComponent(id)}`, 'PATCH', { granted, expires_days: 180 });
    });
  });

  // Preferences, 2FA, Sessions
  root.querySelector('#profile-prefs-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    await runProfileApi('/preferences', 'PUT', {
      preferred_language: String(fd.get('preferred_language') || 'en'),
      communication_channel: String(fd.get('communication_channel') || 'in_app'),
      compact_density: Boolean(fd.get('compact_density')),
      high_contrast: Boolean(fd.get('high_contrast')),
      font_scale: 'standard',
      notify_documents: true,
      notify_reviews: true,
      notify_followups: true
    });
  });

  root.querySelector('#toggle-2fa-btn')?.addEventListener('click', async (e) => {
    const enabled = e.currentTarget.getAttribute('data-next-2fa') === 'true';
    await runProfileApi('/account/two-factor', 'POST', { enabled, method: enabled ? 'authenticator_app' : 'none' });
  });

  root.querySelectorAll('[data-revoke-sess]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      await runProfileApi(`/sessions/${encodeURIComponent(btn.getAttribute('data-revoke-sess'))}/revoke`, 'POST');
    });
  });

  // Clinician-Only Actions
  root.querySelector('#clinician-verify-profile-btn')?.addEventListener('click', async () => {
    const next = profile.identity?.verification_status !== 'clinician_verified';
    await runProfileApi('/clinician/verify', 'POST', { table: 'patient_profiles', record_id: profile.patient_id, verified: next, note: 'Profile identity & summary verified.' });
  });

  root.querySelectorAll('[data-verify-table]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      await runProfileApi('/clinician/verify', 'POST', {
        table: btn.getAttribute('data-verify-table'),
        record_id: btn.getAttribute('data-verify-id'),
        verified: btn.getAttribute('data-verify-next') === 'true',
        note: 'Clinician reviewed'
      });
    });
  });

  root.querySelector('#clinician-missing-info-btn')?.addEventListener('click', () => {
    openValidatedFormModal({
      title: 'Request Missing Patient Information',
      fieldsHtml: `
        <div class="field field--full"><label class="field__label" for="mi-sec">Profile Section *</label><input class="field__input" id="mi-sec" name="section" value="Medical Documents" required></div>
        <div class="field field--full"><label class="field__label" for="mi-msg">Message to Patient *</label><textarea class="field__textarea" id="mi-msg" name="message" rows="3" required>Please upload prior baseline lab reports for comparison.</textarea></div>
      `,
      onSubmit: async (v) => {
        await apiClient.profileAction('/clinician/request-missing-info', 'POST', v);
        showToast('Missing-information request sent to patient notifications.');
      }
    });
  });
}
