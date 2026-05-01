#!/usr/bin/env bash
# ============================================================================
# LocalPilot Setup Script
# One-command setup for the entire LocalPilot system
# ============================================================================
set -euo pipefail

# ── Color helpers ────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'

banner() { echo -e "\n${BOLD}${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"; echo -e "${BOLD}${CYAN}  🤖 LocalPilot Setup${NC}"; echo -e "${BOLD}${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}\n"; }
step()   { echo -e "\n${BOLD}${GREEN}[STEP]${NC} $1"; }
warn()   { echo -e "${YELLOW}[WARN]${NC} $1"; }
error()  { echo -e "${RED}[ERROR]${NC} $1" >&2; exit 1; }
ok()     { echo -e "${GREEN}[OK]${NC} $1"; }

banner

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
SERVER_DIR="$SCRIPT_DIR"
VSCODE_DIR="$ROOT_DIR/localpilot-vscode"

# ── Check prerequisites ──────────────────────────────────────────────────────
step "Checking prerequisites..."

# Python 3.11+
if ! command -v python3 &>/dev/null; then
    error "Python 3 is not installed. Install from https://python.org"
fi
PYTHON_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
PYTHON_MAJOR=$(echo "$PYTHON_VERSION" | cut -d. -f1)
PYTHON_MINOR=$(echo "$PYTHON_VERSION" | cut -d. -f2)
if [[ "$PYTHON_MAJOR" -lt 3 ]] || [[ "$PYTHON_MAJOR" -eq 3 && "$PYTHON_MINOR" -lt 11 ]]; then
    error "Python 3.11+ required. Found: $PYTHON_VERSION"
fi
ok "Python $PYTHON_VERSION ✓"

# Node.js 18+
if ! command -v node &>/dev/null; then
    warn "Node.js not found. VS Code extension will NOT be compiled. Install from https://nodejs.org"
    HAS_NODE=false
else
    NODE_VERSION=$(node --version | sed 's/v//')
    NODE_MAJOR=$(echo "$NODE_VERSION" | cut -d. -f1)
    if [[ "$NODE_MAJOR" -lt 18 ]]; then
        warn "Node.js 18+ recommended. Found: $NODE_VERSION"
    else
        ok "Node.js $NODE_VERSION ✓"
    fi
    HAS_NODE=true
fi

# Ollama
if ! command -v ollama &>/dev/null; then
    warn "Ollama not found. Install from https://ollama.ai"
    warn "After installing, run: ollama pull codellama:13b-code && ollama pull codellama:13b-instruct"
    HAS_OLLAMA=false
else
    ok "Ollama ✓"
    HAS_OLLAMA=true
fi

# ── Detect RAM & choose model ────────────────────────────────────────────────
step "Detecting system resources..."
if [[ "$(uname)" == "Darwin" ]]; then
    RAM_BYTES=$(sysctl -n hw.memsize)
    RAM_GB=$((RAM_BYTES / 1024 / 1024 / 1024))
else
    RAM_GB=$(awk '/MemTotal/ {printf "%.0f", $2/1024/1024}' /proc/meminfo)
fi

echo -e "  System RAM: ${BOLD}${RAM_GB} GB${NC}"

if [[ "$RAM_GB" -ge 16 ]]; then
    COMPLETE_MODEL="codellama:13b-code"
    CHAT_MODEL="codellama:13b-instruct"
    echo -e "  Selected model: ${BOLD}${GREEN}CodeLlama 13B${NC} (recommended for your system)"
else
    COMPLETE_MODEL="codellama:7b-code"
    CHAT_MODEL="codellama:7b-instruct"
    echo -e "  Selected model: ${BOLD}${YELLOW}CodeLlama 7B${NC} (optimized for <16GB RAM)"
fi

# ── Create .env from .env.example ────────────────────────────────────────────
step "Creating .env configuration..."
if [[ ! -f "$SERVER_DIR/.env" ]]; then
    cp "$SERVER_DIR/.env.example" "$SERVER_DIR/.env"
    # Patch model names based on RAM detection
    sed -i.bak "s|OLLAMA_COMPLETE_MODEL=.*|OLLAMA_COMPLETE_MODEL=$COMPLETE_MODEL|" "$SERVER_DIR/.env"
    sed -i.bak "s|OLLAMA_CHAT_MODEL=.*|OLLAMA_CHAT_MODEL=$CHAT_MODEL|" "$SERVER_DIR/.env"
    rm -f "$SERVER_DIR/.env.bak"
    ok ".env created with model: $COMPLETE_MODEL"
else
    ok ".env already exists, skipping."
fi

# ── Install Python dependencies ───────────────────────────────────────────────
step "Installing Python dependencies (this may take a few minutes)..."
cd "$SERVER_DIR"
python3 -m pip install --upgrade pip --quiet
python3 -m pip install -e ".[dev]" --quiet
ok "Python dependencies installed."

# ── Download embedding model ─────────────────────────────────────────────────
step "Pre-downloading code embedding model (runs once, ~500MB)..."
python3 -c "
from sentence_transformers import SentenceTransformer
print('  Downloading nomic-ai/nomic-embed-code-v1.5...')
SentenceTransformer('nomic-ai/nomic-embed-code-v1.5')
print('  Embedding model ready.')
"
ok "Embedding model downloaded."

# ── Pull Ollama models ────────────────────────────────────────────────────────
if [[ "$HAS_OLLAMA" == true ]]; then
    step "Pulling Ollama models (this may take a while on first run)..."
    ollama pull "$COMPLETE_MODEL" && ok "$COMPLETE_MODEL pulled."
    ollama pull "$CHAT_MODEL" && ok "$CHAT_MODEL pulled."
fi

# ── Build VS Code extension ───────────────────────────────────────────────────
if [[ "$HAS_NODE" == true ]] && [[ -d "$VSCODE_DIR" ]]; then
    step "Building VS Code extension..."
    cd "$VSCODE_DIR"
    npm install --silent
    npm run compile
    ok "VS Code extension compiled. Install it via: code --install-extension localpilot-vscode-1.0.0.vsix"
fi

# ── Done ──────────────────────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${BOLD}${GREEN}  ✅ LocalPilot Setup Complete!${NC}"
echo -e "${BOLD}${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""
echo -e "  ${BOLD}Next Steps:${NC}"
echo -e "  1. ${CYAN}cd localpilot-server && make start${NC}   — Start the API server"
echo -e "  2. ${CYAN}make index WORKSPACE=/your/project${NC}    — Index your codebase"
echo -e "  3. Open VS Code → Extensions → Install LocalPilot"
echo ""
