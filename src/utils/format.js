import { PROVENANCE_META } from '../data/demoData.js';

export function formatBytes(bytes) {
  if (!bytes || bytes < 1024) return `${bytes || 0} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function getProvenanceInfo(tag) {
  return PROVENANCE_META[tag] || PROVENANCE_META.patient_provided;
}

export function getInitials(name) {
  const clean = String(name || 'SR').replace(/\(Demo\)/gi, '').trim();
  const parts = clean.split(/\s+/).filter(Boolean);
  return (parts[0]?.[0] || 'S') + (parts[1]?.[0] || 'R');
}
