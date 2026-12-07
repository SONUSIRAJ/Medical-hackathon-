/**
 * SUB ROSA Frontend API Client
 * Connects to unified Python FastAPI (/api/*) with session Bearer or demo role header.
 */

class ApiClient {
  constructor() {
    this.token = null;
    this.role = 'patient';
    this.available = false;
  }

  setSession({ token, role }) {
    if (token !== undefined) this.token = token;
    if (role !== undefined) this.role = role;
  }

  headers(extra = {}) {
    const h = { 'X-Demo-Role': this.role, ...extra };
    if (this.token) {
      h.Authorization = `Bearer ${this.token}`;
    }
    return h;
  }

  async checkHealth() {
    try {
      const res = await fetch('/api/health', { method: 'GET' });
      if (!res.ok) {
        this.available = false;
        return null;
      }
      const data = await res.json();
      this.available = data?.status === 'ok';
      return data;
    } catch {
      this.available = false;
      return null;
    }
  }

  async request(path, options = {}) {
    const res = await fetch(`/api${path}`, {
      ...options,
      headers: this.headers(options.headers || {})
    });
    const isJson = res.headers.get('content-type')?.includes('application/json');
    const body = isJson ? await res.json() : await res.blob();
    if (!res.ok) {
      const detail = isJson ? body?.detail || 'Request failed' : `HTTP ${res.status}`;
      throw new Error(detail);
    }
    return body;
  }

  register(payload) {
    return this.request('/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  }

  login(payload) {
    return this.request('/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  }

  fetchWorkspace() {
    return this.request('/workspace');
  }

  fetchFullProfile(patientId = 'PT-SR-0042') {
    return this.request(`/profile/full?patient_id=${encodeURIComponent(patientId)}`);
  }

  profileAction(path, method = 'POST', payload = null) {
    const opts = { method };
    if (payload !== null) {
      opts.headers = { 'Content-Type': 'application/json' };
      opts.body = JSON.stringify(payload);
    }
    return this.request(`/profile${path}`, opts);
  }

  exportProfile() {
    return this.request('/profile/export');
  }

  uploadDocument(file, category, patientId = 'PT-SR-0042') {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('category', category);
    fd.append('patient_id', patientId);
    return this.request('/documents/upload', { method: 'POST', body: fd });
  }

  retryDocument(docId) {
    return this.request(`/documents/${encodeURIComponent(docId)}/retry`, { method: 'POST' });
  }

  deleteDocument(docId) {
    return this.request(`/documents/${encodeURIComponent(docId)}`, { method: 'DELETE' });
  }

  addSymptom(payload) {
    return this.request('/symptoms', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  }

  createPrescription(payload) {
    return this.request('/prescriptions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  }

  updatePrescription(rxId, payload) {
    return this.request(`/prescriptions/${encodeURIComponent(rxId)}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  }

  reviewObservation(obsId, payload) {
    return this.request(`/clinical-review/observations/${encodeURIComponent(obsId)}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  }

  addFollowUp(text) {
    return this.request('/clinical-review/follow-ups', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }) });
  }

  logRppg(payload) {
    return this.request('/rppg/measurements', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  }

  downloadSummaryPdf() {
    return this.request('/reports/summary.pdf');
  }

  // Grok Voice + Qdrant RAG + Memory + Conversation History
  queryAssistant(message, language, conversationId = null) {
    return this.request('/assistant/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, language, conversation_id: conversationId })
    });
  }

  createVoiceSession(patientId = 'PT-SR-0042') {
    return this.request(`/voice/session?patient_id=${encodeURIComponent(patientId)}`, { method: 'POST' });
  }

  searchRag(query, patientId = 'PT-SR-0042') {
    return this.request('/rag/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, patient_id: patientId, limit: 5 })
    });
  }

  listMemories() {
    return this.request('/memories');
  }

  addMemory(category, memory) {
    return this.request('/memories', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ category, memory })
    });
  }

  updateMemory(id, memory) {
    return this.request(`/memories/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ memory })
    });
  }

  deleteMemory(id) {
    return this.request(`/memories/${encodeURIComponent(id)}`, { method: 'DELETE' });
  }

  listConversations() {
    return this.request('/conversations');
  }

  createConversation(title = 'New Health Conversation') {
    return this.request(`/conversations?title=${encodeURIComponent(title)}`, { method: 'POST' });
  }

  getConversation(id) {
    return this.request(`/conversations/${encodeURIComponent(id)}`);
  }

  deleteConversation(id) {
    return this.request(`/conversations/${encodeURIComponent(id)}`, { method: 'DELETE' });
  }

  // Prescription Scanner API
  listPrescriptionScans(limit = 20) {
    return this.request(`/prescriptions/scans?limit=${limit}`);
  }

  getPrescriptionScan(scanId) {
    return this.request(`/prescriptions/scans/${encodeURIComponent(scanId)}`);
  }

  correctPrescriptionItem(scanId, itemId, payload) {
    return this.request(`/prescriptions/scans/${encodeURIComponent(scanId)}/items/${encodeURIComponent(itemId)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
  }

  verifyPrescriptionItem(scanId, itemId, payload = {}) {
    return this.request(`/prescriptions/scans/${encodeURIComponent(scanId)}/items/${encodeURIComponent(itemId)}/verify`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
  }

  savePrescriptionScan(scanId, confirmUncertain = false) {
    return this.request(`/prescriptions/scans/${encodeURIComponent(scanId)}/save`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ confirm_uncertain: Boolean(confirmUncertain) })
    });
  }

  approvePrescriptionScan(scanId) {
    return this.request(`/prescriptions/scans/${encodeURIComponent(scanId)}/approve`, {
      method: 'POST'
    });
  }

  // ── Laboratory Intelligence (/api/labs/*) ───────────────────────────────

  scanLabReport(file, { patientId = null, documentId = null } = {}) {
    const fd = new FormData();
    fd.append('file', file);
    const params = new URLSearchParams();
    if (patientId) params.set('patient_id', patientId);
    if (documentId) params.set('document_id', documentId);
    const qs = params.toString() ? `?${params.toString()}` : '';
    return this.request(`/labs/scan${qs}`, { method: 'POST', body: fd });
  }

  listLabScans(limit = 20, offset = 0) {
    return this.request(`/labs/scans?limit=${limit}&offset=${offset}`);
  }

  getLabScan(scanId) {
    return this.request(`/labs/scans/${encodeURIComponent(scanId)}`);
  }

  listLabResults({ testName = null, reviewNeeded = null, limit = 50, offset = 0 } = {}) {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (testName) params.set('test_name', testName);
    if (reviewNeeded !== null) params.set('review_needed', String(Boolean(reviewNeeded)));
    return this.request(`/labs/results?${params.toString()}`);
  }

  getLabResultHistory(testName, limit = 20) {
    return this.request(`/labs/results/history/${encodeURIComponent(testName)}?limit=${limit}`);
  }

  correctLabResult(resultId, payload) {
    return this.request(`/labs/results/${encodeURIComponent(resultId)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
  }

  verifyLabResult(resultId, payload = {}) {
    return this.request(`/labs/results/${encodeURIComponent(resultId)}/verify`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
  }

  approveLabScan(scanId, payload = { confirm_uncertain: false, clinician_note: '' }) {
    return this.request(`/labs/scans/${encodeURIComponent(scanId)}/approve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
  }
}

export const apiClient = new ApiClient();
