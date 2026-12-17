import { store } from './services/store.js';
import { renderSidebarMarkup, bindSidebarEvents } from './components/Sidebar.js';
import { renderTopHeader } from './components/TopHeader.js';

import { renderDashboardPage } from './pages/DashboardPage.js';
import { renderPatientProfilePage, bindPatientProfilePage } from './pages/PatientProfilePage.js';
import { renderHealthRecordsPage, bindHealthRecordsPage } from './pages/HealthRecordsPage.js';
import { renderMedicalDocumentsPage, bindMedicalDocumentsPage } from './pages/MedicalDocumentsPage.js';
import { renderSymptomsHistoryPage, bindSymptomsHistoryPage } from './pages/SymptomsHistoryPage.js';
import { renderEarlyRiskReviewPage, bindEarlyRiskReviewPage } from './pages/EarlyRiskReviewPage.js';
import { renderClinicalReviewPage, bindClinicalReviewPage } from './pages/ClinicalReviewPage.js';
import {
  renderTouchlessScannerPage,
  bindTouchlessScannerPage,
  cleanupTouchlessScannerPage,
  isPulseStudioMounted,
  updateTouchlessScannerHistory
} from './rppg/heartbeat/TouchlessScannerPage.js';
import { renderPrescriptionScannerPage, bindPrescriptionScannerPage } from './pages/PrescriptionScannerPage.js';
import { renderPrescriptionSummaryPage, bindPrescriptionSummaryPage } from './pages/PrescriptionSummaryPage.js';
import { renderLabReportsPage, bindLabReportsPage } from './pages/LabReportsPage.js';
import { renderMedicalReportsPage, bindMedicalReportsPage } from './pages/MedicalReportsPage.js';
import { renderAiAssistantPage, bindAiAssistantPage, cleanupAiAssistantPage } from './pages/AiAssistantPage.js';
import { renderFollowUpPage, bindFollowUpPage } from './pages/FollowUpPage.js';
import { renderNotificationsPage, bindNotificationsPage } from './pages/NotificationsPage.js';
import { renderSettingsPage, bindSettingsPage } from './pages/SettingsPage.js';
import { renderHelpSupportPage } from './pages/HelpSupportPage.js';

const ROUTES = {
  overview: { title: 'Overview', section: 'Main Navigation', render: renderDashboardPage },
  profile: { title: 'Patient Profile', section: 'Main Navigation', render: renderPatientProfilePage, bind: bindPatientProfilePage },
  records: { title: 'Health Records', section: 'Main Navigation', render: renderHealthRecordsPage, bind: bindHealthRecordsPage },
  documents: { title: 'Medical Documents', section: 'Main Navigation', render: renderMedicalDocumentsPage, bind: bindMedicalDocumentsPage },
  symptoms: { title: 'Symptoms & History', section: 'Main Navigation', render: renderSymptomsHistoryPage, bind: bindSymptomsHistoryPage },
  'early-risk': { title: 'Early Risk Review', section: 'Main Navigation', render: renderEarlyRiskReviewPage, bind: bindEarlyRiskReviewPage },
  'clinical-review': { title: 'Clinical Review', section: 'Main Navigation', render: renderClinicalReviewPage, bind: bindClinicalReviewPage },
  'rppg-scanner': { title: 'Touchless HR (Pulse Studio)', section: 'Main Navigation', render: renderTouchlessScannerPage, bind: bindTouchlessScannerPage, cleanup: cleanupTouchlessScannerPage },
  'prescription-scanner': { title: 'Prescription Scanner', section: 'Healthcare Tools', render: renderPrescriptionScannerPage, bind: bindPrescriptionScannerPage },
  prescriptions: { title: 'Prescription Summary', section: 'Healthcare Tools', render: renderPrescriptionSummaryPage, bind: bindPrescriptionSummaryPage },
  'lab-reports': { title: 'Lab Reports', section: 'Healthcare Tools', render: renderLabReportsPage, bind: bindLabReportsPage },
  reports: { title: 'Medical Reports', section: 'Healthcare Tools', render: renderMedicalReportsPage, bind: bindMedicalReportsPage },
  assistant: { title: 'AI Assistant', section: 'Healthcare Tools', render: renderAiAssistantPage, bind: bindAiAssistantPage, cleanup: cleanupAiAssistantPage },
  'follow-up': { title: 'Follow-up', section: 'Healthcare Tools', render: renderFollowUpPage, bind: bindFollowUpPage },
  notifications: { title: 'Notifications', section: 'System', render: renderNotificationsPage, bind: bindNotificationsPage },
  settings: { title: 'Settings', section: 'System', render: renderSettingsPage, bind: bindSettingsPage },
  help: { title: 'Help & Support', section: 'System', render: renderHelpSupportPage }
};

let lastRoute = null;

function getRouteKey() {
  const hash = window.location.hash.replace(/^#\/?/, '').trim();
  if (hash === 'heart-rate') return 'rppg-scanner';
  return ROUTES[hash] ? hash : 'overview';
}

function openMobileDrawer() {
  const drawer = document.getElementById('mobile-drawer');
  const panel = document.getElementById('mobile-drawer-panel');
  if (!drawer || !panel) return;
  const routeKey = getRouteKey();
  panel.innerHTML = renderSidebarMarkup(store.getState(), routeKey, { isMobile: true });
  bindSidebarEvents(panel, store, () => drawer.close());
  panel.querySelector('[data-mobile-close]')?.addEventListener('click', () => drawer.close());
  if (!drawer.open) drawer.showModal();
}

function renderApp() {
  const state = store.getState();
  const routeKey = getRouteKey();
  const routeMeta = ROUTES[routeKey];

  const isSameRoute = lastRoute === routeKey;
  if (lastRoute && !isSameRoute && ROUTES[lastRoute]?.cleanup) {
    ROUTES[lastRoute].cleanup();
  }

  const shell = document.getElementById('app-shell');
  shell?.classList.toggle('is-collapsed', Boolean(state.sidebarCollapsed));
  document.body.classList.toggle('is-compact', Boolean(state.compactDensity));

  const sidebarEl = document.getElementById('sidebar');
  if (sidebarEl) {
    sidebarEl.innerHTML = renderSidebarMarkup(state, routeKey);
    bindSidebarEvents(sidebarEl, store);
  }

  renderTopHeader(state, routeMeta, openMobileDrawer);

  const pageRoot = document.getElementById('page-root');
  if (pageRoot) {
    if (isSameRoute && routeKey === 'rppg-scanner' && isPulseStudioMounted(pageRoot)) {
      lastRoute = routeKey;
      updateTouchlessScannerHistory(pageRoot, state);
      return;
    }
    if (isSameRoute && ROUTES[routeKey]?.cleanup) {
      ROUTES[routeKey].cleanup();
    }
    lastRoute = routeKey;
    try {
      pageRoot.innerHTML = routeMeta.render(state);
      if (routeMeta.bind) {
        routeMeta.bind(pageRoot, store);
      }
    } catch (err) {
      console.error('SUB ROSA render error:', err);
      pageRoot.innerHTML = `<section class="surface-card"><h1 class="card-title">Unable to render view</h1><p class="card-subtitle">${String(err?.message || err)}</p></section>`;
    }
  }
}

document.getElementById('mobile-drawer')?.addEventListener('click', (e) => {
  const panel = document.getElementById('mobile-drawer-panel');
  if (panel && !panel.contains(e.target)) {
    e.currentTarget.close();
  }
});

window.addEventListener('hashchange', renderApp);
store.subscribe(renderApp);
renderApp();
store.initBackendSync();
