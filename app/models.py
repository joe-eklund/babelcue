"""Database tables. Schema changes go through Alembic (app/migrations)."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Statuses, worst first. The order defines a title's "worst status".
STATUSES = [
    "ERROR",
    "MISSING",
    "BITMAP_ONLY",
    "UNKNOWN",
    "DERIVABLE",
    "FIXABLE_UNTAGGED",
    "NOT_APPLICABLE",
    "OK_TAGGED",
]
ATTENTION_STATUSES = ["ERROR", "MISSING", "BITMAP_ONLY", "DERIVABLE", "FIXABLE_UNTAGGED"]

TZ = DateTime(timezone=True)


class Base(DeclarativeBase):
    type_annotation_map = {str: Text, datetime: TZ, dict: JSONB, list: JSONB}


class Title(Base):
    __tablename__ = "title"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str]  # movie, series, unknown
    name: Mapped[str]
    sort_name: Mapped[str]
    year: Mapped[int | None]
    external_ids: Mapped[dict] = mapped_column(server_default=text("'{}'::jsonb"))
    source: Mapped[str] = mapped_column(server_default="filename")
    __table_args__ = (
        Index("ix_title_sort", "sort_name", "id"),
        Index(
            "ix_title_name_trgm", "name", postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )


class TitleRollup(Base):
    """Per-title summary, so list and overview requests never aggregate files."""

    __tablename__ = "title_rollup"
    title_id: Mapped[int] = mapped_column(
        ForeignKey("title.id", ondelete="CASCADE"), primary_key=True
    )
    file_count: Mapped[int]
    pending_count: Mapped[int]
    dismissed_count: Mapped[int]
    attention_count: Mapped[int]
    # Counts of files that are not dismissed, one column per status.
    n_error: Mapped[int]
    n_missing: Mapped[int]
    n_bitmap_only: Mapped[int]
    n_unknown: Mapped[int]
    n_derivable: Mapped[int]
    n_fixable_untagged: Mapped[int]
    n_not_applicable: Mapped[int]
    n_ok_tagged: Mapped[int]
    worst_status: Mapped[str | None]
    worst_rank: Mapped[int] = mapped_column(SmallInteger)
    statuses: Mapped[list[str]] = mapped_column(ARRAY(Text))  # without dismissed files
    all_statuses: Mapped[list[str]] = mapped_column(ARRAY(Text))
    languages: Mapped[list[str]] = mapped_column(ARRAY(Text))
    roots: Mapped[list[str]] = mapped_column(ARRAY(Text))
    containers: Mapped[list[str]] = mapped_column(ARRAY(Text))
    formats: Mapped[list[str]] = mapped_column(ARRAY(Text))
    has_pgs: Mapped[bool]
    other_name: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    added_at: Mapped[datetime]


class MediaFile(Base):
    __tablename__ = "media_file"
    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(unique=True)
    root: Mapped[str]
    size: Mapped[int] = mapped_column(BigInteger)
    mtime_ns: Mapped[int] = mapped_column(BigInteger)
    sidecar_sig: Mapped[str] = mapped_column(server_default="")
    container: Mapped[str | None]
    duration: Mapped[float | None] = mapped_column(Float)
    kind: Mapped[str]  # movie, episode, unknown
    guessed_title: Mapped[str]
    guessed_year: Mapped[int | None]
    season: Mapped[int | None]
    episode: Mapped[int | None]
    title_id: Mapped[int] = mapped_column(ForeignKey("title.id"))
    scan_state: Mapped[str] = mapped_column(server_default="pending")  # pending, done, error
    last_probed_at: Mapped[datetime | None]
    error: Mapped[str | None]
    error_transient: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    missing_since: Mapped[datetime | None]
    added_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # Copied from classification, override and tracks so filters use one table.
    status: Mapped[str | None]  # effective status, after overrides
    dismissed: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    main_language: Mapped[str | None]
    sub_formats: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    has_pgs: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    other_name: Mapped[bool] = mapped_column(  # a subtitle file has, see SubtitleTrack
        Boolean, server_default=text("false")
    )
    unclear_subtitles: Mapped[list[str]] = mapped_column(  # may be for another video
        ARRAY(Text), server_default=text("'{}'")
    )

    search: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('simple', translate(path, '/._-()[]', '         '))", persisted=True
        ),
        deferred=True,
    )
    __table_args__ = (
        Index("ix_media_file_title", "title_id"),
        Index("ix_media_file_root", "root"),
        Index("ix_media_file_search", "search", postgresql_using="gin"),
        Index(
            "ix_media_file_path_trgm", "path", postgresql_using="gin",
            postgresql_ops={"path": "gin_trgm_ops"},
        ),
    )


class AudioTrack(Base):
    __tablename__ = "audio_track"
    id: Mapped[int] = mapped_column(primary_key=True)
    file_id: Mapped[int] = mapped_column(
        ForeignKey("media_file.id", ondelete="CASCADE"), index=True
    )
    index: Mapped[int]
    codec: Mapped[str | None]
    language: Mapped[str | None]
    title: Mapped[str | None]
    channels: Mapped[int | None]
    is_default: Mapped[bool]


class SubtitleTrack(Base):
    __tablename__ = "subtitle_track"
    id: Mapped[int] = mapped_column(primary_key=True)
    file_id: Mapped[int] = mapped_column(
        ForeignKey("media_file.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[str]  # embedded, external
    path: Mapped[str | None]  # external only
    index: Mapped[int | None]  # embedded only
    codec: Mapped[str | None]
    format_kind: Mapped[str]  # text, bitmap
    language: Mapped[str | None]
    title: Mapped[str | None]
    is_default: Mapped[bool]
    is_forced: Mapped[bool]
    frame_count: Mapped[int | None] = mapped_column(BigInteger)
    byte_count: Mapped[int | None] = mapped_column(BigInteger)
    duration: Mapped[float | None] = mapped_column(Float)
    stats_source: Mapped[str]  # tag, index, packet_count, sidecar, none
    other_name: Mapped[bool] = mapped_column(  # than the video; external only
        Boolean, server_default=text("false")
    )


class Classification(Base):
    """What the rules computed. Overrides are applied on top, never stored here."""

    __tablename__ = "classification"
    file_id: Mapped[int] = mapped_column(
        ForeignKey("media_file.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str]
    main_audio_language: Mapped[str | None]
    main_language_source: Mapped[str | None]  # see classify/rules.py
    matched_track_id: Mapped[int | None] = mapped_column(
        # Indexed, or deleting a track would scan this table for references.
        ForeignKey("subtitle_track.id", ondelete="SET NULL"), index=True
    )
    reasons: Mapped[list]
    rules_version: Mapped[str] = mapped_column(index=True)
    computed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Override(Base):
    __tablename__ = "override"
    id: Mapped[int] = mapped_column(primary_key=True)
    title_id: Mapped[int | None] = mapped_column(ForeignKey("title.id", ondelete="CASCADE"))
    file_id: Mapped[int | None] = mapped_column(ForeignKey("media_file.id", ondelete="CASCADE"))
    action: Mapped[str]  # dismiss, not_applicable, force_status, set_language
    value: Mapped[str | None]
    reason: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    __table_args__ = (
        CheckConstraint("num_nonnulls(title_id, file_id) = 1", name="ck_override_target"),
        UniqueConstraint(
            "title_id", "file_id", "action",
            name="uq_override_target_action", postgresql_nulls_not_distinct=True,
        ),
        Index("ix_override_file", "file_id"),
    )


class Job(Base):
    __tablename__ = "job"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    type: Mapped[str]  # SCAN, PROBE, COUNT_PACKETS, RECLASSIFY
    file_id: Mapped[int | None] = mapped_column(ForeignKey("media_file.id", ondelete="CASCADE"))
    priority: Mapped[int]
    state: Mapped[str] = mapped_column(server_default="queued")  # queued, running, done, failed
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    error: Mapped[str | None]
    locked_by: Mapped[str | None]
    lease_expires_at: Mapped[datetime | None]
    run_after: Mapped[datetime] = mapped_column(server_default=func.now())
    queued_reason: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    progress: Mapped[dict | None] = mapped_column(JSONB)  # while running: see probe/meter.py
    __table_args__ = (
        Index(
            "uq_job_open", "type", "file_id", unique=True,
            postgresql_where=text("state IN ('queued', 'running')"),
            postgresql_nulls_not_distinct=True,
        ),
        Index(
            "ix_job_queue", "type", "priority", "id",
            postgresql_where=text("state = 'queued'"),
        ),
        Index(
            "ix_job_lease", "lease_expires_at", postgresql_where=text("state = 'running'")
        ),
        Index("ix_job_file", "file_id"),
    )


class ScanRun(Base):
    __tablename__ = "scan_run"
    id: Mapped[int] = mapped_column(primary_key=True)
    state: Mapped[str] = mapped_column(server_default="running")  # running, done, failed
    current_root: Mapped[str | None]
    files_seen: Mapped[int] = mapped_column(server_default="0")
    files_new: Mapped[int] = mapped_column(server_default="0")
    files_changed: Mapped[int] = mapped_column(server_default="0")
    files_missing: Mapped[int] = mapped_column(server_default="0")
    files_skipped: Mapped[int] = mapped_column(server_default="0")
    warnings: Mapped[list] = mapped_column(server_default=text("'[]'::jsonb"))
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]


class ScanChange(Base):
    """What a scan found out about one file. Kept for a while: see Scanner._tidy_changes."""

    __tablename__ = "scan_change"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("scan_run.id", ondelete="CASCADE"))
    # new, changed, gone, returned, replaced, or library: a folder's first scan, as one row
    kind: Mapped[str]
    file_id: Mapped[int | None] = mapped_column(ForeignKey("media_file.id", ondelete="CASCADE"))
    old_file_id: Mapped[int | None] = mapped_column(  # replaced: the one that is gone
        ForeignKey("media_file.id", ondelete="CASCADE")
    )
    status_before: Mapped[str | None]
    old_size: Mapped[int | None] = mapped_column(BigInteger)
    size: Mapped[int | None] = mapped_column(BigInteger)
    video_changed: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    subtitles: Mapped[str | None]  # files next to the video: added, removed, changed
    root: Mapped[str | None]  # library only
    files: Mapped[int | None]  # library only
    __table_args__ = (
        Index("ix_scan_change_run", "run_id", "id"),
        Index("ix_scan_change_file", "file_id", "id"),
        Index(
            "ix_scan_change_old_file", "old_file_id",
            postgresql_where=text("old_file_id IS NOT NULL"),
        ),
    )


class ScanPause(Base):
    """At most one row; none means that scans were never paused."""

    __tablename__ = "scan_pause"
    __table_args__ = (CheckConstraint("id = 1", name="ck_scan_pause_one_row"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False, server_default="1")
    paused: Mapped[bool]
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeat"
    worker_id: Mapped[str] = mapped_column(primary_key=True)
    hostname: Mapped[str]
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    gave_way_at: Mapped[datetime | None]  # to other programs that use the disks
