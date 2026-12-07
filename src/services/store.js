import { createInitialDemoState } from '../data/demoData.js';
import { apiClient } from './apiClient.js';

const STORAGE_KEY = 'sub_rosa_workspace_v3';

class WorkspaceStore {
  constructor() {
    this.listeners = new Set();
    this.objectUrls = new Map();
    this.state = this.load();
    apiClient.setSession({ token: this.state.authToken, role: this.state.role });
  }

  load() {
    const defaults = createInitialDemoState();
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return defaults;
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== 'object') return defaults;
      const merged = { ...defaults, ...parsed };
      const arrayKeys = [
        'selectedReviewDocIds',
        'documents',
        'symptomsAndHistory',
        'riskObservations',
        'suggestedFollowUps',
        'prescriptions',
        'rppgMeasurements',
        'reviewHistory',
        'notifications',
        'assistantMessages',
        'dischargeSmsLog',
        'assistantMemories',
        'conversations'
      ];
      for (const key of arrayKeys) {
        if (!Array.isArray(merged[key])) merged[key] = defaults[key];
      }
      if (!merged.patient || typeof merged.patient !== 'object') merged.patient = defaults.patient;
      if (!merged.clinicianUser || typeof merged.clinicianUser !== 'object') merged.clinicianUser = defaults.clinicianUser;
      return merged;
    } catch {
      return defaults;
    }
  }

  persist() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(this.state));
    } catch {
      // Ignore storage quota errors
    }
  }

  subscribe(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  notify() {
    this.persist();
    for (const fn of this.listeners) {
      fn(this.state);
    }
  }

  getState() {
    return this.state;
  }

  async initBackendSync() {
    const health = await apiClient.checkHealth();
    this.state.backendOnline = Boolean(health);
    this.state.ragStatus = health?.rag_status || 'not_configured';
    this.state.grokVoiceConfigured = Boolean(health?.grok_voice_configured);
    if (this.state.backendOnline) {
      await this.refreshFromBackend();
    } else {
      this.notify();
    }
  }

  async refreshFromBackend() {
    if (!this.state.backendOnline) return;
    try {
      const [remote, fullProfile] = await Promise.all([
        apiClient.fetchWorkspace(),
        apiClient.fetchFullProfile()
      ]);
      this.state.patient = remote.patient || this.state.patient;
      this.state.documents = remote.documents || this.state.documents;
      this.state.symptomsAndHistory = remote.symptomsAndHistory || this.state.symptomsAndHistory;
      this.state.prescriptions = remote.prescriptions || this.state.prescriptions;
      this.state.riskObservations = remote.riskObservations || this.state.riskObservations;
      this.state.suggestedFollowUps = remote.suggestedFollowUps || this.state.suggestedFollowUps;
      this.state.rppgMeasurements = remote.rppgMeasurements || this.state.rppgMeasurements;
      if (remote.notifications?.length) this.state.notifications = remote.notifications;
      if (remote.reviewHistory) this.state.reviewHistory = remote.reviewHistory;
      this.state.fullProfile = fullProfile;

      const [mems, convs] = await Promise.all([
        apiClient.listMemories().catch(() => ({ memories: [] })),
        apiClient.listConversations().catch(() => ({ conversations: [] }))
      ]);
      this.state.assistantMemories = mems.memories || [];
      this.state.conversations = convs.conversations || [];
      if (!this.state.activeConversationId && this.state.conversations.length) {
        this.state.activeConversationId = this.state.conversations[0].id;
        const thread = await apiClient.getConversation(this.state.activeConversationId).catch(() => null);
        if (thread?.messages?.length) {
          this.state.assistantMessages = thread.messages.map((m) => ({
            id: m.id,
            sender: m.role === 'user' ? 'user' : 'assistant',
            lang: m.language || 'en',
            text: m.content,
            citations: m.citations || [],
            provenance: m.provenance || 'ai_suggested'
          }));
        }
      }
    } catch (err) {
      if (this.state.authToken && /session|token|authentication|401/i.test(err?.message || '')) {
        this.state.authToken = null;
        this.state.authUser = null;
        apiClient.setSession({ token: null, role: this.state.role });
        return this.refreshFromBackend();
      }
      // Keep existing state on transient error
    }
    this.notify();
  }

  setFullProfile(fullProfile) {
    this.state.fullProfile = fullProfile;
    if (fullProfile?.identity) {
      this.state.patient = {
        ...this.state.patient,
        id: fullProfile.patient_id || this.state.patient.id,
        fullName: fullProfile.identity.full_name,
        age: fullProfile.identity.age ?? this.state.patient.age,
        sex: fullProfile.identity.sex_at_birth || this.state.patient.sex,
        bloodGroup: fullProfile.identity.blood_group || '',
        phone: fullProfile.contact?.primary_phone || this.state.patient.phone,
        email: fullProfile.contact?.email || this.state.patient.email,
        preferredLanguage: fullProfile.identity.primary_language || this.state.patient.preferredLanguage
      };
    }
    this.notify();
  }

  setProfileTab(tab) {
    this.state.activeProfileTab = tab;
    this.notify();
  }

  setAuthSession({ user, token }) {
    this.state.authUser = user;
    this.state.authToken = token;
    this.state.role = user.role === 'clinician' ? 'clinician' : 'patient';
    apiClient.setSession({ token, role: this.state.role });
    this.notify();
    if (this.state.backendOnline) this.refreshFromBackend();
  }

  logoutSession() {
    this.state.authUser = null;
    this.state.authToken = null;
    this.state.role = 'patient';
    apiClient.setSession({ token: null, role: 'patient' });
    this.notify();
  }

  setRole(role) {
    this.state.role = role === 'clinician' ? 'clinician' : 'patient';
    apiClient.setSession({ role: this.state.role });
    this.notify();
    if (this.state.backendOnline) this.refreshFromBackend();
  }

  toggleSidebarCollapse() {
    this.state.sidebarCollapsed = !this.state.sidebarCollapsed;
    this.notify();
  }

  setDensity(compact) {
    this.state.compactDensity = Boolean(compact);
    this.notify();
  }

  setLanguage(lang) {
    this.state.preferredLanguage = lang;
    this.notify();
  }

  setLocalPreviewUrl(docId, file) {
    if (this.objectUrls.has(docId)) {
      URL.revokeObjectURL(this.objectUrls.get(docId).url);
    }
    this.objectUrls.set(docId, {
      url: URL.createObjectURL(file),
      mime: file.type || ''
    });
  }

  getLocalPreview(docId) {
    return this.objectUrls.get(docId) || null;
  }

  toggleSelectedReviewDoc(docId) {
    const current = new Set(this.state.selectedReviewDocIds || []);
    if (current.has(docId)) current.delete(docId);
    else current.add(docId);
    this.state.selectedReviewDocIds = [...current];
    this.notify();
  }

  updatePatientProfile(updates) {
    this.state.patient = {
      ...this.state.patient,
      ...updates,
      lastUpdated: new Date().toISOString().slice(0, 10)
    };
    this.notify();
  }

  addDocument(doc) {
    this.state.documents = [doc, ...this.state.documents];
    this.state.notifications = [
      {
        id: `notif-${Date.now()}`,
        title: `Uploaded ${doc.name}`,
        body: doc.status === 'processed' ? 'Document stored and ready for review.' : 'Requires retry or manual visual review.',
        time: 'Just now',
        category: 'Document',
        read: false,
        targetRoute: 'documents'
      },
      ...this.state.notifications
    ];
    this.notify();
  }

  updateDocumentStatus(docId, patch) {
    this.state.documents = this.state.documents.map((d) => (d.id === docId ? { ...d, ...patch } : d));
    this.notify();
  }

  removeDocument(docId) {
    if (this.objectUrls.has(docId)) {
      URL.revokeObjectURL(this.objectUrls.get(docId).url);
      this.objectUrls.delete(docId);
    }
    this.state.documents = this.state.documents.filter((d) => d.id !== docId);
    this.notify();
  }

  addSymptomEntry(entry) {
    this.state.symptomsAndHistory = [entry, ...this.state.symptomsAndHistory];
    this.notify();
  }

  addPrescription(rx) {
    this.state.prescriptions = [rx, ...this.state.prescriptions];
    this.notify();
  }

  updatePrescription(rxId, patch) {
    this.state.prescriptions = this.state.prescriptions.map((r) => (r.id === rxId ? { ...r, ...patch } : r));
    this.notify();
  }

  updateObservationDecision(obsId, status, clinicianNote) {
    if (this.state.role !== 'clinician') return;
    this.state.riskObservations = this.state.riskObservations.map((obs) =>
      obs.id === obsId
        ? { ...obs, status, clinicianNote: clinicianNote ?? obs.clinicianNote, provenance: status === 'confirmed' ? 'clinician_confirmed' : obs.provenance }
        : obs
    );
    this.state.reviewHistory = [
      {
        id: `rev-${Date.now()}`,
        timestamp: new Date().toISOString().slice(0, 16).replace('T', ' '),
        actor: this.state.clinicianUser.fullName,
        action: `Marked "${obsId}" as ${status}${clinicianNote ? ` — ${clinicianNote}` : ''}`,
        provenance: 'clinician_confirmed'
      },
      ...this.state.reviewHistory
    ];
    this.state.caseStage = 'followup';
    this.notify();
  }

  toggleFollowUpApproval(fuId) {
    if (this.state.role !== 'clinician') return;
    this.state.suggestedFollowUps = this.state.suggestedFollowUps.map((f) =>
      f.id === fuId ? { ...f, approvedByClinician: !f.approvedByClinician, provenance: !f.approvedByClinician ? 'clinician_confirmed' : 'ai_suggested' } : f
    );
    this.notify();
  }

  addFollowUpNote(text) {
    if (this.state.role !== 'clinician' || !text.trim()) return;
    this.state.suggestedFollowUps = [
      { id: `fu-${Date.now()}`, type: 'Clinician Plan', text: text.trim(), provenance: 'clinician_confirmed', approvedByClinician: true },
      ...this.state.suggestedFollowUps
    ];
    this.notify();
  }

  addRppgMeasurement(reading) {
    this.state.rppgMeasurements = [reading, ...this.state.rppgMeasurements];
    this.notify();
  }

  addAssistantMessage(msg) {
    this.state.assistantMessages = [...this.state.assistantMessages, msg];
    this.notify();
  }

  setAssistantThread(conversationId, messages) {
    this.state.activeConversationId = conversationId;
    this.state.assistantMessages = messages;
    this.notify();
  }

  clearAssistantMessages() {
    this.state.assistantMessages = [createInitialDemoState().assistantMessages[0]];
    this.notify();
  }

  addSimulatedSms(recipient, message) {
    this.state.dischargeSmsLog = [
      {
        id: `sms-${Date.now()}`,
        recipient,
        message,
        status: 'Simulated (Demo Only — Not Dispatched)',
        sentAt: new Date().toISOString().slice(0, 16).replace('T', ' ')
      },
      ...this.state.dischargeSmsLog
    ];
    this.notify();
  }

  markNotificationRead(id) {
    this.state.notifications = this.state.notifications.map((n) => (n.id === id ? { ...n, read: true } : n));
    this.notify();
  }

  markAllNotificationsRead() {
    this.state.notifications = this.state.notifications.map((n) => ({ ...n, read: true }));
    this.notify();
  }

  async resetDemo() {
    const online = this.state.backendOnline;
    if (online) {
      await apiClient.request('/workspace/reset', { method: 'POST' }).catch(() => null);
    }
    this.state = createInitialDemoState();
    this.state.backendOnline = online;
    apiClient.setSession({ token: null, role: 'patient' });
    this.notify();
    if (online) await this.refreshFromBackend();
  }
}

export const store = new WorkspaceStore();
