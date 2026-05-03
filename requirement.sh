#!/bin/bash
set -e

GREEN="\033[0;32m"
YELLOW="\033[1;33m"
RED="\033[0;31m"
NC="\033[0m"

log()  { echo -e "${GREEN}[✓]${NC} $1"; }
warn() { echo -e "${YELLOW}[!]${NC} $1"; }
fail() { echo -e "${RED}[✗]${NC} $1"; exit 1; }

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}  Himel GF Deploy - Setup Script${NC}"
echo -e "${GREEN}========================================${NC}"

# ── Detect OS ───────────────────────────────────────────────────────────────────
if [ -f /etc/os-release ]; then
    . /etc/os-release
    OS=$ID
else
    fail "Cannot detect OS"
fi
log "Detected OS: $OS"

# ── Install Python & pip ────────────────────────────────────────────────────────
log "Checking Python3 and pip..."
if ! command -v python3 &>/dev/null; then
    warn "Python3 not found. Installing..."
    case $OS in
        fedora|rhel|centos) sudo dnf install -y python3 python3-pip ;;
        ubuntu|debian)      sudo apt update && sudo apt install -y python3 python3-pip ;;
        arch)               sudo pacman -Syu --noconfirm python python-pip ;;
        *)                  fail "Unsupported OS: $OS" ;;
    esac
fi
log "Python3: $(python3 --version)"

if ! command -v pip3 &>/dev/null; then
    warn "pip3 not found. Installing..."
    case $OS in
        fedora|rhel|centos) sudo dnf install -y python3-pip ;;
        ubuntu|debian)      sudo apt install -y python3-pip ;;
        arch)               sudo pacman -Syu --noconfirm python-pip ;;
    esac
fi
log "pip3: $(pip3 --version)"

# ── Install Ollama (service) ───────────────────────────────────────────────────
log "Checking Ollama..."
if ! command -v ollama &>/dev/null; then
    warn "Ollama not found. Installing..."
    curl -fsSL https://ollama.com/install.sh | sh
else
    log "Ollama already installed: $(ollama --version 2>/dev/null || echo 'unknown')"
fi

# ── Start Ollama service ────────────────────────────────────────────────────────
log "Ensuring Ollama service is running..."
if ! pgrep -x "ollama" >/dev/null; then
    warn "Starting Ollama in background..."
    nohup ollama serve >/tmp/ollama.log 2>&1 &
    sleep 3
    log "Ollama started (PID: $(pgrep -x ollama))"
else
    log "Ollama is already running"
fi

# ── Pull Ollama models ──────────────────────────────────────────────────────────
log "Pulling required Ollama models..."
MODELS=("gemma4:31b-cloud" "moondream")
for model in "${MODELS[@]}"; do
    if ollama list 2>/dev/null | grep -q "$model"; then
        log "Model '$model' already pulled"
    else
        warn "Pulling model: $model (this may take a while)..."
        ollama pull "$model" || warn "Failed to pull $model — you can pull it manually later"
    fi
done

# ── Install Python packages ────────────────────────────────────────────────────
log "Installing Python packages..."
pip3 install --upgrade pip
pip3 install fastapi uvicorn jinja2 python-multipart ollama youtube-transcript-api aiofiles

# ── Create required directories ─────────────────────────────────────────────────
log "Creating required directories..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$SCRIPT_DIR/static/uploads"
mkdir -p "$SCRIPT_DIR/static/generated"
log "Directories created"

# ── Done ───────────────────────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}  Setup Complete!${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
log "To start the server, run:"
echo "  cd $SCRIPT_DIR"
echo "  python3 main.py"
echo ""
log "Or with uvicorn directly:"
echo "  uvicorn main:app --host 0.0.0.0 --port 5069"
echo ""
