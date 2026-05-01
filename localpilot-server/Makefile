.PHONY: setup start dev start-prod index test lint format clean

PYTHON := python3
PIP := $(PYTHON) -m pip
UVICORN := $(PYTHON) -m uvicorn

# ── Setup ───────────────────────────────────────────────────────────────────
setup: ## Install all dependencies and download embedding model
	@echo "📦 Installing Python dependencies..."
	$(PIP) install -e ".[dev]"
	@echo "🧠 Pre-downloading embedding model (this runs once)..."
	$(PYTHON) -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('nomic-ai/nomic-embed-text-v1.5'); print('✅ Embedding model ready')"
	@echo "✅ Setup complete! Run 'make start' to launch the server."

# ── Start Server ────────────────────────────────────────────────────────────
start: ## Start the LocalPilot API server (single worker, stable)
	@echo "🚀 Starting LocalPilot Server on http://127.0.0.1:8765"
	$(UVICORN) server.main:app --host 127.0.0.1 --port 8765 --workers 1 --log-level info

dev: ## Start in development mode WITH hot reload (WARNING: may hit Qdrant lock if reload triggers)
	@echo "🚀 Starting LocalPilot Server (dev/reload mode) on http://127.0.0.1:8765"
	$(UVICORN) server.main:app --host 127.0.0.1 --port 8765 --reload --log-level debug

start-prod: ## Start the server in production mode (no reload)
	$(UVICORN) server.main:app --host 127.0.0.1 --port 8765 --workers 1 --log-level warning

# ── Indexing ────────────────────────────────────────────────────────────────
index: ## Index the current directory (pass WORKSPACE=/path to override)
	@echo "📚 Indexing workspace..."
	$(PYTHON) -c "import asyncio; from server.indexer.pipeline import IndexPipeline; asyncio.run(IndexPipeline().full_index('$(or $(WORKSPACE),$(PWD))'))"
	@echo "✅ Indexing complete!"

# ── Testing ─────────────────────────────────────────────────────────────────
test: ## Run all tests with coverage
	$(PYTHON) -m pytest tests/ -v --cov=server --cov-report=term-missing --cov-report=html

test-fast: ## Run tests without coverage (faster)
	$(PYTHON) -m pytest tests/ -v -x

# ── Code Quality ─────────────────────────────────────────────────────────────
lint: ## Lint with ruff
	$(PYTHON) -m ruff check server/ tests/

format: ## Format with ruff
	$(PYTHON) -m ruff format server/ tests/

typecheck: ## Run mypy type checks
	$(PYTHON) -m mypy server/ --ignore-missing-imports

# ── Cleanup ──────────────────────────────────────────────────────────────────
clean: ## Remove cache files and test artifacts
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -name "*.pyc" -delete
	rm -rf .pytest_cache htmlcov .coverage .mypy_cache
	@echo "🧹 Clean!"

clean-index: ## Delete the local Qdrant and BM25 index (forces full re-index)
	rm -rf ~/.localpilot/
	@echo "🗑️  Index deleted. Run 'make index WORKSPACE=/your/project' to rebuild."

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'
