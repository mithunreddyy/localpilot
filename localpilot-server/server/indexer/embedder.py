"""
LocalPilot — Code Embedding Engine

Wraps sentence-transformers with the nomic-ai/nomic-embed-text-v1.5 model
(public, Apache 2.0, 768-dimensional output).
Provides normalized 768-dimensional code embeddings for semantic similarity search.

Design decisions:
  - True lazy model loading: model downloads only on the first encode() call,
    NOT at class instantiation or import time. This keeps server startup fast
    and prevents startup crashes if the model hasn't been cached yet.
  - Singleton: only one copy of the model lives in process memory
  - Batch encoding: amortizes GPU/MPS overhead for large indexing jobs
  - Thread-safe: uses threading.Lock around model initialization
"""
from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

import numpy as np
from sentence_transformers import SentenceTransformer

from server.config import settings

if TYPE_CHECKING:
    from numpy.typing import NDArray

logger = logging.getLogger(__name__)

_model_lock = threading.Lock()
_model_instance: SentenceTransformer | None = None


def _get_model() -> SentenceTransformer:
    """Return the singleton SentenceTransformer model, loading on first call."""
    global _model_instance
    if _model_instance is None:
        with _model_lock:
            if _model_instance is None:
                logger.info("Loading embedding model: %s", settings.embedding_model)
                _model_instance = SentenceTransformer(settings.embedding_model)
                logger.info("Embedding model loaded (dim=%d)", settings.embedding_dim)
    return _model_instance


class CodeEmbedder:
    """Generates dense vector embeddings for code snippets.

    The underlying SentenceTransformer model is loaded lazily on the first
    encode() call, so instantiating this class is always cheap and never
    triggers a network request at import / startup time.
    """

    def __init__(self) -> None:
        # Do NOT call _get_model() here — keep startup fast and crash-free.
        # The model will be loaded on the first embed() / embed_single() call.
        pass

    @property
    def _model(self) -> SentenceTransformer:
        """Lazily return the singleton model, loading it on first access."""
        return _get_model()

    def embed(self, texts: list[str]) -> NDArray[np.float32]:
        """Embed a list of code snippets.

        Args:
            texts: List of code strings to embed.

        Returns:
            Float32 array of shape (len(texts), embedding_dim), L2-normalized.
        """
        if not texts:
            return np.empty((0, settings.embedding_dim), dtype=np.float32)

        embeddings = self._model.encode(
            texts,
            batch_size=settings.embedding_batch_size,
            show_progress_bar=False,
            normalize_embeddings=True,  # cosine similarity via dot product
            convert_to_numpy=True,
        )
        return embeddings.astype(np.float32)

    def embed_single(self, text: str) -> NDArray[np.float32]:
        """Embed a single code snippet. Returns shape (embedding_dim,)."""
        return self.embed([text])[0]

    @property
    def dimension(self) -> int:
        return settings.embedding_dim
