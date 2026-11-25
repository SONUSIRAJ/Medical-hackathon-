# SUB ROSA Health Hub

```{=html}
<p align="center">
```
`<strong>`{=html}Medical Care · Health and
Healing`</strong>`{=html}`<br/>`{=html} `<em>`{=html}Two innovations for
earlier attention and easier everyday monitoring`</em>`{=html}
```{=html}
</p>
```
```{=html}
<p align="center">
```
`<strong>`{=html}Team SUB ROSA`</strong>`{=html}`<br/>`{=html} MVGR
College of Engineering
```{=html}
</p>
```

------------------------------------------------------------------------

## About the Project

**SUB ROSA Health Hub** is a student healthcare innovation project that
brings two complementary ideas into one patient-focused platform:

1.  **AI-Assisted Early Risk Review** --- organises patient-provided
    symptoms, medical history, prescriptions, reports and supported
    images into an evidence-guided summary for clinician review.
2.  **Camera-Based Contactless Heart-Rate Estimation** --- explores
    remote photoplethysmography (rPPG), which analyses subtle colour
    changes in facial skin captured by a camera to estimate pulse.

The platform is designed to make health information easier to organise
and everyday monitoring more accessible. Supporting features include
medical document management, a multilingual assistant, prescription
summaries, PDF reports, secure patient records and follow-up
notifications.

> **Important medical notice:** SUB ROSA Health Hub is a student
> prototype and clinical-support concept. It is not a medical device and
> is not a substitute for a qualified healthcare professional, emergency
> assessment, diagnosis or validated medical testing. AI-generated
> content is informational and must be reviewed by an appropriately
> qualified clinician. The rPPG feature provides an estimate only and
> must not be used for medical decisions unless independently validated
> for the intended use.

------------------------------------------------------------------------

## Table of Contents

-   [Project Objectives](#project-objectives)
-   [Core Innovations](#core-innovations)
-   [Platform Features](#platform-features)
-   [Patient Workflow](#patient-workflow)
-   [Technology Stack](#technology-stack)
-   [System Architecture](#system-architecture)
-   [Repository Structure](#repository-structure)
-   [Getting Started](#getting-started)
-   [Environment Configuration](#environment-configuration)
-   [Database and Security Setup](#database-and-security-setup)
-   [Running the Application](#running-the-application)
-   [API Overview](#api-overview)
-   [Medical AI and RAG Design](#medical-ai-and-rag-design)
-   [rPPG Heart-Rate Estimation](#rppg-heart-rate-estimation)
-   [Privacy and Security](#privacy-and-security)
-   [Testing](#testing)
-   [Current Status and Limitations](#current-status-and-limitations)
-   [Roadmap](#roadmap)
-   [Contributing](#contributing)
-   [Team](#team)
-   [License](#license)

------------------------------------------------------------------------

## Project Objectives

-   Bring relevant patient information together instead of leaving it
    scattered across separate records.
-   Help patients understand medical documents in clear, accessible
    language.
-   Retrieve relevant medical references to ground AI-generated
    explanations.
-   Prepare cautious summaries and questions that patients can discuss
    with clinicians.
-   Explore camera-based pulse estimation without requiring a separate
    wearable during capture.
-   Support secure, consent-based sharing between patients and
    authorised clinicians.
-   Make the experience accessible through multilingual assistance and
    responsive design.

## Core Innovations

### 1. AI-Assisted Early Risk Review

Medical information can be difficult to interpret when symptoms,
history, prescriptions and test reports are stored separately. SUB ROSA
aims to organise these inputs into a single review workflow.

**Proposed workflow:**

1.  Patient enters symptoms and relevant background information.
2.  Patient uploads supported medical documents.
3.  The application validates and securely stores the files.
4.  PDF parsing and/or OCR extracts available text.
5.  Extracted information is organised with its source document.
6.  A Retrieval-Augmented Generation (RAG) service searches configured
    medical references.
7.  An AI service prepares a structured, cautious summary.
8.  The summary identifies uncertainty, missing information and
    questions to discuss with a clinician.
9.  An authorised clinician reviews the information and independently
    decides the next steps.

**Expected summary sections:**

-   Patient-provided information
-   Symptoms reported
-   Relevant medical history
-   Documents processed
-   Extracted findings
-   Retrieved medical references and citations
-   Possible areas for further review
-   Missing or unclear information
-   Questions to discuss with a clinician
-   Limitations and review status

**Clinical safeguards:**

-   The system must not claim to diagnose cancer or another disease.
-   It must not present an unvalidated disease probability or risk
    score.
-   It must not prescribe medication or advise patients to stop
    prescribed treatment.
-   Extracted facts must be distinguishable from AI interpretation.
-   Citations must refer to sources actually retrieved.
-   If evidence is unavailable or uncertain, the system must say so.
-   Medical images such as X-rays must not be described as clinically
    interpreted unless a suitable, validated image-analysis system is
    integrated and appropriately evaluated.

### 2. Camera-Based Contactless Heart-Rate Estimation

Remote photoplethysmography (rPPG) is a technique that analyses small
changes in light reflected from facial skin. A camera records video, and
signal-processing methods attempt to extract a pulse-related signal.

**Proposed workflow:**

1.  User reads the instructions and grants camera permission.
2.  Camera preview helps the user position their face.
3.  The application identifies a suitable skin region, such as the
    forehead or cheeks.
4.  Frame colour information is sampled over time.
5.  A pulse-related signal is extracted from the colour changes.
6.  Signal processing reduces noise and evaluates signal quality.
7.  A heart-rate estimate may be calculated in beats per minute (BPM)
    when the signal is sufficiently reliable.
8.  The user sees the estimate, duration and quality information.
9.  The user may choose to save the result to their account.

**Important limitations:**

-   Results can be affected by lighting, movement, camera hardware,
    skin-region tracking and video quality.
-   An unreliable signal should produce an "Unable to obtain a reliable
    reading" message rather than a fabricated BPM value.
-   A displayed sample value must be clearly labelled as illustrative.
-   Camera capture and processing must be disclosed to the user.
-   Face video or frames should not be uploaded or retained by default.
-   The prototype must be compared with an appropriate reference device
    and evaluated before any clinical claims are made.

------------------------------------------------------------------------

## Platform Features

  -----------------------------------------------------------------------
  Feature                             Purpose
  ----------------------------------- -----------------------------------
  Patient registration and login      Secure access to patient-specific
                                      features

  Patient dashboard                   Overview of records, reviews,
                                      measurements and notifications

  AI Health Review                    Organise symptoms, history and
                                      document information

  Medical file upload                 Upload supported reports, scans,
                                      prescriptions and PDFs

  Document extraction                 Extract available text using PDF
                                      parsing and OCR

  RAG medical references              Retrieve relevant passages from
                                      configured trusted sources

  Multilingual assistant              Explain general medical information
                                      in supported languages

  rPPG heart-rate monitor             Estimate pulse from camera video
                                      when signal conditions permit

  Medical records                     View, search, organise and manage
                                      patient documents

  Prescription summary                Present readable prescription
                                      details without inventing missing
                                      information

  PDF reports                         Generate downloadable summaries
                                      from available patient data

  Clinician dashboard                 Review information shared with or
                                      assigned to an authorised clinician

  Follow-up notifications             Manage consent-based reminders and
                                      notification status

  Role-based access                   Separate patient, clinician and
                                      administrator permissions
  -----------------------------------------------------------------------

Features depend on the services and credentials configured in the
deployment. A visible interface does not by itself mean that an external
AI, OCR, SMS or clinical service is connected.

## Patient Workflow

``` text
REGISTER / LOGIN
       |
       v
PATIENT DASHBOARD
       |
       +-------------------------------+
       |                               |
       v                               v
AI HEALTH REVIEW                 HEART-RATE MONITOR
       |                               |
Enter symptoms/history           Camera permission
       |                               |
Upload medical files             Capture face video
       |                               |
PDF parsing / OCR                Extract colour signal
       |                               |
Organise extracted data          Filter and assess signal
       |                               |
Retrieve medical references      Estimate BPM if reliable
       |                               |
AI-assisted summary              Display result and quality
       |                               |
Clinician review                 Save with user consent
       |
Follow-up discussion
```

The intended patient-support cycle is:

**Upload → Understand → Review → Follow up**

------------------------------------------------------------------------

## Technology Stack

The planned architecture uses the following technologies. Confirm the
actual dependencies in the source code and lockfiles before deployment.

  -----------------------------------------------------------------------
  Layer                   Planned technology      Responsibility
  ----------------------- ----------------------- -----------------------
  Frontend                React, TypeScript, Vite User interface and
                                                  application routing

  Styling                 Tailwind CSS            Responsive design
                                                  system

  Backend                 Python, FastAPI         APIs and application
                                                  services

  Database                Supabase / PostgreSQL   Structured application
                                                  data

  Authentication          Supabase Auth           User identity and
                                                  sessions

  File storage            Supabase Storage        Protected medical
                                                  document storage

  Access control          PostgreSQL Row Level    Database-level record
                          Security                permissions

  AI                      Configurable LLM        Summarisation and
                          provider                conversational
                                                  assistance

  RAG                     Embeddings and vector   Retrieval of relevant
                          search                  reference passages

  Document processing     PDF parsing and OCR     Text extraction from
                                                  supported files

  Signal processing       Python and/or           rPPG signal analysis
                          browser-based           
                          processing              

  Reporting               PDF generation library  Downloadable patient
                                                  summaries

  Notifications           Configurable SMS        Follow-up message
                          provider                delivery
  -----------------------------------------------------------------------

### External Services

Depending on the final implementation, configuration may be required
for:

-   Supabase project
-   LLM API provider
-   Embedding model/provider
-   Vector storage or vector search
-   OCR service, if an external OCR provider is used
-   SMS gateway
-   Email delivery provider, if used

Never commit private API keys, passwords, service-role keys or patient
information to GitHub.

------------------------------------------------------------------------

## System Architecture

``` text
                    PATIENT / CLINICIAN
                            |
                            v
                    REACT FRONTEND
                  TypeScript + Tailwind
                            |
                            v
                      API LAYER
                     FastAPI Backend
                            |
           +----------------+----------------+
           |                |                |
           v                v                v
      AUTH & ACCESS     HEALTH SERVICES    FILE SERVICES
           |                |                |
           v                v                v
      SUPABASE AUTH     AI / RAG LAYER    PDF / OCR
           |                |                |
           +----------------+----------------+
                            |
             +--------------+--------------+
             |              |              |
             v              v              v
         PostgreSQL     Vector Search   Supabase Storage
             |
             v
      AUDIT / NOTIFICATIONS

      CAMERA VIDEO
           |
           v
      FACE / SKIN REGION
           |
           v
      RGB SIGNAL EXTRACTION
           |
           v
      FILTERING + QUALITY CHECK
           |
           v
      HEART-RATE ESTIMATION
```

The frontend must never contain privileged database credentials. Access
to private patient data must be enforced by the backend and database
policies, not merely by hiding interface elements.

------------------------------------------------------------------------

## Repository Structure

The following is a suggested structure. Keep the actual repository
structure aligned with the code generated for this project.

``` text
sub-rosa-health-hub/
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── layouts/
│   │   ├── hooks/
│   │   ├── contexts/
│   │   ├── routes/
│   │   ├── services/
│   │   ├── styles/
│   │   ├── utils/
│   │   └── types/
│   ├── package.json
│   └── ...
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── ai/
│   │   ├── rag/
│   │   ├── document_processing/
│   │   ├── rppg/
│   │   ├── notifications/
│   │   ├── security/
│   │   └── main.py
│   ├── requirements.txt
│   └── ...
│
├── database/
│   ├── migrations/
│   ├── policies/
│   └── seed/
│
├── docs/
│   ├── architecture.md
│   ├── database.md
│   ├── api.md
│   └── setup.md
│
├── .env.example
├── .gitignore
└── README.md
```

------------------------------------------------------------------------

## Getting Started

### Prerequisites

Install the tools required by the actual project configuration:

-   Git
-   Node.js (use the version specified by the project, preferably an
    active LTS release)
-   npm, pnpm or yarn, matching the frontend lockfile
-   Python 3.11 or the version specified by the backend
-   pip and a virtual environment tool
-   A Supabase project
-   API credentials for any external services that have been integrated

Check installed versions:

``` bash
git --version
node --version
npm --version
python --version
```

### 1. Clone the Repository

``` bash
git clone https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
cd YOUR_REPOSITORY
```

Replace the URL with the actual GitHub repository URL.

### 2. Configure the Frontend

``` bash
cd frontend
npm install
```

Create a frontend environment file using the project's `.env.example`:

``` bash
cp .env.example .env
```

If the frontend uses a different package manager, follow the lockfile
and project instructions instead.

### 3. Configure the Backend

Open another terminal:

``` bash
cd backend
python -m venv .venv
```

Activate the environment.

**Windows PowerShell:**

``` powershell
.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

``` bash
source .venv/bin/activate
```

Install dependencies:

``` bash
pip install -r requirements.txt
```

Create the backend environment file:

``` bash
cp .env.example .env
```

### 4. Configure Supabase

1.  Create a Supabase project.
2.  Obtain the project URL and the appropriate public/anonymous key.
3.  Configure the frontend connection.
4.  Configure backend credentials using server-side environment
    variables.
5.  Apply the database migrations.
6.  Configure Row Level Security policies.
7.  Create private storage buckets for medical documents.
8.  Test access using separate patient and clinician accounts.

Do not use a Supabase service-role key in browser code.

### 5. Configure External AI Services

Add credentials only for providers that are actually supported by the
implementation.

Configure: - LLM provider and model - Embedding provider and model -
Vector search connection, if external - OCR service, if external

Medical reference documents must be selected from appropriate trusted
sources and stored with source metadata. Do not assume that a RAG system
is active until ingestion, retrieval and citation tests pass.

### 6. Configure SMS

If SMS functionality is implemented, configure the selected provider's
credentials and sender details in the backend environment.

Test using a controlled number and confirm the provider's actual
delivery status.

------------------------------------------------------------------------

## Environment Configuration

Create `.env.example` files that list variable names and safe
placeholder values only. The following are examples of possible
settings; use the exact names expected by the source code.

### Frontend `.env.example`

``` env
VITE_SUPABASE_URL=https://YOUR_PROJECT.supabase.co
VITE_SUPABASE_ANON_KEY=YOUR_PUBLIC_ANON_KEY
VITE_API_BASE_URL=http://localhost:8000
```

Only public client-side credentials belong in frontend variables. Never
put a service-role key or private provider secret in a `VITE_` variable.

### Backend `.env.example`

``` env
APP_ENV=development
APP_NAME=SUB ROSA Health Hub
APP_HOST=127.0.0.1
APP_PORT=8000

SUPABASE_URL=https://YOUR_PROJECT.supabase.co
SUPABASE_SERVICE_ROLE_KEY=SET_SERVER_SIDE_SECRET

LLM_PROVIDER=YOUR_PROVIDER
LLM_API_KEY=SET_SERVER_SIDE_SECRET
LLM_MODEL=YOUR_CONFIGURED_MODEL

EMBEDDING_PROVIDER=YOUR_PROVIDER
EMBEDDING_API_KEY=SET_SERVER_SIDE_SECRET
EMBEDDING_MODEL=YOUR_CONFIGURED_MODEL

VECTOR_STORE_PROVIDER=YOUR_VECTOR_STORE
VECTOR_STORE_URL=
VECTOR_STORE_API_KEY=

OCR_PROVIDER=YOUR_OCR_PROVIDER
OCR_API_KEY=

SMS_PROVIDER=YOUR_SMS_PROVIDER
SMS_API_KEY=
SMS_SENDER_ID=

CORS_ALLOWED_ORIGINS=http://localhost:5173
```

These are configuration examples, not guaranteed variable names. Keep
only variables required by the implemented code. Never commit real
credentials.

------------------------------------------------------------------------

## Database and Security Setup

The planned data model may include:

-   `profiles`
-   `patient_profiles`
-   `clinician_profiles`
-   `clinician_verifications`
-   `patient_clinician_access`
-   `symptoms`
-   `medical_histories`
-   `medical_documents`
-   `document_extractions`
-   `ai_reviews`
-   `ai_review_sources`
-   `conversations`
-   `chat_messages`
-   `heart_rate_measurements`
-   `prescriptions`
-   `prescription_summaries`
-   `health_reports`
-   `follow_up_reminders`
-   `notifications`
-   `audit_logs`

Use migrations to create and update the schema.

### Required access principles

-   Patients may access their own records.
-   Clinicians may access only records explicitly shared with or
    assigned to them.
-   Clinician and administrator privileges must not be self-granted
    through public registration.
-   Private files must be protected by storage policies.
-   Revoking access must prevent future unauthorised access.
-   Important record access and changes should be auditable.
-   Database policies must be tested directly, not only through the
    frontend.

For more details, see the project's database migrations and security
documentation.

------------------------------------------------------------------------

## Running the Application

Run the backend and frontend in separate terminals.

### Start the Backend

From the `backend/` directory, with the virtual environment activated:

``` bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If the FastAPI application uses a different module path, update the
command to match `main.py`.

Backend API:

``` text
http://localhost:8000
```

Interactive API documentation, when enabled:

``` text
http://localhost:8000/docs
```

### Start the Frontend

From the `frontend/` directory:

``` bash
npm run dev
```

Open the local URL printed by Vite, commonly:

``` text
http://localhost:5173
```

### Production Builds

Use the scripts defined in `package.json` and the deployment
instructions for the chosen hosting platform.

Typical frontend build:

``` bash
npm run build
```

Do not expose development servers directly to the public internet.
Configure HTTPS, production secrets, allowed origins, logging and secure
storage before deployment.

------------------------------------------------------------------------

## API Overview

The following endpoints describe the intended API surface. Actual routes
must be confirmed against the backend implementation.

  -------------------------------------------------------------------------------------
  Area                    Example endpoint                      Purpose
  ----------------------- ------------------------------------- -----------------------
  Patient                 `GET /api/patient/profile`            Retrieve patient
                                                                profile

  Patient                 `PUT /api/patient/profile`            Update patient profile

  Symptoms                `POST /api/symptoms`                  Save patient-reported
                                                                symptoms

  Documents               `POST /api/documents/upload`          Upload a medical
                                                                document

  Documents               `GET /api/documents`                  List authorised
                                                                documents

  Documents               `POST /api/documents/{id}/process`    Start document
                                                                processing

  AI Review               `POST /api/ai/review`                 Request an AI-assisted
                                                                review

  AI Review               `GET /api/ai/reviews/{id}`            Retrieve a review

  Assistant               `POST /api/assistant/chat`            Send a chat message

  Heart Rate              `POST /api/heart-rate/measurements`   Save a consented
                                                                measurement

  Heart Rate              `GET /api/heart-rate/history`         Retrieve measurement
                                                                history

  Prescriptions           `POST /api/prescriptions/upload`      Upload a prescription

  Reports                 `POST /api/reports/generate`          Generate a PDF report

  Clinician               `GET /api/clinician/reviews`          List authorised reviews

  Notifications           `GET /api/notifications`              Retrieve notifications
  -------------------------------------------------------------------------------------

All endpoints must validate authentication, authorisation, ownership and
input data.

------------------------------------------------------------------------

## Medical AI and RAG Design

The intended RAG pipeline is:

``` text
TRUSTED MEDICAL REFERENCES
          |
          v
DOCUMENT EXTRACTION
          |
          v
TEXT CHUNKING
          |
          v
EMBEDDINGS
          |
          v
VECTOR INDEX
          |
          v
RELEVANT PASSAGE RETRIEVAL
          |
          v
LLM WITH RETRIEVED CONTEXT
          |
          v
STRUCTURED RESPONSE + SOURCES
```

### RAG requirements

-   Use suitable trusted and appropriately licensed medical references.
-   Preserve title, publisher, date, source location and other available
    metadata.
-   Retrieve relevant passages before generating grounded answers.
-   Display citations linked to the retrieved source.
-   Do not fabricate references.
-   Distinguish source content from AI-generated interpretation.
-   Handle missing, conflicting or insufficient evidence.
-   Keep patient-specific data isolated and access-controlled.

AI output should be treated as unverified decision support, not a
diagnosis or treatment plan.

------------------------------------------------------------------------

## rPPG Heart-Rate Estimation

The intended rPPG processing pipeline is:

``` text
CAMERA VIDEO
     |
     v
FACE DETECTION
     |
     v
SKIN REGION SELECTION
     |
     v
RGB TIME-SERIES EXTRACTION
     |
     v
SIGNAL PREPROCESSING
     |
     v
NOISE / MOTION ASSESSMENT
     |
     v
PULSE FREQUENCY ESTIMATION
     |
     v
SIGNAL QUALITY CHECK
     |
     v
BPM ESTIMATE OR UNRELIABLE RESULT
```

A valid implementation must use actual camera frames and a tested
signal-processing method. It must not generate random BPM values or
present illustrative numbers as measurements.

Before making accuracy claims, evaluate the implementation against an
appropriate reference measurement device under documented conditions.
Record the limitations and test conditions.

------------------------------------------------------------------------

## Privacy and Security

The platform may handle sensitive health information. Privacy and
security must be considered throughout development.

Minimum principles:

-   Collect only information needed for the feature.
-   Obtain informed consent where required.
-   Use authentication and server-side authorisation.
-   Enforce Row Level Security.
-   Store medical documents in private storage.
-   Use secure transport (HTTPS) in deployed environments.
-   Keep secrets outside source control.
-   Validate file type, size and processing behaviour.
-   Avoid exposing health information in logs and notifications.
-   Provide appropriate data access, correction and deletion processes.
-   Use audit logs for important access and changes.
-   Avoid retaining face video or camera frames by default.
-   Document retention, deletion and third-party processing.

Deployment in India should be reviewed against applicable privacy,
data-protection and healthcare requirements. This README does not
certify legal or regulatory compliance.

------------------------------------------------------------------------

## Testing

Test the application before demonstrating or deploying it.

### Functional testing

-   [ ] Patient registration and login
-   [ ] Logout and session handling
-   [ ] Password recovery
-   [ ] Role-based route protection
-   [ ] Patient profile management
-   [ ] Symptom entry
-   [ ] Medical document upload
-   [ ] Document validation and extraction
-   [ ] AI review generation
-   [ ] RAG retrieval and source citations
-   [ ] Multilingual assistant
-   [ ] Camera permission and live preview
-   [ ] Face/skin-region tracking
-   [ ] rPPG signal quality assessment
-   [ ] Unreliable signal handling
-   [ ] Measurement history
-   [ ] Prescription summary
-   [ ] PDF report generation
-   [ ] Clinician review and comments
-   [ ] Follow-up notification status

### Security testing

-   [ ] Patient A cannot access Patient B's records.
-   [ ] Unauthorised clinicians cannot access patient records.
-   [ ] Public users cannot grant themselves clinician or administrator
    privileges.
-   [ ] Private storage files cannot be accessed without authorisation.
-   [ ] API endpoints enforce ownership and role permissions.
-   [ ] Secrets are not exposed in frontend bundles or Git history.
-   [ ] File uploads are validated.
-   [ ] Access revocation is enforced.

### UI testing

-   [ ] Desktop layout
-   [ ] Tablet layout
-   [ ] Mobile layout
-   [ ] Loading states
-   [ ] Empty states
-   [ ] Error states
-   [ ] Form validation
-   [ ] Keyboard accessibility
-   [ ] Readable text and colour contrast

Use the actual test commands defined in the project. Document any
untested or unavailable integration honestly.

------------------------------------------------------------------------

## Current Status and Limitations

SUB ROSA Health Hub is a student innovation project. Its intended
architecture and feature set do not imply that every feature is already
implemented, integrated or clinically validated.

Before publishing a release, update this section with the actual state
of the repository.

Suggested status categories:

-   **Implemented:** Built and tested in the current version.
-   **Partially implemented:** Some functionality exists, but the
    complete workflow is not available.
-   **Requires configuration:** Code exists but needs an API key,
    provider account or deployment setting.
-   **Planned:** Not yet implemented.
-   **Requires validation:** Needs appropriate technical, clinical,
    privacy or security evaluation.

Important limitations to document:

1.  AI summaries may be incomplete or incorrect.
2.  RAG quality depends on the sources and retrieval configuration.
3.  OCR may misread medical text, numbers and handwriting.
4.  rPPG accuracy depends on capture conditions and device quality.
5.  No clinical diagnosis or treatment decision should be based solely
    on this prototype.
6.  External AI, OCR and SMS services may require separate credentials
    and incur charges.
7.  Production use requires additional security, privacy, reliability
    and clinical evaluation.

------------------------------------------------------------------------

## Roadmap

Potential future development:

-   [ ] Complete patient and clinician workflows.
-   [ ] Improve medical document extraction.
-   [ ] Expand trusted medical reference collections.
-   [ ] Improve RAG evaluation and citation quality.
-   [ ] Expand Telugu and Hindi language support.
-   [ ] Evaluate rPPG performance across devices and capture conditions.
-   [ ] Add validated wearable integrations where appropriate.
-   [ ] Add supported blood-pressure and pulse-oximeter integrations.
-   [ ] Improve consent and patient-controlled sharing.
-   [ ] Complete security and privacy assessment.
-   [ ] Conduct appropriate clinical validation before making clinical
    claims.

Future IoT integrations must use suitable devices and validated data
pathways. Device readings must not be assumed to be clinically reliable
merely because they are connected.

------------------------------------------------------------------------

## Contributing

Contributions, suggestions and bug reports are welcome.

1.  Fork the repository.

2.  Create a feature branch:

    ``` bash
    git checkout -b feature/your-feature-name
    ```

3.  Make focused changes.

4.  Run relevant tests and checks.

5.  Commit your changes:

    ``` bash
    git commit -m "Add: describe your change"
    ```

6.  Push your branch:

    ``` bash
    git push origin feature/your-feature-name
    ```

7.  Open a Pull Request describing the changes and tests.

Please do not submit real patient records, identifiable medical
documents, API keys or other confidential information in issues, pull
requests, screenshots or test fixtures.

------------------------------------------------------------------------

## Team

**TEAM SUB ROSA**\
**MVGR College of Engineering**

Project: Medical Care -- Health and Healing

A student innovation project focused on earlier health attention,
organised patient information and easier everyday monitoring.

------------------------------------------------------------------------

## License

No open-source license has been specified for this repository yet.

Before making the repository publicly reusable, the project owners
should choose and add an appropriate `LICENSE` file. Until then, do not
assume that the code or project materials may be copied, modified or
redistributed.

------------------------------------------------------------------------

## Acknowledgement

SUB ROSA Health Hub is developed as a student healthcare innovation
project. The project brings together AI-assisted information review,
medical knowledge retrieval, camera-based pulse estimation and
patient-support workflows under one connected platform.

**SUB ROSA --- Health and Healing.**
