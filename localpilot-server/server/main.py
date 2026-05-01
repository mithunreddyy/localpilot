"""
LocalPilot — FastAPI Application Entry Point

Assembles the full application:
  - Registers all routers
  - Applies middleware (CORS, timing, logging)
  - Prints a startup banner with server info
  - Handles graceful shutdown
"""
from __future__ import annotations

import logging
import sys

import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from server.api.middleware import register_middleware
from server.api.routes import complete, chat, index as index_router
from server.config import settings

# ── Logging setup ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


# ── FastAPI app ───────────────────────────────────────────────────────────────

app = FastAPI(
    title="LocalPilot API",
    description=(
        "A fully local AI code assistant — GitHub Copilot alternative. "
        "Runs entirely on your machine. No code leaves your computer."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Register middleware
register_middleware(app)

# Register API routers
app.include_router(complete.router)
app.include_router(chat.router)
app.include_router(index_router.router)


@app.get("/", tags=["root"])
async def root() -> JSONResponse:
    """Root endpoint — returns server info."""
    return JSONResponse({
        "name": "LocalPilot API",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
        "health": "/v1/health",
    })


# ── Startup / Shutdown events ─────────────────────────────────────────────────

@app.on_event("startup")
async def on_startup() -> None:
    _print_banner()
    logger.info("LocalPilot API server started on %s:%d",
                settings.server_host, settings.server_port)


@app.on_event("shutdown")
async def on_shutdown() -> None:
    logger.info("LocalPilot API server shutting down...")


def _print_banner() -> None:
    banner = f"""
╔══════════════════════════════════════════════════════╗
║  🤖  LocalPilot — Local AI Code Assistant            ║
║  Version 1.0.0 | Fully Private | Zero Cloud         ║
╠══════════════════════════════════════════════════════╣
║  API:      http://{settings.server_host}:{settings.server_port:<28}  ║
║  Docs:     http://{settings.server_host}:{settings.server_port}/docs{' ' * 22}║
║  Model:    {settings.ollama_complete_model:<42}  ║
║  Chat:     {settings.ollama_chat_model:<42}  ║
║  Qdrant:   {str(settings.qdrant_path_expanded):<42}  ║
╚══════════════════════════════════════════════════════╝
"""
    print(banner)


# ── CLI entrypoint ────────────────────────────────────────────────────────────

def run() -> None:
    """Entrypoint for `localpilot-server` CLI command."""
    uvicorn.run(
        "server.main:app",
        host=settings.server_host,
        port=settings.server_port,
        reload=False,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    run()
