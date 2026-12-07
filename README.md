# SUB ROSA — Healthcare Innovation Workspace

> **Team SUB ROSA • MVGR College of Engineering**  
> Prototype decision-support, Master Patient Profile, contactless rPPG, and Grok-ready multilingual voice/RAG workspace. Not a diagnostic device or substitute for qualified clinical care.

## Quick Start
1. Create `.env` from `.env.example` and optionally set `XAI_API_KEY` for live Grok Voice 3.0 (`wss://api.x.ai/v1/realtime`).
2. Start the FastAPI + static server using the local virtual environment:

```sh
.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8123
```

3. Open `http://localhost:8123`.

### Demo Credentials (Synthetic Data)
- **Patient:** `demo.patient@subrosa.example` / `demo123`
- **Clinician:** `dr.rao@subrosa.example` / `demo123`
- **Caregiver:** `caregiver.meera@subrosa.example` / `demo123`

## Automated Verification
```sh
.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v
node --test tests/test_frontend_modules.mjs
```
