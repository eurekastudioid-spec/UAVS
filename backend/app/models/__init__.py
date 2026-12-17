"""Import every model so SQLAlchemy and Alembic can discover all tables."""

from app.models.identity import (
    AuditLog,
    Device,
    DeviceCommand,
    License,
    Membership,
    Organization,
    User,
)
from app.models.lyrics import Lyrics, LyricsSegment, Overlay, VisualEffect
from app.models.playlists import Playlist, PlaylistTrack, VisualAssignment
from app.models.projects import CURRENT_SCHEMA_VERSION, Asset, Preset, Project, ProjectConfig
from app.models.render import RenderBatch, RenderJob, RenderLog
from app.models.timeline import TimelineClip, TimelineTrack
from app.models.youtube import (
    Schedule,
    YouTubeAnalytics,
    YouTubeChannel,
    YouTubeToken,
    YouTubeUpload,
)

__all__ = [
    "CURRENT_SCHEMA_VERSION",
    "Asset",
    "AuditLog",
    "Device",
    "DeviceCommand",
    "License",
    "Lyrics",
    "LyricsSegment",
    "Membership",
    "Organization",
    "Overlay",
    "Playlist",
    "PlaylistTrack",
    "Preset",
    "Project",
    "ProjectConfig",
    "RenderBatch",
    "RenderJob",
    "RenderLog",
    "Schedule",
    "TimelineClip",
    "TimelineTrack",
    "User",
    "VisualAssignment",
    "VisualEffect",
    "YouTubeAnalytics",
    "YouTubeChannel",
    "YouTubeToken",
    "YouTubeUpload",
]
