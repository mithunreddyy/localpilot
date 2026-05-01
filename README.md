# 🤖 LocalPilot — Local AI Code Assistant

> **A fully private, production-grade GitHub Copilot alternative powered by Ollama + CodeLlama.**
> Your code never leaves your machine. Zero cloud. Zero subscription. Zero API keys.

---

## Table of Contents

- [What is LocalPilot?](#what-is-localpilot)
- [Features](#features)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Manual Setup](#manual-setup)
- [Configuration](#configuration)
- [API Reference](#api-reference)
- [VS Code Extension](#vs-code-extension)
- [Keyboard Shortcuts](#keyboard-shortcuts)
- [Development](#development)
- [Testing](#testing)
- [How It Works (Deep Dive)](#how-it-works-deep-dive)
- [Privacy](#privacy)
- [License](#license)

---

## What is LocalPilot?

LocalPilot is a **fully self-hosted, privacy-first AI coding assistant** that runs entirely on your local machine. It mirrors the capabilities of GitHub Copilot — inline completions, chat, code explanations, test generation, bug fixing, refactoring, code reviews, docstring generation, type annotation, and more — with **zero data leaving your machine**.

It is built in two parts:
1. **`localpilot-server`** — A Python/FastAPI backend that orchestrates Ollama LLMs, a Qdrant vector database, and a BM25 keyword index for semantic codebase search.
2. **`localpilot-vscode`** — A TypeScript VS Code extension that provides the inline ghost-text UI, a streaming chat panel, and all command integrations.

---

## Features

| Feature | Description |
|---|---|
| **Inline Completions** | Ghost text as you type — 400 ms debounced, streamed token-by-token via SSE |
| **FIM (Fill-in-the-Middle)** | Uses CodeLlama's native `<PRE>`, `<SUF>`, `<MID>` tokens for context-aware completions |
| **Chat Panel** | Streaming markdown WebView panel with full conversation history |
| **Explain Code** | Select any code → get a structured step-by-step explanation |
| **Generate Tests** | Select a function → get comprehensive `pytest` unit tests |
| **Refactor** | Select code + describe instruction → see refactored version |
| **Fix Bug** | Select broken code + paste error message → get a corrected version with inline change comments |
| **Code Review** | Structured review with 🐛 Bugs, ⚡ Performance, 🔒 Security, 🧹 Style categories and severity levels |
| **Generate Docstring** | Add Google/NumPy/Sphinx-style docstrings to any function or class |
| **Add Type Hints** | Annotate any Python code with modern 3.10+ type syntax |
| **Find Issues** | Static analysis-style scan for bugs, logic errors, and code smells |
| **Commit Message** | Generates a Conventional Commits-spec message from your current git diff |
| **Codebase Indexing** | Semantic (Qdrant) + keyword (BM25) hybrid search over your entire repo |
| **Git Context** | Injects recent commit diffs into every completion for project-aware suggestions |
| **Incremental Re-index** | File save in VS Code triggers automatic re-indexing of just that file |
| **100% Local** | Runs via Ollama. Nothing is ever sent to any cloud service |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                  VS Code Extension (TypeScript)                  │
│                                                                  │
│  ┌──────────────────────┐   ┌───────────────────────────────┐   │
│  │ InlineCompletion     │   │  Chat WebView Panel           │   │
│  │ Provider             │   │  (streaming markdown)         │   │
│  │ (400ms debounced)    │   └───────────────────────────────┘   │
│  └──────────────────────┘                                        │
│                                                                  │
│  Commands: Explain · Tests · Refactor · Fix · Review ·           │
│            Docstring · Types · Issues · Commit Message           │
│                                                                  │
│  File save → incremental re-index trigger                        │
└───────────────────────┬─────────────────────────────────────────┘
                        │  HTTP / Server-Sent Events (SSE)
                        │  localhost:8765
┌───────────────────────▼─────────────────────────────────────────┐
│                  FastAPI Server (Python)                          │
│                                                                  │
│  POST /v1/complete        → FIM streaming completion             │
│  POST /v1/chat            → streaming chat (explain/test/etc.)   │
│  POST /v1/index           → full workspace index                 │
│  POST /v1/index/file      → incremental single-file re-index     │
│  GET  /v1/health          → Ollama + index status                │
│  GET  /docs               → Swagger UI                           │
│                                                                  │
│  ┌───────────────────────┐   ┌──────────────────────────────┐   │
│  │   Context Builder     │   │      LLM Layer               │   │
│  │  - Qdrant vector search│  │  - Ollama streaming client   │   │
│  │  - BM25 keyword search │  │  - FIM prompt builder        │   │
│  │  - Git diff injector   │  │  - Centralized prompt library│   │
│  │  - Token budget mgmt   │  └──────────────────────────────┘   │
│  └───────────────────────┘                                        │
│                                                                  │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │                   Indexer Pipeline                        │   │
│  │  tree-sitter (AST) → nomic-embed-code → Qdrant + BM25   │   │
│  └──────────────────────────────────────────────────────────┘   │
└──────────────────┬──────────────────────────────────────────────┘
                   │
        ┌──────────▼──────────┐
        │   Ollama (local)    │
        │  codellama:13b-code │  ← FIM completions
        │  codellama:13b-inst │  ← chat / explain / tests
        └─────────────────────┘
```

---

## Tech Stack

### Backend (`localpilot-server`)

| Layer | Technology | Purpose |
|---|---|---|
| **Web Framework** | [FastAPI](https://fastapi.tiangolo.com/) `>=0.111` | Async REST API + auto Swagger docs |
| **ASGI Server** | [Uvicorn](https://www.uvicorn.org/) `>=0.29` | High-performance async server |
| **Streaming** | [sse-starlette](https://github.com/sysid/sse-starlette) `>=2.1` | Server-Sent Events for token streaming |
| **HTTP Client** | [httpx](https://www.python-httpx.org/) `>=0.27` | Async HTTP calls to Ollama API |
| **Settings** | [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) `>=2.2` | Type-safe config from `.env` |
| **Data Validation** | [Pydantic v2](https://docs.pydantic.dev/) `>=2.7` | Request/response schema validation |
| **Code Parsing** | [tree-sitter](https://tree-sitter.github.io/tree-sitter/) `>=0.22` | Robust Python AST parsing |
| **Code Embeddings** | [sentence-transformers](https://www.sbert.net/) `>=3.0` | Generates 768-dim code vectors |
| **Embedding Model** | `nomic-ai/nomic-embed-code-v1.5` | State-of-the-art code embedding |
| **ML Framework** | [PyTorch](https://pytorch.org/) `>=2.3` | Inference backend for embeddings |
| **Vector Database** | [Qdrant](https://qdrant.tech/) `>=1.9` (local, on-disk) | Semantic similarity search |
| **Keyword Search** | [rank-bm25](https://github.com/dorianbrown/rank_bm25) `>=0.2` | BM25 symbol/keyword index |
| **Git Integration** | [GitPython](https://gitpython.readthedocs.io/) `>=3.1` | Reads recent commit diffs for context |
| **Token Counting** | [tiktoken](https://github.com/openai/tiktoken) `>=0.7` | Token budget management |
| **LLM Runtime** | [Ollama](https://ollama.ai/) | Runs CodeLlama models locally |
| **Logging** | structlog + rich | Structured, pretty-printed logs |
| **Build** | [Hatchling](https://hatch.pypa.io/) | Modern Python packaging (PEP 517) |

### Frontend — VS Code Extension (`localpilot-vscode`)

| Layer | Technology | Purpose |
|---|---|---|
| **Language** | TypeScript `^5.4` | Extension logic |
| **Platform** | VS Code Extension API `^1.85` | Editor integration |
| **Inline Completions** | `InlineCompletionItemProvider` | Ghost-text suggestions |
| **Chat UI** | WebView Panel | Streaming markdown chat panel |
| **Context Menu** | `editor/context` contributions | Right-click AI commands |
| **Build** | `tsc` (TypeScript compiler) | Compiles to `out/extension.js` |
| **Packaging** | `@vscode/vsce` | Builds `.vsix` installable package |
| **Linting** | ESLint + `@typescript-eslint` | Code quality |

### Dev & Quality Tooling

| Tool | Purpose |
|---|---|
| **pytest** + pytest-asyncio | Async unit tests |
| **pytest-cov** | Coverage reporting |
| **ruff** | Extremely fast Python linter + formatter |
| **mypy** | Static type checking |
| **Makefile** | All dev commands in one place |
| **python-dotenv** | `.env` file loading |

---

## Project Structure

```
localpilot/
├── localpilot-server/               # Python FastAPI backend
│   ├── server/
│   │   ├── main.py                  # FastAPI app, startup banner, CLI entrypoint
│   │   ├── config.py                # All settings via pydantic-settings + .env
│   │   ├── api/
│   │   │   ├── middleware.py        # CORS, request timing, logging middleware
│   │   │   └── routes/
│   │   │       ├── complete.py      # POST /v1/complete — FIM inline completions (SSE)
│   │   │       ├── chat.py          # POST /v1/chat — chat/explain/test/refactor (SSE)
│   │   │       └── index.py         # POST /v1/index, /v1/index/file, GET /v1/health
│   │   ├── llm/
│   │   │   ├── ollama_client.py     # Async Ollama HTTP client (streaming + non-streaming)
│   │   │   ├── fim.py               # FIM prompt builder (<PRE><SUF><MID> tokens)
│   │   │   └── prompts.py           # All system prompts + user prompt builders
│   │   ├── indexer/
│   │   │   ├── parser.py            # tree-sitter Python AST → CodeChunk / ImportInfo
│   │   │   ├── embedder.py          # nomic-embed-code sentence-transformer wrapper
│   │   │   ├── vector_store.py      # Qdrant local DB — upsert, search, delete
│   │   │   ├── bm25_index.py        # BM25 keyword index — build, search, persist
│   │   │   └── pipeline.py          # Full-index + incremental re-index orchestration
│   │   ├── context/
│   │   │   └── builder.py           # Builds BuiltContext: vectors + BM25 + git + imports
│   │   └── models/                  # Pydantic request/response schemas
│   ├── tests/                       # pytest test suite
│   ├── pyproject.toml               # Project metadata + dependencies (PEP 621)
│   ├── Makefile                     # setup, start, dev, index, test, lint, clean
│   ├── setup.sh                     # One-shot bootstrap script (RAM detection, model pull)
│   └── .env.example                 # All configurable env vars with documentation
│
└── localpilot-vscode/               # TypeScript VS Code extension
    ├── src/
    │   ├── extension.ts             # Extension activation, registers all providers/commands
    │   ├── providers/               # InlineCompletionItemProvider
    │   ├── panels/                  # Chat WebView panel
    │   ├── commands/
    │   │   ├── explain.ts           # Explain selected code
    │   │   ├── generateTests.ts     # Generate pytest tests
    │   │   ├── refactor.ts          # Refactor with instruction
    │   │   ├── fixBug.ts            # Fix bug with optional error message
    │   │   ├── docstring.ts         # Generate docstrings
    │   │   ├── review.ts            # Code review
    │   │   ├── commitMessage.ts     # Generate commit message from git diff
    │   │   ├── addTypes.ts          # Add type hints
    │   │   └── findIssues.ts        # Find code issues
    │   ├── services/                # API client, streaming helpers
    │   └── webview/                 # Chat panel HTML/CSS/JS
    ├── package.json                 # Extension manifest + contributions
    ├── tsconfig.json
    └── localpilot-vscode-1.0.0.vsix # Pre-built installable extension
```

---

## Prerequisites

| Requirement | Version | Notes |
|---|---|---|
| Python | 3.11+ | Required for `match` statements and latest typing features |
| Node.js | 18+ | For building the VS Code extension |
| [Ollama](https://ollama.ai) | Latest | Install from https://ollama.ai |
| VS Code | 1.85+ | Target editor |
| RAM | 8 GB min | 16 GB recommended for 13B models |
| Disk | ~10 GB | For models + Qdrant index |

---

## Quick Start

```bash
git clone <repo> && cd localpilot/localpilot-server
chmod +x setup.sh && ./setup.sh
```

The `setup.sh` script automatically:
- Detects your system RAM → picks `codellama:13b-code` (≥16 GB) or `codellama:7b-code` (<16 GB)
- Downloads the `nomic-embed-code-v1.5` embedding model (~500 MB, one-time)
- Pulls both Ollama models
- Installs all Python dependencies
- Compiles the VS Code extension

---

## Manual Setup

```bash
# 1. Install server dependencies
cd localpilot-server
pip install -e ".[dev]"

# 2. Copy and edit config
cp .env.example .env
# edit .env to set your preferred models

# 3. Pull Ollama models
ollama pull codellama:13b-code       # FIM completions
ollama pull codellama:13b-instruct   # Chat / explain / tests

# 4. Start the server
make start
# → http://127.0.0.1:8765
# → Swagger docs at http://127.0.0.1:8765/docs

# 5. Index your project
make index WORKSPACE=/path/to/your/project

# 6. Install VS Code extension
cd ../localpilot-vscode
npm install && npm run compile
# Open VS Code → Extensions → Install from VSIX → select localpilot-vscode-1.0.0.vsix
```

---

## Configuration

All settings are loaded from environment variables or a `.env` file in the server directory.

Copy `.env.example` → `.env` and adjust as needed:

```bash
cp .env.example .env
```

### All Configuration Options

| Variable | Default | Description |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama API endpoint |
| `OLLAMA_COMPLETE_MODEL` | `codellama:13b-code` | Model for FIM completions |
| `OLLAMA_CHAT_MODEL` | `codellama:13b-instruct` | Model for chat/explain/tests |
| `OLLAMA_KEEP_ALIVE` | `24h` | How long to keep model in VRAM |
| `OLLAMA_TIMEOUT` | `120.0` | HTTP request timeout (seconds) |
| `QDRANT_PATH` | `~/.localpilot/qdrant` | Local Qdrant database path |
| `INDEX_DIR` | `~/.localpilot/index` | BM25 index + metadata path |
| `EMBEDDING_MODEL` | `nomic-ai/nomic-embed-code-v1.5` | HuggingFace embedding model |
| `EMBEDDING_BATCH_SIZE` | `32` | Batch size for embedding inference |
| `MAX_CONTEXT_TOKENS` | `4096` | Total context window budget |
| `COMPLETION_MAX_TOKENS` | `60` | Max tokens for inline completion |
| `CHAT_MAX_TOKENS` | `2048` | Max tokens for chat responses |
| `FIM_PREFIX_TOKENS` | `2048` | Token budget for code prefix |
| `FIM_SUFFIX_TOKENS` | `512` | Token budget for code suffix |
| `VECTOR_TOP_K` | `3` | Number of vector search results |
| `BM25_TOP_K` | `5` | Number of BM25 keyword results |
| `GIT_COMMITS` | `5` | Recent commits to inject as context |
| `COMPLETION_TEMPERATURE` | `0.0` | Greedy decoding for completions |
| `CHAT_TEMPERATURE` | `0.4` | Slightly creative for chat tasks |
| `SERVER_HOST` | `127.0.0.1` | Server bind address |
| `SERVER_PORT` | `8765` | Server port |
| `LOG_LEVEL` | `INFO` | Logging level |

### VS Code Extension Settings

In VS Code Settings (`Cmd+,` → search **LocalPilot**):

| Setting | Default | Description |
|---|---|---|
| `localpilot.serverUrl` | `http://127.0.0.1:8765` | LocalPilot API URL |
| `localpilot.enabled` | `true` | Enable/disable inline completions |
| `localpilot.debounceMs` | `400` | Typing debounce before triggering |
| `localpilot.maxCompletionTokens` | `256` | Max length of completion |
| `localpilot.enabledLanguages` | `["python","javascript","typescript","go","rust"]` | Languages for completions |
| `localpilot.showStatusBar` | `true` | Show status in VS Code status bar |

---

## API Reference

All endpoints at `http://127.0.0.1:8765`. Interactive docs at `/docs` (Swagger) and `/redoc`.

| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Server info (name, version, status) |
| `GET` | `/v1/health` | Health check — Ollama connectivity + index stats |
| `POST` | `/v1/complete` | Stream inline FIM completion (SSE) |
| `POST` | `/v1/chat` | Stream chat response (SSE) — explain, tests, refactor, fix, review, docstring, types, issues, commit |
| `POST` | `/v1/index` | Trigger full workspace indexing (async) |
| `POST` | `/v1/index/file` | Re-index a single file |
| `GET` | `/docs` | Swagger UI |
| `GET` | `/redoc` | ReDoc UI |

### Example: Inline Completion

```bash
curl -X POST http://127.0.0.1:8765/v1/complete \
  -H "Content-Type: application/json" \
  -d '{
    "prefix": "def calculate_fibonacci(n: int) -> int:\n    ",
    "suffix": "\n    return result",
    "language": "python",
    "workspace": "/path/to/project"
  }'
```

### Example: Chat / Explain

```bash
curl -X POST http://127.0.0.1:8765/v1/chat \
  -H "Content-Type: application/json" \
  -d '{
    "task": "explain",
    "code": "def fib(n): return n if n <= 1 else fib(n-1) + fib(n-2)",
    "language": "python"
  }'
```

---

## VS Code Extension

The extension contributes the following commands (accessible via Command Palette `Cmd+Shift+P` and right-click context menu):

| Command | Description |
|---|---|
| `LocalPilot: Explain Selection` | Explain selected code in the chat panel |
| `LocalPilot: Generate Tests` | Generate pytest tests for selected code |
| `LocalPilot: Refactor with Instruction` | Prompt for instruction, then refactor |
| `LocalPilot: Fix Bug` | Fix selected code, optionally with error message |
| `LocalPilot: Generate Docstring` | Add docstrings to selected code |
| `LocalPilot: Code Review` | Structured review with severity ratings |
| `LocalPilot: Add Type Hints` | Add Python type annotations |
| `LocalPilot: Find Issues` | Static analysis-style issue report |
| `LocalPilot: Generate Commit Message` | Write conventional commit from git diff |
| `LocalPilot: Open Chat Panel` | Open the streaming chat WebView |
| `LocalPilot: Re-index Workspace` | Manually trigger full workspace re-index |
| `LocalPilot: Toggle Completions On/Off` | Quickly enable/disable ghost text |

---

## Keyboard Shortcuts

| Action | Mac | Windows / Linux |
|---|---|---|
| Explain Selection | `⌘ Shift E` | `Ctrl+Shift+E` |
| Generate Tests | `⌘ Shift T` | `Ctrl+Shift+T` |
| Refactor | `⌘ Shift R` | `Ctrl+Shift+R` |

All commands are also available in the right-click **context menu** when text is selected.

---

## Development

### Server

```bash
cd localpilot-server

make setup          # Install deps + download embedding model
make start          # Start server on :8765 (stable, single worker)
make dev            # Start with hot-reload (debug mode)
make start-prod     # Start in production mode (warning-level logs)

make index WORKSPACE=/path/to/project   # Full index
make index WORKSPACE=.                  # Index current dir

make test           # Run pytest with coverage
make test-fast      # Run tests without coverage (faster)
make lint           # Ruff lint check
make format         # Ruff auto-format
make typecheck      # mypy static type check

make clean          # Remove __pycache__, .pyc, coverage artifacts
make clean-index    # Delete ~/.localpilot/ (forces full re-index)
```

### VS Code Extension

```bash
cd localpilot-vscode

npm install         # Install dependencies
npm run compile     # One-time TypeScript compile
npm run watch       # TypeScript watch mode (auto-recompile)
npm run lint        # ESLint
npm run package     # Build .vsix installable package
```

To run the extension in development:
1. Open `localpilot-vscode/` in VS Code
2. Press `F5` → opens **Extension Development Host**
3. The extension is live and connects to your running server

---

## Testing

```bash
cd localpilot-server
make test
```

Tests live in `tests/` and cover:
- API route integration tests (using `httpx` async test client)
- Indexer pipeline unit tests
- Parser tests for tree-sitter chunk extraction
- BM25 and vector store tests
- Ollama client streaming tests

Coverage reports are generated in `htmlcov/index.html`.

---

## How It Works (Deep Dive)

### 1. Codebase Indexing

When you run `make index WORKSPACE=/your/project`, the pipeline:

1. **Walks** all `.py` files in the workspace (respects `.gitignore`)
2. **Parses** each file with `tree-sitter` → extracts `CodeChunk` objects: functions, methods, and classes with their docstrings, parameters, line numbers, and parent class info
3. **Embeds** each chunk using `nomic-ai/nomic-embed-code-v1.5` (768-dimensional vectors via `sentence-transformers`)
4. **Upserts** vectors into a local **Qdrant** on-disk collection
5. **Builds** a **BM25** keyword index over function signatures and docstrings, persisted as a pickle

### 2. Context Retrieval

For every completion or chat request, the `ContextBuilder`:

1. **Embeds** the current code prefix → queries Qdrant for top-K semantically similar chunks
2. **Tokenizes** the query → queries BM25 for top-K keyword matches
3. **Reads** the last N git commits and formats their diffs
4. **Merges** and **deduplicates** results within the token budget (`MAX_CONTEXT_TOKENS`)
5. Returns a `BuiltContext` with `similar_chunks`, `bm25_chunks`, `imports_context`, and `git_diff`

### 3. Fill-in-the-Middle (FIM) Completions

Completions use CodeLlama's native FIM format:

```
<PRE> {prefix + context} <SUF> {suffix} <MID>
```

- The prefix includes up to `FIM_PREFIX_TOKENS` of the code above the cursor, prepended with relevant codebase context
- The suffix includes up to `FIM_SUFFIX_TOKENS` of code below the cursor
- The model generates the `<MID>` token onwards, streamed via SSE to the extension

### 4. Streaming

All LLM responses stream token-by-token using **Server-Sent Events (SSE)**:
- Ollama's streaming API emits newline-delimited JSON
- The FastAPI server forwards each token as an SSE `data:` event
- The VS Code extension's `InlineCompletionItemProvider` and Chat panel consume the stream and update the UI in real time

### 5. Incremental Re-indexing

When you save a file in VS Code, the extension sends `POST /v1/index/file` with the file path. The server:
1. Re-parses just that file with `tree-sitter`
2. Deletes old Qdrant points for that file
3. Re-embeds and re-upserts the new chunks
4. Updates the BM25 index

This keeps the index fresh without a full re-index on every save.

---

## Privacy

- **Zero telemetry** — no analytics, no crash reporting, no tracking
- **Fully offline** — Ollama runs entirely on your hardware
- **No API keys** — completely free to use
- **No cloud** — Qdrant runs as an embedded local database
- **Your code stays yours** — nothing is ever sent to any external server

---

## License

MIT — see [LICENSE](LICENSE)
