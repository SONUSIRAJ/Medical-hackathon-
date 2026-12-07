import test from 'node:test';
import assert from 'node:assert/strict';

import { bandpassDetrend, estimateBpmAndQuality } from '../src/rppg/signalProcessor.js';
import { escapeHtml } from '../src/utils/dom.js';
import { formatBytes, getInitials, getProvenanceInfo } from '../src/utils/format.js';
import { PROVENANCE_META, createInitialDemoState } from '../src/data/demoData.js';
import { PROFILE_SECTIONS, PROFILE_TABS, validateEmail, validatePhone } from '../src/services/profileSchemas.js';

test('rPPG signalProcessor estimates ~75 BPM on clean 75 BPM synthetic wave', () => {
  const fps = 30;
  const freq = 75 / 60;
  const raw = [];
  for (let i = 0; i < fps * 8; i += 1) {
    raw.push(120 + Math.sin(2 * Math.PI * freq * (i / fps)) * 2.0);
  }
  const filtered = bandpassDetrend(raw, 3, 18);
  const res = estimateBpmAndQuality(filtered, fps);
  assert.ok(res.bpm !== null, 'Expected BPM to be estimated');
  assert.ok(Math.abs(res.bpm - 75) <= 4, `Expected ~75 BPM, got ${res.bpm}`);
  assert.ok(res.sqiScore >= 0.78, `Expected Good SQI, got ${res.sqiScore}`);
});

test('rPPG signalProcessor rejects flat or insufficient signal honestly', () => {
  const flat = new Array(240).fill(0);
  const flatRes = estimateBpmAndQuality(flat, 30);
  assert.equal(flatRes.bpm, null);
  assert.match(flatRes.sqiLabel, /Low/);

  const shortRes = estimateBpmAndQuality([0.1, 0.2, 0.3], 30);
  assert.equal(shortRes.bpm, null);
});

test('escapeHtml neutralizes XSS vectors', () => {
  const escaped = escapeHtml('<script>alert("xss")</script>');
  assert.equal(escaped, '&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;');
});

test('Master Patient Profile covers all 20 independent sections and 8 tabs', () => {
  assert.equal(PROFILE_SECTIONS.length, 20);
  assert.equal(PROFILE_TABS.length, 8);
  assert.ok(validateEmail('demo.patient@subrosa.example'));
  assert.equal(validateEmail('not-an-email'), false);
  assert.ok(validatePhone('+91-90000-00042'));
  assert.equal(validatePhone('12'), false);
});

test('format helpers and provenance tags behave deterministically', () => {
  assert.equal(formatBytes(500), '500 B');
  assert.equal(formatBytes(2048), '2.0 KB');
  assert.equal(getInitials('Aarav Sharma (Demo)'), 'AS');
  assert.equal(getProvenanceInfo('clinician_confirmed').label, 'Clinician Confirmed');
  assert.equal(Object.keys(PROVENANCE_META).length, 5);
  const demo = createInitialDemoState();
  assert.ok(demo.patient.id.startsWith('DEMO-'));
});
