export function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function showToast(message) {
  const region = document.getElementById('toast-region');
  if (!region) return;
  const toast = document.createElement('div');
  toast.className = 'toast';
  toast.innerHTML = `<span>${escapeHtml(message)}</span>`;
  region.appendChild(toast);
  setTimeout(() => {
    toast.remove();
  }, 3200);
}

const ICONS = {
  overview: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 20c1.5-4 5-6 8-6s6.5 2 8 6"/>',
  records: '<path d="M4 6h16M4 12h16M4 18h10"/><circle cx="19" cy="18" r="2"/>',
  documents: '<path d="M14 2H7a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7z"/><path d="M14 2v5h5"/>',
  symptoms: '<path d="M9 12h6M12 9v6"/><rect x="3" y="4" width="18" height="16" rx="2"/>',
  risk: '<path d="M12 3 3 19h18L12 3z"/><path d="M12 9v4M12 16h.01"/>',
  clinical: '<path d="M9 11l3 3 8-8"/><path d="M20 12v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9"/>',
  heart: '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
  rx: '<path d="M6 4h8a4 4 0 0 1 0 8H6z"/><path d="M6 12v8M12 12l6 8M18 12l-6 8"/>',
  report: '<path d="M7 3h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M9 8h6M9 12h6M9 16h4"/>',
  assistant: '<path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z"/>',
  followup: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>',
  bell: '<path d="M18 8a6 6 0 1 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.79 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 0 1 4.8.8c0 1.7-2.3 2-2.3 3.2M12 17h.01"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
  collapse: '<path d="M15 18l-6-6 6-6"/>',
  expand: '<path d="M9 18l6-6-6-6"/>',
  upload: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
  shield: '<path d="M12 2 4 5v6c0 5.5 3.4 10 8 11 4.6-1 8-5.5 8-11V5l-8-3z"/>'
};

export function icon(name, className = 'nav-link__icon') {
  const path = ICONS[name] || ICONS.overview;
  return `<svg class="${escapeHtml(className)}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;
}

/**
 * Renders a clean responsive SVG sparkline/trend chart from real/demo numeric points.
 */
export function renderTrendChartSvg(points, unit = 'BPM') {
  if (!points || points.length === 0) {
    return '<p class="card-subtitle">No recorded measurements available yet.</p>';
  }
  const ordered = [...points].reverse();
  const width = 460;
  const height = 140;
  const padX = 28;
  const padY = 20;
  const values = ordered.map((p) => Number(p.bpm));
  const minVal = Math.min(...values, 55) - 5;
  const maxVal = Math.max(...values, 100) + 5;
  const span = Math.max(1, maxVal - minVal);

  const coords = ordered.map((p, idx) => {
    const x = ordered.length === 1
      ? width / 2
      : padX + (idx / (ordered.length - 1)) * (width - padX * 2);
    const y = height - padY - ((Number(p.bpm) - minVal) / span) * (height - padY * 2);
    return { x, y, ...p };
  });

  const polyline = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ');
  const dots = coords
    .map(
      (c) => `
      <g>
        <circle cx="${c.x.toFixed(1)}" cy="${c.y.toFixed(1)}" r="4.5" fill="#0d9488" stroke="#ffffff" stroke-width="2">
          <title>${escapeHtml(c.timestamp)}: ${escapeHtml(c.bpm)} ${escapeHtml(unit)} (${escapeHtml(c.sqi)})</title>
        </circle>
        <text x="${c.x.toFixed(1)}" y="${(c.y - 10).toFixed(1)}" text-anchor="middle" font-size="11" font-weight="600" fill="#162447">${escapeHtml(c.bpm)}</text>
      </g>`
    )
    .join('');

  return `
    <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Logged heart-rate estimate trend" style="width:100%;height:auto;">
      <line x1="${padX}" y1="${height - padY}" x2="${width - padX}" y2="${height - padY}" stroke="#e2e8f0" stroke-width="1"/>
      <line x1="${padX}" y1="${padY}" x2="${width - padX}" y2="${padY}" stroke="#e2e8f0" stroke-dasharray="4 4" stroke-width="1"/>
      <polyline fill="none" stroke="#0d9488" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" points="${polyline}"/>
      ${dots}
    </svg>
  `;
}
