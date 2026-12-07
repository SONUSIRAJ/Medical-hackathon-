import { escapeHtml } from '../utils/dom.js';
import { getProvenanceInfo } from '../utils/format.js';

export function renderProvenanceBadge(tag) {
  const info = getProvenanceInfo(tag);
  return `<span class="badge ${info.className}" title="${escapeHtml(info.description)}">${escapeHtml(info.label)}</span>`;
}
