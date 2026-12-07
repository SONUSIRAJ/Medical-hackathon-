import { escapeHtml, icon } from '../utils/dom.js';

export function renderSafetyBanner(variant = 'default', customText = '') {
  const text =
    customText ||
    'Prototype support only: SUB ROSA organizes records and surfaces references for clinician review. It does not diagnose disease, calculate clinical disease probabilities, or replace emergency assessment or validated medical devices.';
  const cls = variant === 'critical' ? 'safety-banner safety-banner--critical' : 'safety-banner';
  return `
    <div class="${cls}" role="note" aria-label="Clinical safety notice">
      ${icon('shield', 'nav-link__icon')}
      <div>
        <strong>Clinical Caution &amp; Demo Notice:</strong> ${escapeHtml(text)}
      </div>
    </div>
  `;
}
