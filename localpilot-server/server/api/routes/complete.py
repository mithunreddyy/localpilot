"""
LocalPilot — POST /v1/complete

Fast streaming code completion endpoint.

Speed design:
  - Skips vector search for completions (saves 200-400ms per request)
  - Uses greedy decoding (temperature=0) — no sampling overhead
  - Stops on natural boundaries (newline, function end) early
  - Disconnects client-side abort immediately

SSE format:
  data: {"token": "...", "done": false}
  data: {"token": "", "done": true}
"""
from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, Request
from sse_starlette.sse import EventSourceResponse

from server.config import settings
from server.llm.fim import build_fim_prompt, strip_fim_artifacts
from server.llm.ollama_client import OllamaClient
from server.models.requests import CompleteRequest

router = APIRouter(prefix="/v1", tags=["completion"])
logger = logging.getLogger(__name__)
_ollama = OllamaClient()

# Stop after this many new lines to avoid over-generation
_MAX_NEW_LINES = 10


def _should_stop_early(accumulated: str) -> bool:
    """Stop at natural code boundaries to keep completions tight."""
    lines = accumulated.split("\n")
    if len(lines) > _MAX_NEW_LINES:
        return True
    # Two consecutive blank lines = paragraph boundary
    trailing_blanks = 0
    for line in reversed(lines):
        if not line.strip():
            trailing_blanks += 1
        else:
            break
    return trailing_blanks >= 2


@router.post("/complete")
async def complete(request: CompleteRequest, http_request: Request) -> EventSourceResponse:
    """Stream inline code completion tokens as Server-Sent Events."""
    logger.debug(
        "Completion: file=%s lang=%s prefix_len=%d",
        request.file_path, request.language, len(request.prefix),
    )

    async def event_generator():
        accumulated = ""
        try:
            # Build prompt directly — skip vector search for speed
            prompt = build_fim_prompt(
                prefix=request.prefix,
                suffix=request.suffix[:200],
                context_block="",          # no RAG — too slow for inline completions
                language=request.language,
            )

            async for raw_token in _ollama.stream_generate(
                prompt=prompt,
                model=settings.ollama_complete_model,
                max_tokens=request.max_tokens or settings.completion_max_tokens,
                temperature=settings.completion_temperature,
            ):
                # Abort if client disconnected
                if await http_request.is_disconnected():
                    return

                cleaned = strip_fim_artifacts(raw_token)
                if not cleaned:
                    continue

                accumulated += cleaned
                yield {"data": json.dumps({"token": cleaned, "done": False})}

                if _should_stop_early(accumulated):
                    break

            logger.debug("Completion done: %d chars", len(accumulated))
            yield {"data": json.dumps({"token": "", "done": True})}

        except asyncio.CancelledError:
            pass
        except Exception as e:  # noqa: BLE001
            logger.exception("Completion error: %s", e)
            yield {"data": json.dumps({"error": str(e), "done": True})}

    return EventSourceResponse(event_generator())
