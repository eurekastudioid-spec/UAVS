"""FastAPI entrypoint for ULTIMATE AUTO VIDEO STUDIO."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services import devices as device_service
from app.services import render, render_queue, youtube_queue

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    removed = render.cleanup_stale_upload_parts(settings)
    if removed:
        logging.getLogger(__name__).info("Removed %d leftover upload part files.", removed)
    if settings.auth_enforced and settings.auth_secret == "dev-insecure-auth-secret-change-me":
        logging.getLogger(__name__).warning(
            "Authentication is enforced but AUTH_SECRET is still the development default. "
            "Set AUTH_SECRET."
        )
    render_queue.start_worker()
    render.start_watchdog(settings)
    device_service.start_command_watchdog(settings)
    youtube_queue.start_worker()
    with SessionLocal() as db:
        recovered = render.recover_stuck_render_jobs(db)
        pending_jobs = render.requeue_pending_jobs(db)
    if recovered:
        logging.getLogger(__name__).warning(
            "Marked %d interrupted render jobs as failed.", recovered
        )
    for job_id in pending_jobs:
        render_queue.enqueue(job_id)
    yield


app = FastAPI(
    title=settings.app_name,
    description="Backend API untuk produksi video otomatis. PHASE 11: Batch Render, Overlay Logo, dan Pemulihan Job.",
    version=settings.app_version,
    docs_url="/docs",
    redoc_url=None,
    openapi_url=f"{settings.api_v1_prefix}/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/", include_in_schema=False)
def read_root() -> dict[str, str]:
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "health": f"{settings.api_v1_prefix}/health",
        "docs": "/docs",
    }
