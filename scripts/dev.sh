#!/usr/bin/env bash
# =============================================================================
# ADITYA — Development Startup Script
# Branch: feat/local-ai-aditya
# =============================================================================
# REQUIRED:  Ollama (port 11434) + ADITYA backend (port 8123)
# OPTIONAL:  FreeLLMAPI gateway (port 3001) — pass --gateway to enable
#            OmniRoute (port 3000)          — pass --omniroute to enable
#
# Usage:
#   ./scripts/dev.sh               # starts ADITYA only (Ollama + backend)
#   ./scripts/dev.sh --gateway     # + FreeLLMAPI on port 3001
#   ./scripts/dev.sh --omniroute   # + OmniRoute on port 3000
#   ./scripts/dev.sh --all         # all optional services
#
# ADITYA has NO separate frontend process — the FastAPI backend serves
# index.html + /src + /public directly at http://localhost:8123
# =============================================================================
set -euo pipefail

ADITYA_DIR="$(cd "$(dirname "$0")/.." && pwd)"
RESEARCH_DIR="$HOME/Desktop/ADITYA-OPEN-SOURCE-RESEARCH"

GATEWAY=false
OMNIROUTE=false

for arg in "$@"; do
  case "$arg" in
    --gateway)   GATEWAY=true ;;
    --omniroute) OMNIROUTE=true ;;
    --all)       GATEWAY=true; OMNIROUTE=true ;;
    --help|-h)
      sed -n '/^# Usage/,/^# ====/p' "$0"
      exit 0
      ;;
  esac
done

# ─── Helpers ──────────────────────────────────────────────────────────────────
port_in_use() { lsof -i TCP:"$1" -n -P 2>/dev/null | grep -q LISTEN; }
pid_on_port() { lsof -ti TCP:"$1" -n -P 2>/dev/null | head -1; }
wait_for_port() {
  local port="$1" label="$2" tries=0
  while ! port_in_use "$port" && [ $tries -lt 20 ]; do
    sleep 0.5; tries=$((tries+1))
  done
  port_in_use "$port" && echo "  ✅ $label is up on :$port" \
                      || echo "  ❌ $label failed to start on :$port"
}

echo ""
echo "╔══════════════════════════════════════════════╗"
echo "║   ADITYA  — Development Environment          ║"
echo "╚══════════════════════════════════════════════╝"
echo ""

# ─── 1. Ollama (must be started manually — it's a background macOS service) ───
echo "▶ Checking Ollama (port 11434)…"
if curl -sf http://localhost:11434/api/version > /dev/null 2>&1; then
  OLLAMA_VER=$(curl -sf http://localhost:11434/api/version | python3 -c "import sys,json;print(json.load(sys.stdin)['version'])" 2>/dev/null || echo "unknown")
  echo "  ✅ Ollama $OLLAMA_VER is running"
else
  echo "  ❌ Ollama is NOT running"
  echo "     → Start it with: ollama serve"
  echo "     Then re-run this script."
  exit 1
fi

# ─── 2. ADITYA backend — port 8123 ───────────────────────────────────────────
echo ""
echo "▶ Starting ADITYA backend (port 8123)…"
if port_in_use 8123; then
  echo "  ℹ  Port 8123 already in use — skipping launch (backend already running)"
else
  UVICORN_BIN="uvicorn"
  if [ -x "$ADITYA_DIR/.venv/bin/uvicorn" ]; then
    UVICORN_BIN="$ADITYA_DIR/.venv/bin/uvicorn"
  fi
  (cd "$ADITYA_DIR" && "$UVICORN_BIN" app.main:app \
      --app-dir backend \
      --host 127.0.0.1 \
      --port 8123 \
      --reload \
      --log-level info \
      > /tmp/aditya_backend.log 2>&1) &
  wait_for_port 8123 "ADITYA backend"
fi

# ─── 3. FreeLLMAPI (optional, port 3001) ─────────────────────────────────────
if [ "$GATEWAY" = true ]; then
  echo ""
  echo "▶ Starting FreeLLMAPI gateway (port 3001)…"
  if port_in_use 3001; then
    echo "  ℹ  Port 3001 already in use — skipping launch (FreeLLMAPI already running)"
  else
    FREEAPI_DIR="$RESEARCH_DIR/freellmapi/server"
    if [ ! -f "$FREEAPI_DIR/dist/index.js" ]; then
      echo "  ⚠  FreeLLMAPI not built — run: cd $FREEAPI_DIR && npm run build"
    else
      (cd "$FREEAPI_DIR" && node dist/index.js > /tmp/freellmapi.log 2>&1) &
      wait_for_port 3001 "FreeLLMAPI"
    fi
  fi
fi

# ─── 4. OmniRoute (optional, port 3000) ──────────────────────────────────────
if [ "$OMNIROUTE" = true ]; then
  echo ""
  echo "▶ Starting OmniRoute (port 3000)…"
  echo "  ⚠  Note: OmniRoute does NOT support local Ollama routing."
  if port_in_use 3000; then
    echo "  ℹ  Port 3000 already in use — skipping launch (OmniRoute already running)"
  else
    OMNI_DIR="$RESEARCH_DIR/omniroute"
    if [ ! -d "$OMNI_DIR/.next" ]; then
      echo "  ⚠  OmniRoute not built — run: cd $OMNI_DIR && npm run build"
    else
      (cd "$OMNI_DIR" && npm run start > /tmp/omniroute.log 2>&1) &
      wait_for_port 3000 "OmniRoute"
    fi
  fi
fi

# ─── Health report ────────────────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo " Health Status"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

check_service() {
  local label="$1" url="$2" enabled="${3:-true}"
  if [ "$enabled" = "false" ]; then
    echo "  ⬜ $label — not started (optional)"
    return
  fi
  if curl -sf "$url" > /dev/null 2>&1; then
    echo "  ✅ $label — $url"
  else
    echo "  ❌ $label — $url (not responding)"
  fi
}

check_service "Ollama           " "http://localhost:11434/api/version"
check_service "ADITYA backend   " "http://localhost:8123/"
check_service "FreeLLMAPI       " "http://localhost:3001/v1/models" "$GATEWAY"
check_service "OmniRoute        " "http://localhost:3000/api/health" "$OMNIROUTE"

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo " Quick reference"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  🌐 ADITYA app      →  http://localhost:8123"
echo "  📖 API docs        →  http://localhost:8123/docs"
echo "  🤖 Ollama API      →  http://localhost:11434"
if [ "$GATEWAY" = true ]; then
  echo "  🔀 FreeLLMAPI      →  http://localhost:3001/v1"
fi
if [ "$OMNIROUTE" = true ]; then
  echo "  🔀 OmniRoute       →  http://localhost:3000/v1"
fi
echo ""
echo "  Logs:"
echo "    Backend:      tail -f /tmp/aditya_backend.log"
[ "$GATEWAY" = true ]    && echo "    FreeLLMAPI:   tail -f /tmp/freellmapi.log"
[ "$OMNIROUTE" = true ]  && echo "    OmniRoute:    tail -f /tmp/omniroute.log"
echo ""
echo "  Stop all:  pkill -f 'uvicorn app.main:app'"
[ "$GATEWAY" = true ]    && echo "              pkill -f 'freellmapi/server/dist/index.js'"
[ "$OMNIROUTE" = true ]  && echo "              pkill -f 'omniroute'"
echo ""
echo "✅ Ready — open http://localhost:8123 to use ADITYA"
echo ""
