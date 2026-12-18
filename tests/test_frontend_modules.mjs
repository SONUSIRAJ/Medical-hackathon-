import test from 'node:test';
import assert from 'node:assert/strict';

import { bandpassDetrend, estimateBpmAndQuality, estimateCameraPulse } from '../src/rppg/signalProcessor.js';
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

test('estimateCameraPulse handles variable webcam FPS (60 Hz & 18 Hz) and rejects flat frames', () => {
  const makeRgbWave = (fps, seconds, bpm) => {
    const timestampsMs = [];
    const r = [];
    const g = [];
    const b = [];
    const total = Math.round(fps * seconds);
    const f = bpm / 60;
    for (let i = 0; i < total; i += 1) {
      const tSec = i / fps;
      timestampsMs.push(1000 + tSec * 1000);
      const pulse = Math.sin(2 * Math.PI * f * tSec);
      const drift = 0.8 * Math.sin(2 * Math.PI * 0.2 * tSec);
      r.push(200 - 0.3 * pulse + drift);
      g.push(160 - 1.1 * pulse + drift);
      b.push(135 - 0.25 * pulse + drift);
    }
    return { timestampsMs, r, g, b };
  };

  const res60 = estimateCameraPulse(makeRgbWave(60, 10, 74));
  assert.ok(res60.bpm !== null && Math.abs(res60.bpm - 74) <= 3, `Expected ~74 BPM at 60Hz, got ${res60.bpm}`);
  assert.ok(res60.sqiScore >= 0.52, `Expected reliable SQI, got ${res60.sqiScore}`);

  const res18 = estimateCameraPulse(makeRgbWave(18, 10, 82));
  assert.ok(res18.bpm !== null && Math.abs(res18.bpm - 82) <= 3, `Expected ~82 BPM at 18Hz, got ${res18.bpm}`);

  const flat = estimateCameraPulse({
    timestampsMs: Array.from({ length: 180 }, (_, i) => i * 33.3),
    r: new Array(180).fill(150),
    g: new Array(180).fill(150),
    b: new Array(180).fill(150)
  });
  assert.equal(flat.bpm, null);
  assert.match(flat.sqiLabel, /Low/);
});
