# 🤖 LocalPilot — Local AI Code Assistant

> **A fully private, local GitHub Copilot alternative powered by CodeLlama.**  
> Your code never leaves your machine. Zero cloud. Zero subscription.

![LocalPilot Banner](assets/banner.png)

## ✨ Features

| Feature | Description |
|---|---|
| **Inline Completions** | Ghost text as you type — 400ms debounced, streaming |
| **Explain Code** | Select any code → get a step-by-step explanation |
| **Generate Tests** | Select a function → get comprehensive pytest tests |
| **Refactor** | Select code + describe instruction → see refactored version |
| **Codebase Indexing** | Semantic (Qdrant) + keyword (BM25) search over your entire repo |
| **Git Context** | Includes recent commit diffs in every completion |
| **100% Local** | Runs via Ollama + CodeLlama. Nothing ever goes to the cloud |

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+
- [Ollama](https://ollama.ai) — install from https://ollama.ai
- VS Code 1.85+

### One-Command Setup

```bash
git clone <repo> && cd localpilot/localpilot-server
chmod +x setup.sh && ./setup.sh
```

The setup script automatically:
- Detects your RAM → picks CodeLlama 13B (≥16GB) or 7B (<16GB)
- Downloads code embedding model (~500MB, one-time)
- Pulls Ollama models
- Compiles the VS Code extension

### Manual Setup

```bash
# 1. Install server deps
cd localpilot-server
pip install -e ".[dev]"

# 2. Start Ollama models
ollama pull codellama:13b-code
ollama pull codellama:13b-instruct

# 3. Start the server
make start

# 4. Index your project
make index WORKSPACE=/path/to/your/project

# 5. Install VS Code extension
cd ../localpilot-vscode
npm install && npm run compile
# Then open VS Code → Install from VSIX
```

## 🏗 Architecture

```
VS Code Extension (TypeScript)
    │
    ├── InlineCompletionProvider  → ghost text (400ms debounced)
    ├── ChatPanel WebView         → streaming markdown responses
    ├── Commands: Explain / Tests / Refactor
    └── File save → incremental re-index
    │
    ▼  HTTP/SSE  →  localhost:8765
FastAPI Server (Python)
    │
    ├── POST /v1/complete        → FIM code completion (SSE)
    ├── POST /v1/explain         → explain code (SSE)
    ├── POST /v1/generate-tests  → pytest tests (SSE)
    ├── POST /v1/refactor        → refactor code (SSE)
    ├── POST /v1/index           → full workspace index
    ├── POST /v1/index/file      → incremental file re-index
    └── GET  /v1/health          → Ollama + index status
    │
    ├── Codebase Index
    │   ├── tree-sitter     → Python AST (functions, classes, imports)
    │   ├── nomic-embed-code → 768-dim code vectors
    │   ├── Qdrant (local)  → vector similarity search
    │   └── BM25            → keyword / symbol search
    │
    └── Ollama (local)
        ├── codellama:13b-code      → FIM completions
        └── codellama:13b-instruct  → chat (explain/test/refactor)
```

## ⌨ Keyboard Shortcuts

| Action | Mac | Windows/Linux |
|---|---|---|
| Explain Selection | `⌘⇧E` | `Ctrl+Shift+E` |
| Generate Tests | `⌘⇧T` | `Ctrl+Shift+T` |
| Refactor | `⌘⇧R` | `Ctrl+Shift+R` |

Right-click context menu also available.

## ⚙ Configuration

In VS Code Settings (`Cmd+,` → search "LocalPilot"):

| Setting | Default | Description |
|---|---|---|
| `localpilot.serverUrl` | `http://127.0.0.1:8765` | API server URL |
| `localpilot.enabled` | `true` | Enable/disable completions |
| `localpilot.debounceMs` | `400` | Typing debounce delay |
| `localpilot.maxCompletionTokens` | `256` | Max completion length |
| `localpilot.enabledLanguages` | `["python"]` | Languages for completions |

## 🔧 Development

```bash
# Server
cd localpilot-server
make start          # Start with hot reload
make test           # Run pytest (23 tests)
make lint           # Ruff lint
make index WORKSPACE=.  # Index current directory

# VS Code Extension
cd localpilot-vscode
npm run watch       # TypeScript watch mode
# F5 in VS Code → Extension Development Host
```

## 📡 API Reference

All endpoints at `http://127.0.0.1:8765`. See interactive docs at `/docs`.

| Method | Path | Description |
|---|---|---|
| POST | `/v1/complete` | Stream inline completion |
| POST | `/v1/explain` | Stream code explanation |
| POST | `/v1/generate-tests` | Stream test generation |
| POST | `/v1/refactor` | Stream code refactoring |
| POST | `/v1/index` | Start workspace indexing |
| POST | `/v1/index/file` | Re-index single file |
| GET | `/v1/health` | Server health + index stats |
| GET | `/docs` | Swagger UI |

## 🔒 Privacy

- **Zero telemetry** — no analytics, no crash reports
- **Fully local** — Ollama runs on your machine
- **No API keys** — completely free to run
- **Your code stays yours** — nothing is sent to any external server

## License

MIT
