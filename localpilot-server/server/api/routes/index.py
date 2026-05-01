"""
LocalPilot — Index Routes

  POST /v1/index        — Start a full workspace index job (returns job ID)
  GET  /v1/index/{id}   — Poll job status
  POST /v1/index/file   — Incremental re-index of a single file
  GET  /v1/health       — Server + Ollama + index health check
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from server.indexer.pipeline import IndexPipeline, get_job
from server.llm.ollama_client import OllamaClient
from server.models.requests import IndexFileRequest, IndexRequest
from server.models.responses import (
    HealthResponse,
    IndexFileResponse,
    IndexJobResponse,
    IndexStats,
)
from server.config import settings

router = APIRouter(prefix="/v1", tags=["index"])
logger = logging.getLogger(__name__)

_pipeline = IndexPipeline()
_ollama = OllamaClient()


@router.post("/index", response_model=IndexJobResponse)
async def start_index(request: IndexRequest) -> IndexJobResponse:
    """Start an async full-workspace indexing job.

    The job runs in the background. Use GET /v1/index/{job_id} to poll status.
    """
    logger.info("Starting full index: workspace=%s, force=%s",
                request.workspace_path, request.force)
    job = _pipeline.start_full_index(
        workspace_path=request.workspace_path,
        force=request.force,
    )
    return IndexJobResponse(
        job_id=job.job_id,
        status="started",
        message=f"Indexing {request.workspace_path} in background",
        workspace_path=request.workspace_path,
    )


@router.get("/index/{job_id}")
async def get_index_job(job_id: str) -> dict:
    """Poll the status of an index job."""
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    return job.to_dict()


@router.post("/index/file", response_model=IndexFileResponse)
async def index_file(request: IndexFileRequest) -> IndexFileResponse:
    """Incrementally re-index a single file (called on file save)."""
    logger.debug("Partial re-index: %s", request.file_path)
    chunks = await _pipeline.partial_index(
        file_path=request.file_path,
        workspace_path=request.workspace_path,
    )
    return IndexFileResponse(
        file_path=request.file_path,
        chunks_indexed=chunks,
        status="ok",
    )


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Return server health including Ollama status and index statistics."""
    ollama_ok = await _ollama.is_available()
    stats_raw = _pipeline.get_stats()

    overall = "ok" if ollama_ok else "degraded"

    return HealthResponse(
        status=overall,
        ollama_available=ollama_ok,
        ollama_complete_model=settings.ollama_complete_model,
        ollama_chat_model=settings.ollama_chat_model,
        index_stats=IndexStats(
            qdrant_vectors=stats_raw.get("qdrant_vectors", 0),
            bm25_documents=stats_raw.get("bm25_documents", 0),
        ),
    )
