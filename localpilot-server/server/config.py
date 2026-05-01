"""
LocalPilot Server — Application Settings
Loads all configuration from environment variables / .env file.
"""
from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the LocalPilot server.

    All fields can be overridden via environment variables or the .env file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Ollama ────────────────────────────────────────────────────────────────
    ollama_base_url: str = "http://localhost:11434"
    ollama_complete_model: str = "llama3:latest"
    ollama_chat_model: str = "llama3:latest"
    ollama_keep_alive: str = "24h"
    ollama_timeout: float = 120.0  # seconds for HTTP requests to Ollama

    # ── Storage Paths ─────────────────────────────────────────────────────────
    qdrant_path: str = "~/.localpilot/qdrant"
    index_dir: str = "~/.localpilot/index"

    @property
    def qdrant_path_expanded(self) -> Path:
        return Path(self.qdrant_path).expanduser()

    @property
    def index_dir_expanded(self) -> Path:
        return Path(self.index_dir).expanduser()

    # ── Embedding Model ───────────────────────────────────────────────────────
    embedding_model: str = "nomic-ai/nomic-embed-text-v1.5"
    embedding_batch_size: int = 32

    # ── Context Window ────────────────────────────────────────────────────────
    max_context_tokens: int = 4096
    completion_max_tokens: int = 60   # keep completions short → fast
    chat_max_tokens: int = 2048
    fim_prefix_tokens: int = 2048   # tokens allocated to the code prefix
    fim_suffix_tokens: int = 512    # tokens allocated to the code suffix

    # ── Retrieval ─────────────────────────────────────────────────────────────
    vector_top_k: int = 3
    bm25_top_k: int = 5
    git_commits: int = 5

    # ── LLM Parameters ───────────────────────────────────────────────────────
    completion_temperature: float = 0.0   # greedy decoding — fastest + most deterministic
    chat_temperature: float = 0.4         # slightly higher for creative tasks

    # ── Server ────────────────────────────────────────────────────────────────
    server_host: str = "127.0.0.1"
    server_port: int = 8765
    log_level: str = "INFO"
    cors_origins: list[str] = ["vscode-webview://*", "http://localhost:*"]

    # ── Qdrant Collection Names ───────────────────────────────────────────────
    qdrant_collection: str = "code_chunks"
    embedding_dim: int = 768  # nomic-embed-code-v1.5 output dimension


# Singleton — import and use `settings` everywhere
settings = Settings()

# Ensure storage directories exist at import time
settings.qdrant_path_expanded.mkdir(parents=True, exist_ok=True)
settings.index_dir_expanded.mkdir(parents=True, exist_ok=True)
