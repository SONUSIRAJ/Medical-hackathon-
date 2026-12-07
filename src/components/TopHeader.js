import { escapeHtml, icon } from '../utils/dom.js';
import { getInitials } from '../utils/format.js';

export function renderTopHeader(state, meta, onOpenMobileMenu) {
  const topbar = document.getElementById('topbar');
  if (!topbar) return;

  const unreadCount = state.notifications.filter((n) => !n.read).length;
  const activeUser = state.role === 'clinician' ? state.clinicianUser : state.patient;

  const cta =
    state.role === 'clinician'
      ? { label: 'Open Clinical Review', route: 'clinical-review', icon: 'clinical' }
      : { label: 'Upload Report', route: 'documents', icon: 'upload' };

  topbar.innerHTML = `
    <div class="topbar__left">
      <button type="button" class="mobile-menu-btn" id="mobile-menu-open" aria-label="Open navigation menu" aria-controls="mobile-drawer">
        ${icon('menu', 'nav-link__icon')}
      </button>
      <div>
        <nav class="breadcrumbs" aria-label="Breadcrumb">
          <span>SUB ROSA</span>
          <span aria-hidden="true">/</span>
          <span>${escapeHtml(meta.section)}</span>
          <span aria-hidden="true">/</span>
          <span>${escapeHtml(meta.title)}</span>
        </nav>
        <div class="topbar__title">${escapeHtml(meta.title)}</div>
      </div>
    </div>

    <div class="topbar__right">
      <div class="global-search">
        ${icon('search', 'global-search__icon')}
        <label for="global-search-input" class="sr-only">Search records, documents, and pages</label>
        <input id="global-search-input" class="global-search__input" type="search" placeholder="Search docs, symptoms, pages..." autocomplete="off">
        <div id="global-search-results" class="search-dropdown" hidden></div>
      </div>

      <a href="#/notifications" class="icon-btn" aria-label="Notifications (${unreadCount} unread)">
        ${icon('bell', 'nav-link__icon')}
        ${unreadCount > 0 ? '<span class="icon-btn__dot" aria-hidden="true"></span>' : ''}
      </a>

      <a href="#/${cta.route}" class="btn btn--primary btn--sm">
        ${icon(cta.icon, 'nav-link__icon')}
        <span class="topbar__cta-label">${escapeHtml(cta.label)}</span>
      </a>

      <a href="#/profile" class="user-avatar" title="${escapeHtml(activeUser.fullName)}" aria-label="Open profile">
        ${escapeHtml(getInitials(activeUser.fullName))}
      </a>
    </div>
  `;

  topbar.querySelector('#mobile-menu-open')?.addEventListener('click', onOpenMobileMenu);

  const searchInput = topbar.querySelector('#global-search-input');
  const resultsBox = topbar.querySelector('#global-search-results');
  if (searchInput && resultsBox) {
    const runSearch = () => {
      const q = searchInput.value.trim().toLowerCase();
      if (!q) {
        resultsBox.hidden = true;
        resultsBox.innerHTML = '';
        return;
      }
      const matches = [];
      state.documents.forEach((doc) => {
        if (doc.name.toLowerCase().includes(q) || doc.category.toLowerCase().includes(q)) {
          matches.push({ title: doc.name, meta: `Document • ${doc.category}`, route: 'documents' });
        }
      });
      state.symptomsAndHistory.forEach((sym) => {
        if (sym.title.toLowerCase().includes(q)) {
          matches.push({ title: sym.title, meta: 'Symptom / History', route: 'symptoms' });
        }
      });
      state.prescriptions.forEach((rx) => {
        if (rx.medication.toLowerCase().includes(q)) {
          matches.push({ title: rx.medication, meta: 'Prescription', route: 'prescriptions' });
        }
      });
      if (matches.length === 0) {
        resultsBox.innerHTML = `<div class="card-subtitle" style="padding:var(--space-2);">No matching demo records for "${escapeHtml(q)}".</div>`;
      } else {
        resultsBox.innerHTML = matches
          .slice(0, 6)
          .map(
            (m) => `
            <button type="button" class="search-dropdown__item" data-jump-route="${m.route}">
              <span style="font-size:var(--text-sm);font-weight:600;color:var(--color-navy-900);">${escapeHtml(m.title)}</span>
              <span class="badge badge--demo">${escapeHtml(m.meta)}</span>
            </button>`
          )
          .join('');
      }
      resultsBox.hidden = false;
      resultsBox.querySelectorAll('[data-jump-route]').forEach((btn) => {
        btn.addEventListener('click', () => {
          window.location.hash = `#/${btn.getAttribute('data-jump-route')}`;
          resultsBox.hidden = true;
          searchInput.value = '';
        });
      });
    };

    searchInput.addEventListener('input', runSearch);
    document.addEventListener(
      'click',
      (e) => {
        if (!topbar.contains(e.target)) resultsBox.hidden = true;
      },
      { once: false }
    );
  }
}
