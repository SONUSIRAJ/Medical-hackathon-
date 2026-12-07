import { escapeHtml, icon, showToast } from '../utils/dom.js';
import { getInitials } from '../utils/format.js';
import { openModal, closeModal } from './Modal.js';
import { apiClient } from '../services/apiClient.js';

export const NAV_GROUPS = [
  {
    id: 'main',
    label: 'Main Navigation',
    items: [
      { route: 'overview', label: 'Overview', icon: 'overview' },
      { route: 'profile', label: 'Patient Profile', icon: 'user' },
      { route: 'records', label: 'Health Records', icon: 'records' },
      { route: 'documents', label: 'Medical Documents', icon: 'documents' },
      { route: 'symptoms', label: 'Symptoms & History', icon: 'symptoms' },
      { route: 'early-risk', label: 'Early Risk Review', icon: 'risk' },
      { route: 'clinical-review', label: 'Clinical Review', icon: 'clinical', roleRequired: 'clinician' },
      { route: 'heart-rate', label: 'Heart Rate Monitoring', icon: 'heart' },
      { route: 'rppg-scanner', label: 'Touchless HR (Pulse Studio)', icon: 'heart' }
    ]
  },
  {
    id: 'tools',
    label: 'Healthcare Tools',
    items: [
      { route: 'prescription-scanner', label: 'Prescription Scanner', icon: 'rx' },
      { route: 'prescriptions', label: 'Prescription Summary', icon: 'rx' },
      { route: 'lab-reports', label: 'Lab Reports', icon: 'documents' },
      { route: 'reports', label: 'Medical Reports', icon: 'report' },
      { route: 'assistant', label: 'AI Assistant', icon: 'assistant' },
      { route: 'follow-up', label: 'Follow-up', icon: 'followup' }
    ]
  },
  {
    id: 'system',
    label: 'System',
    items: [
      { route: 'notifications', label: 'Notifications', icon: 'bell', hasUnreadBadge: true },
      { route: 'settings', label: 'Settings', icon: 'settings' },
      { route: 'help', label: 'Help & Support', icon: 'help' }
    ]
  }
];

export function renderSidebarMarkup(state, activeRoute, { isMobile = false } = {}) {
  const unreadCount = state.notifications.filter((n) => !n.read).length;
  const activeProfile = state.role === 'clinician' ? state.clinicianUser : state.patient;
  const roleLabel = state.role === 'clinician' ? 'Clinician View' : 'Patient View';

  const groupsHtml = NAV_GROUPS.map((group) => {
    const visibleItems = group.items.filter(
      (item) => !item.roleRequired || item.roleRequired === state.role
    );
    const itemsHtml = visibleItems
      .map((item) => {
        const isActive = item.route === activeRoute;
        const badgeHtml =
          item.hasUnreadBadge && unreadCount > 0
            ? `<span class="nav-link__badge" aria-label="${unreadCount} unread">${unreadCount}</span>`
            : '';
        return `
          <li class="nav-item">
            <a href="#/${item.route}"
               class="nav-link ${isActive ? 'is-active' : ''}"
               data-route="${item.route}"
               ${isActive ? 'aria-current="page"' : ''}
               title="${escapeHtml(item.label)}">
              ${icon(item.icon)}
              <span class="nav-link__label">${escapeHtml(item.label)}</span>
              ${badgeHtml}
            </a>
          </li>
        `;
      })
      .join('');

    return `
      <section class="nav-group" aria-label="${escapeHtml(group.label)}">
        <div class="nav-group__label">${escapeHtml(group.label)}</div>
        <ul class="nav-group__list">${itemsHtml}</ul>
      </section>
    `;
  }).join('');

  return `
    <div class="sidebar__brand">
      <div class="brand-lockup">
        <div class="brand-mark" aria-hidden="true">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
            <path d="M3 12h4l3-6 4 12 3-6h4" stroke="#2DD4BF" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
        </div>
        <div class="brand-text">
          <div class="brand-title">SUB ROSA</div>
          <div class="brand-subtitle">Healthcare Innovation Platform</div>
        </div>
      </div>
      ${
        isMobile
          ? `<button type="button" class="sidebar__collapse-btn" data-mobile-close aria-label="Close navigation menu" autofocus>${icon('collapse', 'nav-link__icon')}</button>`
          : `<button type="button" class="sidebar__collapse-btn" id="sidebar-collapse-btn" aria-label="${state.sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}" aria-expanded="${!state.sidebarCollapsed}" title="${state.sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}">${icon(state.sidebarCollapsed ? 'expand' : 'collapse', 'nav-link__icon')}</button>`
      }
    </div>

    <div class="sidebar__scroll">
      ${groupsHtml}
    </div>

    <div class="sidebar__footer">
      <div class="role-switch" role="group" aria-label="Workspace role view">
        <button type="button" class="role-switch__btn ${state.role === 'patient' ? 'is-active' : ''}" data-set-role="patient">Patient</button>
        <button type="button" class="role-switch__btn ${state.role === 'clinician' ? 'is-active' : ''}" data-set-role="clinician">Clinician</button>
      </div>

      <div class="user-card">
        <div class="user-avatar" aria-hidden="true">${escapeHtml(getInitials(state.authUser?.full_name || activeProfile.fullName))}</div>
        <div class="user-meta">
          <div class="user-name">${escapeHtml(state.authUser?.full_name || activeProfile.fullName)}</div>
          <div class="user-role">${escapeHtml(roleLabel)} • ${state.backendOnline ? 'API Connected' : 'Local Demo'}</div>
        </div>
      </div>

      <div class="user-actions">
        <button type="button" class="btn btn--sm" style="flex:1;" data-open-auth>${state.authUser ? 'Session' : 'Sign In'}</button>
        <button type="button" class="btn btn--sm" data-account-info>Account</button>
        <button type="button" class="btn btn--sm" data-demo-logout>Reset</button>
      </div>
    </div>
  `;
}

export function bindSidebarEvents(rootEl, store, onNavigate) {
  const collapseBtn = rootEl.querySelector('#sidebar-collapse-btn');
  if (collapseBtn) {
    collapseBtn.addEventListener('click', () => store.toggleSidebarCollapse());
  }

  rootEl.querySelectorAll('[data-set-role]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const nextRole = btn.getAttribute('data-set-role');
      store.setRole(nextRole);
      if (nextRole === 'patient' && window.location.hash === '#/clinical-review') {
        window.location.hash = '#/overview';
      }
    });
  });

  rootEl.querySelectorAll('[data-route]').forEach((link) => {
    link.addEventListener('click', () => {
      if (onNavigate) onNavigate();
    });
  });

  rootEl.querySelector('[data-open-auth]')?.addEventListener('click', () => {
    const s = store.getState();
    openModal({
      title: s.authUser ? 'Active Session & Authentication' : 'Sign In or Register (Patient / Clinician)',
      bodyHtml: s.authUser
        ? `
          <p class="card-subtitle">Signed in as <strong>${escapeHtml(s.authUser.full_name)}</strong> (${escapeHtml(s.authUser.role)}).</p>
          <p style="font-size:var(--text-sm);margin-block-start:var(--space-2);">Email: ${escapeHtml(s.authUser.email)}</p>
          <div style="margin-block-start:var(--space-4);display:flex;gap:var(--space-2);">
            <button type="button" class="btn btn--danger btn--sm" id="auth-signout-btn">Sign Out</button>
          </div>
        `
        : `
          <div class="tab-bar" style="margin-block-end:var(--space-3);">
            <button type="button" class="tab-btn is-active" data-auth-tab="login">Sign In</button>
            <button type="button" class="tab-btn" data-auth-tab="register">Register Patient / Clinician</button>
          </div>
          <form id="auth-login-form" class="form-grid">
            <div class="field field--full">
              <label class="field__label" for="auth-login-email">Email</label>
              <input class="field__input" id="auth-login-email" name="email" type="email" value="demo.patient@subrosa.example" required>
            </div>
            <div class="field field--full">
              <label class="field__label" for="auth-login-pass">Password</label>
              <input class="field__input" id="auth-login-pass" name="password" type="password" value="demo123" required>
            </div>
            <div class="field field--full" style="font-size:var(--text-xs);color:var(--color-text-muted);">
              Demo accounts: <code>demo.patient@subrosa.example</code> or <code>dr.rao@subrosa.example</code> (password: <code>demo123</code>).
            </div>
            <div class="field field--full">
              <button type="submit" class="btn btn--primary">Sign In</button>
            </div>
          </form>
          <form id="auth-register-form" class="form-grid" hidden>
            <div class="field field--full">
              <label class="field__label" for="auth-reg-name">Full Name</label>
              <input class="field__input" id="auth-reg-name" name="full_name" required>
            </div>
            <div class="field">
              <label class="field__label" for="auth-reg-email">Email</label>
              <input class="field__input" id="auth-reg-email" name="email" type="email" required>
            </div>
            <div class="field">
              <label class="field__label" for="auth-reg-role">Role</label>
              <select class="field__select" id="auth-reg-role" name="role">
                <option value="patient">Patient</option>
                <option value="clinician">Clinician</option>
              </select>
            </div>
            <div class="field field--full">
              <label class="field__label" for="auth-reg-pass">Password (min 6 chars)</label>
              <input class="field__input" id="auth-reg-pass" name="password" type="password" minlength="6" required>
            </div>
            <label class="field--full" style="display:flex;gap:8px;align-items:flex-start;font-size:var(--text-xs);">
              <input type="checkbox" name="consent" required checked>
              <span>I understand SUB ROSA is a non-diagnostic prototype and does not replace qualified clinical care.</span>
            </label>
            <div class="field field--full">
              <button type="submit" class="btn btn--teal">Create Account</button>
            </div>
          </form>
        `
    });

    document.getElementById('auth-signout-btn')?.addEventListener('click', () => {
      store.logoutSession();
      closeModal();
      showToast('Signed out of session.');
    });

    const loginForm = document.getElementById('auth-login-form');
    const regForm = document.getElementById('auth-register-form');
    document.querySelectorAll('[data-auth-tab]').forEach((t) => {
      t.addEventListener('click', () => {
        const mode = t.getAttribute('data-auth-tab');
        document.querySelectorAll('[data-auth-tab]').forEach((b) => b.classList.toggle('is-active', b === t));
        if (loginForm) loginForm.hidden = mode !== 'login';
        if (regForm) regForm.hidden = mode !== 'register';
      });
    });

    loginForm?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const fd = new FormData(loginForm);
      const email = String(fd.get('email') || '').trim();
      const password = String(fd.get('password') || '');
      try {
        if (store.getState().backendOnline) {
          const res = await apiClient.login({ email, password });
          store.setAuthSession({ user: res.user, token: res.access_token });
        } else {
          const role = email.includes('dr.') ? 'clinician' : 'patient';
          store.setAuthSession({
            user: { id: 'LOCAL-DEMO', full_name: role === 'clinician' ? 'Dr. Kavita Rao (Demo)' : 'Aarav Sharma (Demo)', email, role },
            token: 'local-demo-token'
          });
        }
        closeModal();
        showToast(`Signed in as ${email}`);
      } catch (err) {
        showToast(err.message);
      }
    });

    regForm?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const fd = new FormData(regForm);
      const payload = {
        full_name: String(fd.get('full_name') || '').trim(),
        email: String(fd.get('email') || '').trim(),
        password: String(fd.get('password') || ''),
        role: String(fd.get('role') || 'patient'),
        consent_acknowledged: Boolean(fd.get('consent'))
      };
      try {
        if (store.getState().backendOnline) {
          const res = await apiClient.register(payload);
          store.setAuthSession({ user: res.user, token: res.access_token });
        } else {
          store.setAuthSession({
            user: { id: `LOCAL-${Date.now()}`, full_name: payload.full_name, email: payload.email, role: payload.role },
            token: 'local-demo-token'
          });
        }
        closeModal();
        showToast(`Registered & signed in (${payload.role}).`);
      } catch (err) {
        showToast(err.message);
      }
    });
  });

  rootEl.querySelector('[data-account-info]')?.addEventListener('click', () => {
    const s = store.getState();
    const user = s.role === 'clinician' ? s.clinicianUser : s.patient;
    openModal({
      title: 'Workspace Account Information (Demo)',
      bodyHtml: `
        <p class="card-subtitle">Active session uses local browser demo storage with role-based view separation.</p>
        <div class="surface-card surface-card--subtle" style="margin-block-start:var(--space-3);">
          <p><strong>Name:</strong> ${escapeHtml(user.fullName)}</p>
          <p><strong>ID:</strong> ${escapeHtml(user.id)}</p>
          <p><strong>Email:</strong> ${escapeHtml(user.email)}</p>
          <p><strong>Active Role:</strong> ${escapeHtml(s.role === 'clinician' ? 'Clinician (Review Access)' : 'Patient (Self-Service Access)')}</p>
        </div>
      `
    });
  });

  rootEl.querySelector('[data-demo-logout]')?.addEventListener('click', () => {
    openModal({
      title: 'Reset Demo Workspace?',
      bodyHtml: '<p>This clears local edits in this browser and restores the original synthetic SUB ROSA demo dataset.</p>',
      footerHtml: `
        <button type="button" class="btn" data-modal-close>Cancel</button>
        <button type="button" class="btn btn--danger" id="confirm-demo-reset">Reset Demo Data</button>
      `
    });
    document.getElementById('confirm-demo-reset')?.addEventListener('click', () => {
      store.resetDemo();
      document.getElementById('app-modal')?.close();
      window.location.hash = '#/overview';
    });
  });
}
