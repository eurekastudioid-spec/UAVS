"""API v1 router. Feature routers are added here in later phases."""

from fastapi import APIRouter

from app.api.routes import (
    assets,
    audio,
    devices,
    health,
    lyrics,
    playlists,
    presets,
    projects,
    render,
    timeline,
    visual,
    youtube,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(projects.router)
api_router.include_router(presets.router)
api_router.include_router(assets.router)
api_router.include_router(audio.router)
api_router.include_router(audio.project_router)
api_router.include_router(playlists.router)
api_router.include_router(render.router)
api_router.include_router(visual.router)
api_router.include_router(lyrics.router)
api_router.include_router(timeline.router)
api_router.include_router(youtube.router)
api_router.include_router(youtube.project_router)
api_router.include_router(devices.router)
