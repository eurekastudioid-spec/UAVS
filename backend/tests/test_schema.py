"""Schema tests: all required tables exist and project data cascades correctly."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import Engine, delete, inspect, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.models import (
    Asset,
    AuditLog,
    Lyrics,
    LyricsSegment,
    Membership,
    Organization,
    Overlay,
    Playlist,
    PlaylistTrack,
    Project,
    ProjectConfig,
    RenderBatch,
    RenderJob,
    RenderLog,
    Schedule,
    TimelineClip,
    TimelineTrack,
    User,
    VisualAssignment,
    VisualEffect,
    YouTubeAnalytics,
    YouTubeChannel,
    YouTubeToken,
    YouTubeUpload,
)

REQUIRED_TABLES = {
    "users",
    "organizations",
    "memberships",
    "devices",
    "device_commands",
    "licenses",
    "projects",
    "project_configs",
    "assets",
    "playlists",
    "playlist_tracks",
    "visual_assignments",
    "timeline_tracks",
    "timeline_clips",
    "render_jobs",
    "render_batches",
    "render_logs",
    "presets",
    "lyrics",
    "lyrics_segments",
    "overlays",
    "visual_effects",
    "youtube_channels",
    "youtube_tokens",
    "youtube_uploads",
    "youtube_analytics",
    "schedules",
    "audit_logs",
}


def test_all_required_tables_are_defined() -> None:
    assert set(Base.metadata.tables) == REQUIRED_TABLES
    assert len(REQUIRED_TABLES) == 28


def test_sqlite_schema_matches_models(db_engine: Engine) -> None:
    tables = set(inspect(db_engine).get_table_names())
    assert tables == REQUIRED_TABLES
    project_fks = inspect(db_engine).get_foreign_keys("projects")
    assert any(fk["referred_table"] == "organizations" for fk in project_fks)


def _seed_project(session: Session) -> tuple[Project, YouTubeChannel]:
    user = User(email="owner@example.com", display_name="Owner")
    org = Organization(name="Studio", slug="studio")
    session.add_all([user, org])
    session.flush()
    session.add(Membership(user_id=user.id, organization_id=org.id, role="owner"))

    project = Project(organization_id=org.id, created_by_user_id=user.id, name="Project A")
    session.add(project)
    session.flush()
    session.add(ProjectConfig(project_id=project.id, version=1, config={"mode": "L1"}))
    project.current_config_version = 1

    audio = Asset(project_id=project.id, kind="audio", filename="a.mp3", relative_path="audio/a.mp3")
    visual = Asset(project_id=project.id, kind="video", filename="v.mp4", relative_path="visual/v.mp4")
    session.add_all([audio, visual])
    session.flush()

    playlist = Playlist(project_id=project.id, name="Playlist", mode="L1")
    session.add(playlist)
    session.flush()
    track = PlaylistTrack(playlist_id=playlist.id, asset_id=audio.id, position=0)
    session.add(track)
    session.flush()
    session.add(
        VisualAssignment(
            project_id=project.id, playlist_id=playlist.id, asset_id=visual.id, order_index=0
        )
    )

    timeline_track = TimelineTrack(project_id=project.id, kind="main_visual", name="Visual", position=0)
    session.add(timeline_track)
    session.flush()
    session.add(
        TimelineClip(
            track_id=timeline_track.id,
            asset_id=visual.id,
            position=0,
            start_seconds=0,
            duration_seconds=180,
        )
    )

    batch = RenderBatch(organization_id=org.id, project_id=project.id, name="Batch 1", total_jobs=1)
    session.add(batch)
    session.flush()
    job = RenderJob(
        batch_id=batch.id,
        organization_id=org.id,
        project_id=project.id,
        mode="L1",
        status="queued",
    )
    session.add(job)
    session.flush()
    session.add(RenderLog(job_id=job.id, message="Job queued"))

    lyrics = Lyrics(project_id=project.id, title="Song", raw_text="[00:00.00]Hello")
    session.add(lyrics)
    session.flush()
    session.add(
        LyricsSegment(lyrics_id=lyrics.id, position=0, start_ms=0, end_ms=1000, text="Hello")
    )
    session.add(Overlay(project_id=project.id, name="Logo", kind="image", asset_id=visual.id))
    session.add(VisualEffect(project_id=project.id, effect_type="ken_burns", target_type="asset"))

    channel = YouTubeChannel(
        organization_id=org.id,
        connected_by_user_id=user.id,
        google_channel_id="UC-test-1",
        title="Channel Test",
        connected_at=datetime.now(UTC),
    )
    session.add(channel)
    session.flush()
    session.add(
        YouTubeToken(
            channel_id=channel.id,
            access_token_encrypted="enc-access",
            refresh_token_encrypted="enc-refresh",
        )
    )
    session.add(
        YouTubeUpload(channel_id=channel.id, project_id=project.id, title="Upload", youtube_video_id="vid-1")
    )
    session.add(YouTubeAnalytics(channel_id=channel.id, date=date(2026, 1, 1), video_id="vid-1", views=10))
    session.add(
        Schedule(
            organization_id=org.id,
            project_id=project.id,
            channel_id=channel.id,
            name="Daily",
            cron_expression="0 6 * * *",
        )
    )
    session.add(AuditLog(organization_id=org.id, user_id=user.id, action="project.created"))
    session.commit()
    return project, channel


def test_deleting_project_cascades_owned_rows(db_engine: Engine) -> None:
    with Session(db_engine, expire_on_commit=False) as session:
        project, channel = _seed_project(session)
        project_id, channel_id = project.id, channel.id

        session.execute(delete(Project).where(Project.id == project_id))
        session.commit()
        session.expire_all()

        for model in (
            ProjectConfig,
            Asset,
            Playlist,
            PlaylistTrack,
            VisualAssignment,
            TimelineTrack,
            TimelineClip,
            RenderBatch,
            RenderJob,
            RenderLog,
            Lyrics,
            LyricsSegment,
            Overlay,
            VisualEffect,
            Schedule,
        ):
            remaining = session.scalars(select(model)).all()
            assert remaining == [], f"{model.__name__} rows should be removed"

        # Audit logs must survive project deletion. The FK is SET NULL, not CASCADE.
        audit = session.scalars(select(AuditLog)).one()
        assert audit.organization_id == project.organization_id

        upload = session.scalars(select(YouTubeUpload)).one()
        assert upload.project_id is None
        assert session.get(YouTubeChannel, channel_id) is not None
        assert len(session.scalars(select(YouTubeToken)).all()) == 1
        assert len(session.scalars(select(YouTubeAnalytics)).all()) == 1


def test_project_config_versions_are_unique(db_engine: Engine) -> None:
    from sqlalchemy.exc import IntegrityError

    with Session(db_engine) as session:
        org = Organization(name="Studio", slug="studio")
        session.add(org)
        session.flush()
        project = Project(organization_id=org.id, name="P")
        session.add(project)
        session.flush()
        session.add_all(
            [
                ProjectConfig(project_id=project.id, version=1, config={}),
                ProjectConfig(project_id=project.id, version=1, config={}),
            ]
        )
        try:
            session.commit()
            raise AssertionError("Duplicate config version should fail")
        except IntegrityError:
            session.rollback()
