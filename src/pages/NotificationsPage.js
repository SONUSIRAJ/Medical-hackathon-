import { escapeHtml, showToast } from '../utils/dom.js';

export function renderNotificationsPage(state) {
  const unread = state.notifications.filter((n) => !n.read).length;

  return `
    <section class="surface-card">
      <div class="card-header">
        <div>
          <h1 class="card-title" style="font-size:var(--text-xl);">Workspace Notifications</h1>
          <p class="card-subtitle">${unread} unread alert(s) across documents, reviews, and follow-ups.</p>
        </div>
        ${unread > 0 ? '<button type="button" class="btn btn--sm" id="mark-all-read-btn">Mark All Read</button>' : ''}
      </div>

      ${
        state.notifications.length === 0
          ? '<div class="empty-state"><h2 class="card-title">All caught up</h2><p class="card-subtitle">No notifications at this moment.</p></div>'
          : `<div style="display:flex;flex-direction:column;gap:var(--space-3);">
              ${state.notifications
                .map(
                  (n) => `
                <article class="surface-card ${n.read ? 'surface-card--subtle' : 'surface-card--sky'}" style="padding:var(--space-4);display:flex;justify-content:space-between;align-items:center;gap:var(--space-3);flex-wrap:wrap;">
                  <div>
                    <div style="display:flex;gap:var(--space-2);align-items:center;">
                      <span class="badge badge--demo">${escapeHtml(n.category)}</span>
                      ${!n.read ? '<span class="badge badge--warning">Unread</span>' : ''}
                      <span style="font-size:var(--text-xs);color:var(--color-text-muted);">${escapeHtml(n.time)}</span>
                    </div>
                    <h2 class="card-title" style="font-size:var(--text-base);margin-block-start:4px;">${escapeHtml(n.title)}</h2>
                    <p class="card-subtitle">${escapeHtml(n.body)}</p>
                  </div>
                  <div style="display:flex;gap:var(--space-2);">
                    <a href="#/${escapeHtml(n.targetRoute)}" class="btn btn--sm">Open</a>
                    ${!n.read ? `<button type="button" class="btn btn--sm" data-read-notif="${escapeHtml(n.id)}">Mark Read</button>` : ''}
                  </div>
                </article>`
                )
                .join('')}
            </div>`
      }
    </section>
  `;
}

export function bindNotificationsPage(root, store) {
  root.querySelector('#mark-all-read-btn')?.addEventListener('click', () => {
    store.markAllNotificationsRead();
    showToast('All notifications marked read.');
  });

  root.querySelectorAll('[data-read-notif]').forEach((btn) => {
    btn.addEventListener('click', () => {
      store.markNotificationRead(btn.getAttribute('data-read-notif'));
    });
  });
}
