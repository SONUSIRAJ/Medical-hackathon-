from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.routers.api import router as api_router
from app.routers.profile_api import router as profile_router
from app.routers.voice_api import router as voice_router
from app.routers.prescription_scanner_api import router as scanner_router
from app.routers.lab_report_api import router as lab_router

ROOT_DIR = Path(__file__).resolve().parents[2]

app = FastAPI(
    title="SUB ROSA Healthcare Innovation API",
    version="0.4.0",
    description="Unified Master Patient Profile, Clinical Review, rPPG, Qdrant RAG, and Grok Realtime Voice backend.",
)

allowed_origins = [o.strip() for o in settings.allowed_origins.split(",") if o.strip()]
lan_origin_regex = (
    r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)(:\d+)?$"
    if settings.app_env != "production"
    else None
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=lan_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def disable_dev_static_cache(request: Request, call_next):
    response = await call_next(request)
    if settings.app_env != "production" and not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response

app.include_router(api_router)
app.include_router(profile_router)
app.include_router(voice_router)
app.include_router(scanner_router)
app.include_router(lab_router)

if (ROOT_DIR / "src").exists():
    app.mount("/src", StaticFiles(directory=str(ROOT_DIR / "src")), name="src")
if (ROOT_DIR / "public").exists():
    app.mount("/public", StaticFiles(directory=str(ROOT_DIR / "public")), name="public")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(str(ROOT_DIR / "index.html"))
