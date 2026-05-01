"""
Tests for the FastAPI API routes using httpx test client.
Tests mock Ollama and index components to focus on HTTP contract.
"""
from __future__ import annotations

import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient, ASGITransport

from server.main import app


@pytest.fixture
async def client() -> AsyncClient:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac


class TestHealthEndpoint:
    async def test_health_returns_200(self, client: AsyncClient) -> None:
        with patch("server.api.routes.index._ollama") as mock_ollama:
            mock_ollama.is_available = AsyncMock(return_value=True)
            with patch("server.api.routes.index._pipeline") as mock_pipeline:
                mock_pipeline.get_stats.return_value = {
                    "qdrant_vectors": 42, "bm25_documents": 15
                }
                resp = await client.get("/v1/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] in ("ok", "degraded")
        assert "ollama_available" in data
        assert "index_stats" in data

    async def test_health_degraded_when_ollama_down(self, client: AsyncClient) -> None:
        with patch("server.api.routes.index._ollama") as mock_ollama:
            mock_ollama.is_available = AsyncMock(return_value=False)
            with patch("server.api.routes.index._pipeline") as mock_pipeline:
                mock_pipeline.get_stats.return_value = {"qdrant_vectors": 0, "bm25_documents": 0}
                resp = await client.get("/v1/health")
        data = resp.json()
        assert data["status"] == "degraded"
        assert data["ollama_available"] is False


class TestRootEndpoint:
    async def test_root_returns_info(self, client: AsyncClient) -> None:
        resp = await client.get("/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "LocalPilot API"
        assert "health" in data


class TestIndexEndpoint:
    async def test_start_index_returns_job_id(self, client: AsyncClient) -> None:
        with patch("server.api.routes.index._pipeline") as mock_pipeline:
            mock_job = MagicMock()
            mock_job.job_id = "test-job-123"
            mock_pipeline.start_full_index.return_value = mock_job
            resp = await client.post("/v1/index", json={
                "workspace_path": "/tmp/test_workspace",
                "force": False,
            })
        assert resp.status_code == 200
        data = resp.json()
        assert data["job_id"] == "test-job-123"
        assert data["status"] == "started"

    async def test_index_file_returns_chunks(self, client: AsyncClient) -> None:
        with patch("server.api.routes.index._pipeline") as mock_pipeline:
            mock_pipeline.partial_index = AsyncMock(return_value=5)
            resp = await client.post("/v1/index/file", json={
                "file_path": "/tmp/test.py",
                "workspace_path": "/tmp",
            })
        assert resp.status_code == 200
        data = resp.json()
        assert data["chunks_indexed"] == 5
        assert data["status"] == "ok"


class TestExplainEndpoint:
    async def test_explain_returns_sse_stream(self, client: AsyncClient) -> None:
        async def mock_stream(*args, **kwargs):
            yield "This function"
            yield " sorts a list."

        with patch("server.api.routes.chat._ollama") as mock_ollama:
            mock_ollama.stream_chat = mock_stream
            with patch("server.api.routes.chat.build_chat_context") as mock_ctx:
                mock_ctx.return_value = MagicMock(
                    similar_chunks="", imports_context="", git_diff="", current_file="def foo(): pass"
                )
                resp = await client.post("/v1/explain", json={
                    "code": "def foo(): pass",
                    "file_path": "",
                    "workspace_path": "",
                    "language": "python",
                })
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
