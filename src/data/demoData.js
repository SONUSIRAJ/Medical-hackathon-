/**
 * SUB ROSA — Clearly Labelled Synthetic Demo Dataset
 * Strictly fake sample data for UI/UX hackathon demonstration only.
 * Never store or add real patient records here.
 */

export const PROVENANCE_META = {
  patient_provided: {
    label: 'Patient Provided',
    className: 'badge--patient',
    description: 'Entered directly by the patient or caregiver.'
  },
  extracted: {
    label: 'Extracted from File',
    className: 'badge--extracted',
    description: 'Parsed from an uploaded document (requires human verification).'
  },
  evidence_supported: {
    label: 'Evidence Supported',
    className: 'badge--evidence',
    description: 'Linked to retrieved medical reference passages (demo citations).'
  },
  ai_suggested: {
    label: 'AI Suggested',
    className: 'badge--ai',
    description: 'Automated non-diagnostic prompt or question for discussion.'
  },
  clinician_confirmed: {
    label: 'Clinician Confirmed',
    className: 'badge--clinician',
    description: 'Reviewed and verified by a qualified clinician.'
  }
};

export function createInitialDemoState() {
  return {
    role: 'patient', // 'patient' | 'clinician'
    authUser: null,
    authToken: null,
    backendOnline: false,
    ragStatus: 'not_configured',
    grokVoiceConfigured: false,
    fullProfile: null,
    activeProfileTab: 'overview',
    assistantMemories: [],
    conversations: [],
    activeConversationId: null,
    selectedReviewDocIds: ['doc-1', 'doc-2'],
    sidebarCollapsed: false,
    compactDensity: false,
    preferredLanguage: 'en',
    caseStage: 'review', // 'upload' | 'understand' | 'review' | 'followup'

    patient: {
      id: 'DEMO-PT-042',
      fullName: 'Aarav Sharma (Demo)',
      age: 44,
      sex: 'Male',
      bloodGroup: 'O+',
      phone: '+91-90000-00042',
      email: 'demo.patient@subrosa.example',
      preferredLanguage: 'English',
      emergencyContact: 'Meera Sharma (Demo) — +91-90000-00043',
      allergies: 'Penicillin (mild rash)',
      chronicConditions: 'Mild seasonal asthma, borderline elevated fasting glucose',
      lastUpdated: '2026-11-24'
    },

    clinicianUser: {
      id: 'DEMO-DR-09',
      fullName: 'Dr. Kavita Rao (Demo)',
      specialty: 'Internal Medicine • Clinical Review Lead',
      email: 'dr.rao@subrosa.example'
    },

    documents: [
      {
        id: 'doc-1',
        name: 'CBC_Lipid_Panel_Nov2026_DEMO.pdf',
        category: 'Lab Report',
        sizeBytes: 428100,
        uploadedAt: '2026-11-21',
        status: 'processed',
        provenance: 'extracted',
        summary: 'Hb 11.4 g/dL (below lab reference range); Total Cholesterol 212 mg/dL; Fasting Glucose 108 mg/dL.',
        missingNote: 'Prior baseline CBC (>6 months ago) not attached for comparison.',
        extractedFields: [
          { key: 'Hemoglobin', value: '11.4 g/dL', flag: 'Attention' },
          { key: 'Fasting Glucose', value: '108 mg/dL', flag: 'Borderline' },
          { key: 'Total Cholesterol', value: '212 mg/dL', flag: 'Borderline' }
        ]
      },
      {
        id: 'doc-2',
        name: 'Outpatient_Rx_Oct2026_DEMO.png',
        category: 'Prescription',
        sizeBytes: 892400,
        uploadedAt: '2026-11-18',
        status: 'processed',
        provenance: 'extracted',
        summary: 'Iron + Folic Acid supplement OD for 30 days; Salbutamol inhaler PRN.',
        missingNote: 'Prescriber stamp partly cropped on bottom right edge.',
        extractedFields: [
          { key: 'Ferrous Ascorbate + Folic Acid', value: '1 tab once daily (after lunch)', flag: 'Active' },
          { key: 'Salbutamol HFA Inhaler', value: '100 mcg PRN wheeze', flag: 'PRN' }
        ]
      },
      {
        id: 'doc-3',
        name: 'Chest_XRay_Summary_Aug2026_DEMO.pdf',
        category: 'Scan Report',
        sizeBytes: 1240500,
        uploadedAt: '2026-11-12',
        status: 'needs_retry',
        provenance: 'extracted',
        summary: 'OCR confidence low on scanned page 2.',
        missingNote: 'Page 2 blurred — recommend re-upload or clinician manual read.',
        extractedFields: []
      }
    ],

    symptomsAndHistory: [
      {
        id: 'sym-1',
        date: '2026-11-22',
        title: 'Persistent fatigue & mild exertional breathlessness',
        duration: '3 weeks',
        severity: 'Moderate',
        notes: 'Noticed while climbing two flights of stairs; improves with rest.',
        provenance: 'patient_provided'
      },
      {
        id: 'sym-2',
        date: '2026-11-15',
        title: 'Occasional dry cough at night',
        duration: '2 weeks',
        severity: 'Mild',
        notes: 'No fever or hemoptysis reported.',
        provenance: 'patient_provided'
      },
      {
        id: 'sym-3',
        date: '2025-09-10',
        title: 'Past history: Seasonal allergic rhinitis & mild asthma',
        duration: 'Ongoing (5 yrs)',
        severity: 'Mild',
        notes: 'Managed intermittently with rescue inhaler.',
        provenance: 'patient_provided'
      }
    ],

    riskObservations: [
      {
        id: 'obs-1',
        title: 'Combined Fatigue + Low Hemoglobin Pattern Requiring Clinical Evaluation',
        severity: 'review_priority',
        provenance: 'evidence_supported',
        status: 'pending', // 'pending' | 'confirmed' | 'dismissed'
        clinicianNote: '',
        summary: 'Self-reported 3-week fatigue and exertional breathlessness align temporally with extracted Hb 11.4 g/dL on the November lab sheet.',
        uncertainty: 'No prior baseline ferritin, MCV, or reticulocyte panel is uploaded; iron-supplement adherence since Oct prescription is unconfirmed.',
        referenceTitle: 'Demo Reference: Primary Care Anemia Evaluation Guidance (WHO / ICMR Summary)',
        referenceExcerpt: 'When fatigue and reduced hemoglobin co-occur, clinical evaluation typically considers CBC indices (MCV), iron studies (ferritin), and medication/dietary review.',
        sourceDocId: 'doc-1'
      },
      {
        id: 'obs-2',
        title: 'Unverified Scanned Radiology Page (Incomplete Record)',
        severity: 'attention',
        provenance: 'ai_suggested',
        status: 'pending',
        clinicianNote: '',
        summary: 'Page 2 of the August Chest X-Ray summary failed high-confidence OCR extraction.',
        uncertainty: 'Cannot interpret scan conclusions until a clear image/PDF is re-uploaded or read directly by a clinician.',
        referenceTitle: 'Demo Reference: Record Completeness Protocol',
        referenceExcerpt: 'Low-confidence OCR pages must be flagged as missing context rather than summarized.',
        sourceDocId: 'doc-3'
      }
    ],

    suggestedFollowUps: [
      {
        id: 'fu-1',
        type: 'Clinic Question',
        text: 'Confirm whether serum ferritin, vitamin B12, and MCV indices should be ordered alongside current iron supplementation.',
        provenance: 'ai_suggested',
        approvedByClinician: false
      },
      {
        id: 'fu-2',
        type: 'Record Action',
        text: 'Upload a clearer copy of Chest_XRay_Summary_Aug2026 page 2 before clinic visit.',
        provenance: 'ai_suggested',
        approvedByClinician: true
      },
      {
        id: 'fu-3',
        type: 'Clinician Plan',
        text: 'Schedule primary care follow-up within 7 days to review CBC + symptom progression.',
        provenance: 'clinician_confirmed',
        approvedByClinician: true
      }
    ],

    prescriptions: [
      {
        id: 'rx-1',
        medication: 'Ferrous Ascorbate + Folic Acid',
        dosage: '100 mg / 1.5 mg (1 tablet)',
        schedule: { morning: false, afternoon: true, night: false },
        instruction: 'Take once daily after lunch with water. Avoid tea/coffee within 1 hour.',
        hindiNote: 'दोपहर के भोजन के बाद 1 गोली पानी के साथ लें।',
        teluguNote: 'మధ్యాహ్న భోజనం తర్వాత 1 మాత్ర నీటితో వేసుకోండి.',
        provenance: 'extracted',
        verified: false
      },
      {
        id: 'rx-2',
        medication: 'Salbutamol HFA Inhaler',
        dosage: '100 mcg (1–2 puffs)',
        schedule: { morning: false, afternoon: false, night: false, prn: true },
        instruction: 'As needed for wheeze or chest tightness; rinse mouth if advised.',
        hindiNote: 'सांस फूलने या घरघराहट होने पर आवश्यकतानुसार लें।',
        teluguNote: 'శ్వాస ఇబ్బంది లేదా గురక వచ్చినప్పుడు అవసరమైనప్పుడు మాత్రమే వాడండి.',
        provenance: 'clinician_confirmed',
        verified: true
      }
    ],

    // Strictly isolated Innovation 02 (rPPG) demo logs
    rppgMeasurements: [
      { id: 'hr-1', timestamp: '2026-11-20 09:15', bpm: 74, sqi: 'Good (0.86)', mode: 'Demo Log', referenceBpm: 73 },
      { id: 'hr-2', timestamp: '2026-11-22 18:40', bpm: 79, sqi: 'Moderate (0.71)', mode: 'Demo Log', referenceBpm: null },
      { id: 'hr-3', timestamp: '2026-11-24 08:30', bpm: 72, sqi: 'Good (0.89)', mode: 'Demo Log', referenceBpm: 72 }
    ],

    reviewHistory: [
      {
        id: 'rev-1',
        timestamp: '2026-11-23 14:20',
        actor: 'Dr. Kavita Rao (Demo)',
        action: 'Verified Salbutamol PRN prescription card & flagged CBC follow-up.',
        provenance: 'clinician_confirmed'
      }
    ],

    notifications: [
      {
        id: 'notif-1',
        title: 'Chest X-Ray OCR page needs re-upload',
        body: 'Page 2 of Chest_XRay_Summary_Aug2026_DEMO.pdf had low scan clarity.',
        time: '2 hours ago',
        category: 'Document',
        read: false,
        targetRoute: 'documents'
      },
      {
        id: 'notif-2',
        title: 'Clinician pre-visit reminder',
        body: 'Two observation flags are ready for clinician evaluation.',
        time: 'Yesterday',
        category: 'Review',
        read: false,
        targetRoute: 'early-risk'
      },
      {
        id: 'notif-3',
        title: 'Follow-up check-in window',
        body: 'Recommended primary care visit within 7 days (demo schedule).',
        time: '2 days ago',
        category: 'Follow-up',
        read: true,
        targetRoute: 'follow-up'
      }
    ],

    assistantMessages: [
      {
        id: 'msg-1',
        sender: 'assistant',
        lang: 'en',
        text: 'Hello! I am the SUB ROSA Multilingual Support Assistant (Demo). I can explain uploaded medical terms in plain language and help prepare questions for your doctor. I cannot diagnose conditions or prescribe treatments.'
      }
    ],

    dischargeSmsLog: [
      {
        id: 'sms-1',
        recipient: '+91-90000-00042',
        message: '[SUB ROSA Demo] Reminder: Please carry your Nov CBC report to your follow-up visit and review iron tablet timing with your clinician.',
        status: 'Simulated (Care-Team Approved)',
        sentAt: '2026-11-23 15:00'
      }
    ]
  };
}
