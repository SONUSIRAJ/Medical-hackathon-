import { escapeHtml } from '../utils/dom.js';

export function openModal({ title, bodyHtml, footerHtml = '' }) {
  const dialog = document.getElementById('app-modal');
  const container = document.getElementById('app-modal-content');
  if (!dialog || !container) return;

  container.innerHTML = `
    <div class="card-header" style="margin-block-end:0;">
      <h1 id="app-modal-title" class="card-title" style="font-size:var(--text-lg);">${escapeHtml(title)}</h1>
      <button type="button" class="btn btn--sm" data-modal-close autofocus aria-label="Close dialog">Close</button>
    </div>
    <div class="app-modal__body">${bodyHtml}</div>
    ${footerHtml ? `<div style="display:flex;justify-content:flex-end;gap:var(--space-2);">${footerHtml}</div>` : ''}
  `;

  container.querySelectorAll('[data-modal-close]').forEach((btn) => {
    btn.addEventListener('click', () => dialog.close());
  });

  if (!dialog.open) {
    dialog.showModal();
  }
}

export function closeModal() {
  const dialog = document.getElementById('app-modal');
  if (dialog?.open) dialog.close();
}
