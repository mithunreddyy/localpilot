"""
LocalPilot — Chat Routes

  POST /v1/explain          — Explain selected code
  POST /v1/generate-tests   — Generate unit tests for a function
  POST /v1/refactor         — Refactor code with a natural language instruction

All endpoints return SSE streams of tokens. The VS Code WebView panel
consumes these streams to render responses progressively.
"""
from __future__ import annotations

import asyncio
import logging

from sse_starlette.sse import EventSourceResponse

from fastapi import APIRouter
from server.config import settings
from server.context.builder import build_chat_context
from server.llm.ollama_client import OllamaClient
from server.llm.prompts import (
    EXPLAIN_SYSTEM,
    GENERATE_TESTS_SYSTEM,
    REFACTOR_SYSTEM,
    build_explain_prompt,
    build_test_prompt,
    build_refactor_prompt,
)
from server.models.requests import ExplainRequest, GenerateTestsRequest, RefactorRequest

router = APIRouter(prefix="/v1", tags=["chat"])
logger = logging.getLogger(__name__)
_ollama = OllamaClient()


def _sse_token(token: str, done: bool = False) -> str:
    import json
    return json.dumps({"token": token, "done": done})


async def _stream_chat(system: str, user_message: str) -> object:
    """Generic SSE streaming chat helper."""
    async def event_generator():
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user_message},
        ]
        try:
            async for token in _ollama.stream_chat(
                messages=messages,
                model=settings.ollama_chat_model,
                max_tokens=settings.chat_max_tokens,
                temperature=settings.chat_temperature,
            ):
                if token:
                    yield {"data": _sse_token(token)}
            yield {"data": _sse_token("", done=True)}
        except asyncio.CancelledError:
            logger.debug("Chat stream cancelled by client")
        except Exception as e:  # noqa: BLE001
            logger.exception("Chat stream error: %s", e)
            yield {"data": _sse_token(f"Error: {e}", done=True)}

    return EventSourceResponse(event_generator())


@router.post("/explain")
async def explain(request: ExplainRequest) -> object:
    """Explain the given code snippet with step-by-step analysis."""
    logger.info("Explain request: %d chars of code", len(request.code))
    context = build_chat_context(
        code=request.code,
        file_path=request.file_path,
        workspace_path=request.workspace_path,
    )
    user_prompt = build_explain_prompt(request.code, context)
    return await _stream_chat(EXPLAIN_SYSTEM, user_prompt)


@router.post("/generate-tests")
async def generate_tests(request: GenerateTestsRequest) -> object:
    """Generate unit tests for the given code using pytest."""
    logger.info("Generate tests request: %d chars, framework=%s",
                len(request.code), request.test_framework)
    context = build_chat_context(
        code=request.code,
        file_path=request.file_path,
        workspace_path=request.workspace_path,
    )
    user_prompt = build_test_prompt(request.code, context, request.test_framework)
    return await _stream_chat(GENERATE_TESTS_SYSTEM, user_prompt)


@router.post("/refactor")
async def refactor(request: RefactorRequest) -> object:
    """Refactor the given code according to a natural language instruction."""
    logger.info("Refactor request: %d chars, instruction=%s",
                len(request.code), request.instruction[:60])
    context = build_chat_context(
        code=request.code,
        file_path=request.file_path,
        workspace_path=request.workspace_path,
    )
    user_prompt = build_refactor_prompt(request.code, request.instruction, context)
    return await _stream_chat(REFACTOR_SYSTEM, user_prompt)
