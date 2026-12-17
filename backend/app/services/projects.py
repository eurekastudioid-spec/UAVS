"""Project service: CRUD, versioned configuration, history, export/import, duplication."""

from __future__ import annotations

from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.identity import AuditLog, Organization
from app.models.projects import Asset, Project
from app.models.projects import ProjectConfig as ProjectConfigRow
from app.schemas.projects import (
    EXPORT_FORMAT,
    EXPORT_FORMAT_VERSION,
    AssetCounts,
    ConfigHistoryResponse,
    ConfigVersionDetail,
    ConfigVersionSummary,
    ExportProject,
    ProjectConfig,
    ProjectCreate,
    ProjectDetail,
    ProjectExport,
    ProjectImportRequest,
    ProjectUpdate,
    as_utc,
    clean_description,
    default_project_config,
)

MAX_NAME_LENGTH = 200


class ProjectNotFoundError(Exception):
    """The project does not exist or belongs to another organization."""


class ConfigVersionNotFoundError(Exception):
    """The requested configuration version does not exist for the project."""


def get_project(db: Session, organization: Organization, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if project is None or project.organization_id != organization.id:
        raise ProjectNotFoundError(project_id)
    return project


def _asset_counts(db: Session, project_id: str) -> AssetCounts:
    rows = db.execute(
        select(Asset.kind, Asset.is_valid, func.count(Asset.id))
        .where(Asset.project_id == project_id)
        .group_by(Asset.kind, Asset.is_valid)
    ).all()
    counts = AssetCounts()
    for kind, is_valid, total in rows:
        if kind == "audio":
            counts.audioAssetCount += int(total)
        elif kind == "visual":
            counts.visualAssetCount += int(total)
        if not is_valid:
            counts.invalidAssetCount += int(total)
    return counts


def _current_config_row(db: Session, project: Project) -> ProjectConfigRow | None:
    if project.current_config_version <= 0:
        return None
    return db.scalar(
        select(ProjectConfigRow).where(
            ProjectConfigRow.project_id == project.id,
            ProjectConfigRow.version == project.current_config_version,
        )
    )


def _config_for_project(db: Session, project: Project) -> tuple[ProjectConfig, datetime | None]:
    row = _current_config_row(db, project)
    if row is None:
        return default_project_config(project.name), None
    return ProjectConfig.model_validate(row.config), as_utc(row.created_at)


def _summary(db: Session, project: Project) -> dict:
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "status": project.status,
        "schemaVersion": project.schema_version,
        "currentConfigVersion": project.current_config_version,
        "counts": _asset_counts(db, project.id),
        "createdAt": as_utc(project.created_at),
        "updatedAt": as_utc(project.updated_at),
    }


def project_detail(db: Session, project: Project) -> ProjectDetail:
    config, config_updated_at = _config_for_project(db, project)
    return ProjectDetail(**_summary(db, project), config=config, configUpdatedAt=config_updated_at)


def list_projects(
    db: Session,
    organization: Organization,
    *,
    query: str | None = None,
    status: str | None = None,
) -> list[Project]:
    statement = select(Project).where(Project.organization_id == organization.id)
    if status:
        statement = statement.where(Project.status == status)
    if query and query.strip():
        escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        statement = statement.where(Project.name.ilike(f"%{escaped}%", escape="\\"))
    statement = statement.order_by(Project.updated_at.desc(), Project.created_at.desc())
    return list(db.scalars(statement).all())


def _audit(
    db: Session,
    organization: Organization,
    action: str,
    entity_type: str,
    entity_id: str,
    details: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            organization_id=organization.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details or {},
        )
    )


def _append_config_version(db: Session, project: Project, config: ProjectConfig) -> int:
    latest = db.scalar(
        select(func.max(ProjectConfigRow.version)).where(ProjectConfigRow.project_id == project.id)
    )
    version = int(latest or 0) + 1
    db.add(
        ProjectConfigRow(
            project_id=project.id,
            version=version,
            schema_version=config.schemaVersion,
            config=config.model_dump(mode="json"),
        )
    )
    project.current_config_version = version
    project.schema_version = config.schemaVersion
    return version


def _unique_import_name(db: Session, organization: Organization, base_name: str) -> str:
    existing = set(
        db.scalars(select(Project.name).where(Project.organization_id == organization.id)).all()
    )
    if base_name not in existing:
        return base_name
    for index in range(1, 1000):
        suffix = " (impor)" if index == 1 else f" (impor {index})"
        candidate = base_name[: MAX_NAME_LENGTH - len(suffix)].rstrip() + suffix
        if candidate not in existing:
            return candidate
    raise RuntimeError("Tidak dapat membuat nama proyek yang unik.")


def create_project(db: Session, organization: Organization, payload: ProjectCreate) -> Project:
    config = (
        payload.config.model_copy(update={"name": payload.name})
        if payload.config is not None
        else default_project_config(payload.name)
    )
    project = Project(
        organization_id=organization.id,
        name=config.name,
        description=clean_description(payload.description),
        status=payload.status,
        schema_version=config.schemaVersion,
        current_config_version=0,
    )
    db.add(project)
    db.flush()
    _append_config_version(db, project, config)
    _audit(
        db,
        organization,
        "project.created",
        "project",
        project.id,
        {"name": project.name, "configVersion": 1},
    )
    db.commit()
    db.refresh(project)
    return project


def update_project(
    db: Session, organization: Organization, project: Project, payload: ProjectUpdate
) -> Project:
    provided = payload.model_fields_set
    changes: dict[str, object] = {}

    if payload.status is not None and payload.status != project.status:
        project.status = payload.status
        changes["status"] = payload.status

    if "description" in provided:
        new_description = clean_description(payload.description)
        if new_description != project.description:
            project.description = new_description
            changes["description"] = "diperbarui" if new_description else "dihapus"

    version: int | None = None
    if payload.name is not None and payload.name != project.name:
        project.name = payload.name
        changes["name"] = payload.name
        config, _ = _config_for_project(db, project)
        renamed = config.model_copy(update={"name": payload.name})
        # Validate again so a stored invalid configuration can never be re-saved silently.
        renamed = ProjectConfig.model_validate(renamed.model_dump(mode="json"))
        version = _append_config_version(db, project, renamed)
        changes["configVersion"] = version

    if not changes:
        return project

    _audit(db, organization, "project.updated", "project", project.id, changes)
    db.commit()
    db.refresh(project)
    return project


def delete_project(
    db: Session,
    organization: Organization,
    project: Project,
    thumbnail_dir: Path | None = None,
) -> None:
    project_id = project.id
    project_name = project.name
    if thumbnail_dir is not None:
        # Thumbnail files live on disk, so the database cascade cannot remove them.
        assets = db.scalars(select(Asset).where(Asset.project_id == project_id)).all()
        for asset in assets:
            name = (asset.metadata_ or {}).get("thumbnail_file")
            if isinstance(name, str) and name:
                with suppress(OSError):
                    (thumbnail_dir / Path(name).name).unlink(missing_ok=True)
    db.delete(project)
    _audit(db, organization, "project.deleted", "project", project_id, {"name": project_name})
    db.commit()


def save_config(
    db: Session, organization: Organization, project: Project, incoming: ProjectConfig
) -> tuple[Project, bool]:
    """Persist a new configuration version. Identical content does not add a version."""
    current = _current_config_row(db, project)
    if current is not None and ProjectConfig.model_validate(current.config) == incoming:
        return project, False

    version = _append_config_version(db, project, incoming)
    project.name = incoming.name
    _audit(
        db,
        organization,
        "project.config.saved",
        "project",
        project.id,
        {"version": version, "name": incoming.name},
    )
    db.commit()
    db.refresh(project)
    return project, True


def list_config_versions(db: Session, project: Project) -> ConfigHistoryResponse:
    rows = list(
        db.scalars(
            select(ProjectConfigRow)
            .where(ProjectConfigRow.project_id == project.id)
            .order_by(ProjectConfigRow.version.desc())
        ).all()
    )
    items = []
    for row in rows:
        config = ProjectConfig.model_validate(row.config)
        items.append(
            ConfigVersionSummary(
                version=row.version,
                schemaVersion=row.schema_version,
                name=config.name,
                mode=config.playlist.mode,
                resolution=config.render.resolution,
                fps=config.render.fps,
                videoCodec=config.render.videoCodec,
                createdAt=as_utc(row.created_at),
                isCurrent=row.version == project.current_config_version,
            )
        )
    return ConfigHistoryResponse(items=items, total=len(items))


def get_config_version(db: Session, project: Project, version: int) -> ConfigVersionDetail:
    row = db.scalar(
        select(ProjectConfigRow).where(
            ProjectConfigRow.project_id == project.id, ProjectConfigRow.version == version
        )
    )
    if row is None:
        raise ConfigVersionNotFoundError(version)
    return ConfigVersionDetail(
        version=row.version,
        schemaVersion=row.schema_version,
        config=ProjectConfig.model_validate(row.config),
        createdAt=as_utc(row.created_at),
        isCurrent=row.version == project.current_config_version,
    )


def restore_config_version(
    db: Session, organization: Organization, project: Project, version: int
) -> tuple[Project, bool]:
    detail = get_config_version(db, project, version)
    project, changed = save_config(db, organization, project, detail.config)
    if changed:
        _audit(
            db,
            organization,
            "project.config.restored",
            "project",
            project.id,
            {"sourceVersion": version, "newVersion": project.current_config_version},
        )
        db.commit()
    return project, changed


def duplicate_project(db: Session, organization: Organization, project: Project) -> Project:
    base_name = project.name
    suffix = " (Salinan)"
    new_name = base_name[: MAX_NAME_LENGTH - len(suffix)].rstrip() + suffix

    existing = set(
        db.scalars(select(Project.name).where(Project.organization_id == organization.id)).all()
    )
    if new_name in existing:
        for index in range(2, 1000):
            numbered = f" (Salinan {index})"
            candidate = base_name[: MAX_NAME_LENGTH - len(numbered)].rstrip() + numbered
            if candidate not in existing:
                new_name = candidate
                break

    config, _ = _config_for_project(db, project)
    copied_config = ProjectConfig.model_validate(
        config.model_copy(update={"name": new_name}).model_dump(mode="json")
    )
    copy = Project(
        organization_id=organization.id,
        name=new_name,
        description=project.description,
        status="draft",
        schema_version=copied_config.schemaVersion,
        current_config_version=0,
    )
    db.add(copy)
    db.flush()
    _append_config_version(db, copy, copied_config)
    _audit(
        db,
        organization,
        "project.duplicated",
        "project",
        copy.id,
        {"sourceProjectId": project.id, "name": new_name},
    )
    db.commit()
    db.refresh(copy)
    return copy


def export_project(project: Project, config: ProjectConfig, generator: str) -> ProjectExport:
    return ProjectExport(
        format=EXPORT_FORMAT,
        formatVersion=EXPORT_FORMAT_VERSION,
        exportedAt=datetime.now(UTC),
        generator=generator,
        project=ExportProject(
            name=config.name,
            description=project.description,
            status=project.status,
            config=config,
        ),
    )


def import_project(
    db: Session, organization: Organization, payload: ProjectImportRequest
) -> tuple[Project, bool]:
    """Create a new project from an export document. Returns (project, renamed)."""
    source = payload.project.config
    desired_name = source.name.strip()
    final_name = _unique_import_name(db, organization, desired_name)
    renamed = final_name != desired_name
    config = ProjectConfig.model_validate(source.model_copy(update={"name": final_name}).model_dump())

    project = Project(
        organization_id=organization.id,
        name=config.name,
        description=clean_description(payload.project.description),
        status=payload.project.status,
        schema_version=config.schemaVersion,
        current_config_version=0,
    )
    db.add(project)
    db.flush()
    _append_config_version(db, project, config)
    _audit(
        db,
        organization,
        "project.imported",
        "project",
        project.id,
        {"name": project.name, "renamed": renamed, "formatVersion": payload.formatVersion},
    )
    db.commit()
    db.refresh(project)
    return project, renamed
