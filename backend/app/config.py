from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_env: str = "development"
    allowed_origins: str = (
        "http://localhost:8123,http://127.0.0.1:8123,"
        "https://localhost:8123,https://127.0.0.1:8123,"
        "http://localhost:5173,http://127.0.0.1:5173,"
        "https://localhost:5173,https://127.0.0.1:5173,"
        "http://192.168.0.100:8123,http://192.168.0.100:5173,"
        "http://192.168.0.100,"
        "https://192.168.0.100:8123,https://192.168.0.100:5173,https://192.168.0.100"
    )
    session_secret: str = ""

    # Local-first Ollama AI Configuration (Zero Paid API Spending)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:4b"
    ollama_embed_model: str = "nomic-embed-text"
    ollama_context_length: int = 8192
    ollama_num_parallel: int = 1
    ollama_timeout_seconds: float = 180.0
    ollama_max_retries: int = 2
    ollama_disable_thinking: bool = True

    # Cloud AI Providers (Explicitly Disabled by Default)
    cloud_ai_enabled: bool = False
    xai_api_key: str = ""
    grok_voice_model: str = "grok-voice-latest"

    # Groq Cloud Inference (opt-in; requires cloud_ai_enabled=True, groq_enabled=True, and GROQ_API_KEY)
    # Sign up: https://console.groq.com/keys
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    groq_enabled: bool = False  # Set True in .env alongside CLOUD_AI_ENABLED=true

    qdrant_path: str = str(ROOT_DIR / "backend" / "runtime_data" / "qdrant_local")
    qdrant_url: str = ""

    # ── Prescription Scanner Module ───────────────────────────────────────── #
    scanner_enable_htr: bool = False          # Enable TrOCR for handwriting (downloads ~400 MB on first use)
    scanner_min_quality_score: float = 40.0  # Block uploads below this quality score
    scanner_warn_quality_score: float = 65.0 # Apply enhanced preprocessing below this score
    scanner_auto_verify_threshold: float = 0.92  # Drug match score for auto-verification
    scanner_max_upload_mb: int = 10          # Maximum upload file size in MB

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        extra="ignore",
    )


settings = Settings()
