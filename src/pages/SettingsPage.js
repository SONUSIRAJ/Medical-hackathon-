import { showToast } from '../utils/dom.js';

export function renderSettingsPage(state) {
  return `
    <section class="surface-card">
      <div class="card-header">
        <div>
          <h1 class="card-title" style="font-size:var(--text-xl);">Workspace Settings &amp; Controls</h1>
          <p class="card-subtitle">Manage display density, role simulation mode, language, and local demo storage.</p>
        </div>
      </div>

      <div class="grid-2">
        <div class="surface-card surface-card--subtle">
          <h2 class="card-title">Information Density</h2>
          <p class="card-subtitle" style="margin-block-end:var(--space-3);">Switch between spacious cards or compact clinical density.</p>
          <label style="display:flex;align-items:center;gap:var(--space-2);cursor:pointer;">
            <input type="checkbox" id="setting-compact" ${state.compactDensity ? 'checked' : ''}>
            <span style="font-size:var(--text-sm);font-weight:600;">Enable Compact Workspace Density</span>
          </label>
        </div>

        <div class="surface-card surface-card--subtle">
          <h2 class="card-title">Demo Role Simulation</h2>
          <p class="card-subtitle" style="margin-block-end:var(--space-3);">Controls whether Clinician-only navigation and sign-off tools are visible.</p>
          <div style="display:flex;gap:var(--space-2);">
            <button type="button" class="btn btn--sm ${state.role === 'patient' ? 'btn--primary' : ''}" data-setting-role="patient">Patient View</button>
            <button type="button" class="btn btn--sm ${state.role === 'clinician' ? 'btn--primary' : ''}" data-setting-role="clinician">Clinician View</button>
          </div>
        </div>

        <div class="surface-card surface-card--subtle">
          <h2 class="card-title">Preferred Display Language</h2>
          <p class="card-subtitle" style="margin-block-end:var(--space-3);">Applies to Prescription Summary and Multilingual Assistant.</p>
          <select id="setting-lang" class="field__select">
            <option value="en" ${state.preferredLanguage === 'en' ? 'selected' : ''}>English</option>
            <option value="hi" ${state.preferredLanguage === 'hi' ? 'selected' : ''}>Hindi (हिन्दी)</option>
            <option value="te" ${state.preferredLanguage === 'te' ? 'selected' : ''}>Telugu (తెలుగు)</option>
          </select>
        </div>

        <div class="surface-card surface-card--subtle">
          <h2 class="card-title">Reset Local Demo Storage</h2>
          <p class="card-subtitle" style="margin-block-end:var(--space-3);">Restore initial synthetic SUB ROSA hackathon demo records.</p>
          <button type="button" class="btn btn--danger btn--sm" id="setting-reset-btn">Restore Default Demo Data</button>
        </div>
      </div>
    </section>
  `;
}

export function bindSettingsPage(root, store) {
  root.querySelector('#setting-compact')?.addEventListener('change', (e) => {
    store.setDensity(e.target.checked);
    showToast(e.target.checked ? 'Compact density enabled.' : 'Standard density enabled.');
  });

  root.querySelectorAll('[data-setting-role]').forEach((btn) => {
    btn.addEventListener('click', () => {
      store.setRole(btn.getAttribute('data-setting-role'));
      showToast(`Switched to ${btn.getAttribute('data-setting-role')} view.`);
    });
  });

  root.querySelector('#setting-lang')?.addEventListener('change', (e) => {
    store.setLanguage(e.target.value);
    showToast('Preferred language updated.');
  });

  root.querySelector('#setting-reset-btn')?.addEventListener('click', () => {
    store.resetDemo();
    showToast('Demo workspace restored to initial synthetic state.');
  });
}
