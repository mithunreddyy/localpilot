"""
LocalPilot — Async Ollama HTTP Client

Provides a clean async interface to the Ollama local API with:
  - Streaming generation (NDJSON chunks → async generator)
  - Streaming chat (multi-turn conversation)
  - Health/availability check
  - Proper timeout and cancellation support
  - Connection pooling via a shared httpx.AsyncClient

Design notes:
  - A single shared client is used per process (connection pooling)
  - OLLAMA_KEEP_ALIVE header sent on every request to prevent model eviction
  - Properly handles mid-stream errors (Ollama reports errors in NDJSON)
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import AsyncGenerator

import httpx

from server.config import settings
from server.llm.fim import FIM_STOP_SEQUENCES

logger = logging.getLogger(__name__)

# Shared HTTP client (connection pool)
_http_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(
            base_url=settings.ollama_base_url,
            timeout=httpx.Timeout(
                connect=10.0,
                read=settings.ollama_timeout,
                write=30.0,
                pool=5.0,
            ),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )
    return _http_client


class OllamaClient:
    """Async client for the Ollama local API."""

    def __init__(self) -> None:
        self._client = _get_client()

    # ── Streaming Generation (FIM / raw prompts) ──────────────────────────────

    async def stream_generate(
        self,
        prompt: str,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        stop: list[str] | None = None,
    ) -> AsyncGenerator[str, None]:
        """Stream tokens from /api/generate.

        Args:
            prompt:      The full prompt string (e.g., FIM-formatted).
            model:       Ollama model name. Defaults to complete model.
            max_tokens:  Max tokens to generate.
            temperature: Sampling temperature.
            stop:        Additional stop sequences.

        Yields:
            Individual token strings as they stream from Ollama.
        """
        model = model or settings.ollama_complete_model
        stop_seqs = list(set((stop or []) + FIM_STOP_SEQUENCES))

        payload = {
            "model": model,
            "prompt": prompt,
            "stream": True,
            "keep_alive": settings.ollama_keep_alive,
            "options": {
                "temperature": temperature if temperature is not None else settings.completion_temperature,
                "num_predict": max_tokens or settings.completion_max_tokens,
                "stop": stop_seqs,
            },
        }

        try:
            async with self._client.stream("POST", "/api/generate", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if "error" in data:
                        logger.error("Ollama error: %s", data["error"])
                        return

                    token = data.get("response", "")
                    if token:
                        yield token

                    if data.get("done", False):
                        return

        except httpx.ConnectError:
            logger.error("Cannot connect to Ollama at %s. Is Ollama running?",
                         settings.ollama_base_url)
        except httpx.ReadTimeout:
            logger.warning("Ollama request timed out")
        except Exception as e:  # noqa: BLE001
            logger.exception("Ollama stream_generate error: %s", e)

    # ── Streaming Chat ────────────────────────────────────────────────────────

    async def stream_chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> AsyncGenerator[str, None]:
        """Stream tokens from /api/chat (multi-turn conversation).

        Args:
            messages:  List of {"role": "system"|"user"|"assistant", "content": "..."}
            model:     Ollama model name. Defaults to chat model.

        Yields:
            Individual token strings.
        """
        model = model or settings.ollama_chat_model

        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "keep_alive": settings.ollama_keep_alive,
            "options": {
                "temperature": temperature if temperature is not None else settings.chat_temperature,
                "num_predict": max_tokens or settings.chat_max_tokens,
            },
        }

        try:
            async with self._client.stream("POST", "/api/chat", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if "error" in data:
                        logger.error("Ollama chat error: %s", data["error"])
                        return

                    token = data.get("message", {}).get("content", "")
                    if token:
                        yield token

                    if data.get("done", False):
                        return

        except httpx.ConnectError:
            logger.error("Cannot connect to Ollama at %s. Is Ollama running?",
                         settings.ollama_base_url)
        except httpx.ReadTimeout:
            logger.warning("Ollama chat request timed out")
        except Exception as e:  # noqa: BLE001
            logger.exception("Ollama stream_chat error: %s", e)

    # ── Health Check ──────────────────────────────────────────────────────────

    async def is_available(self) -> bool:
        """Return True if Ollama is running and reachable."""
        try:
            resp = await self._client.get("/api/tags", timeout=5.0)
            return resp.status_code == 200
        except Exception:  # noqa: BLE001
            return False

    async def list_models(self) -> list[str]:
        """Return list of available model names."""
        try:
            resp = await self._client.get("/api/tags", timeout=5.0)
            data = resp.json()
            return [m["name"] for m in data.get("models", [])]
        except Exception:  # noqa: BLE001
            return []

    # ── Non-streaming (for tests) ────────────────────────────────────────────

    async def generate_complete(self, prompt: str, **kwargs) -> str:
        """Non-streaming generation. Accumulates full response. Used in tests."""
        chunks: list[str] = []
        async for token in self.stream_generate(prompt, **kwargs):
            chunks.append(token)
        return "".join(chunks)
