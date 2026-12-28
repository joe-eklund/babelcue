"""Apply classifications and overrides to the database, and keep title_rollup in step.

Lock order everywhere: job, then media_file, then title. Rollups are computed after
locking the title, so two workers finishing episodes of one series cannot overwrite
each other's counts.
"""

from collections.abc import Iterable

from sqlalchemy import bindparam, delete, select, text
from sqlalchemy.dialects.postgresql import ARRAY, INTEGER, insert
from sqlalchemy.orm import Session

from app.classify.rules import Audio, Result, Subtitle, Thresholds, classify
from app.config import Settings
from app.models import (
    ATTENTION_STATUSES,
    STATUSES,
    AudioTrack,
    Classification,
    MediaFile,
    Override,
    SubtitleTrack,
)

_COUNTS = ",\n".join(
    f"count(*) FILTER (WHERE NOT dismissed AND status = '{s}') AS n_{s.lower()}" for s in STATUSES
)
_RANKED = ", ".join(f"'{s}'" for s in STATUSES)
_ATTENTION = ", ".join(f"'{s}'" for s in ATTENTION_STATUSES)
_ROLLUP_COLUMNS = [
    "title_id", "file_count", "pending_count", "dismissed_count", "attention_count",
    *(f"n_{s.lower()}" for s in STATUSES),
    "worst_rank", "worst_status", "statuses", "all_statuses", "languages", "roots",
    "containers", "formats", "has_pgs", "other_name", "added_at",
]

ROLLUP_SELECT = f"""
    WITH agg AS (
        SELECT title_id,
            count(*) AS file_count,
            count(*) FILTER (WHERE status IS NULL) AS pending_count,
            count(*) FILTER (WHERE dismissed) AS dismissed_count,
            count(*) FILTER (WHERE NOT dismissed AND status IN ({_ATTENTION})) AS attention_count,
            {_COUNTS},
            coalesce(min(array_position(ARRAY[{_RANKED}], status))
                FILTER (WHERE NOT dismissed), 99) AS worst_rank,
            coalesce(array_agg(DISTINCT status)
                FILTER (WHERE NOT dismissed AND status IS NOT NULL), '{{}}') AS statuses,
            coalesce(array_agg(DISTINCT status)
                FILTER (WHERE status IS NOT NULL), '{{}}') AS all_statuses,
            coalesce(array_agg(DISTINCT main_language)
                FILTER (WHERE main_language IS NOT NULL), '{{}}') AS languages,
            array_agg(DISTINCT root) AS roots,
            coalesce(array_agg(DISTINCT container)
                FILTER (WHERE container IS NOT NULL), '{{}}') AS containers,
            bool_or(has_pgs) AS has_pgs,
            bool_or(other_name) AS other_name,
            max(added_at) AS added_at
        FROM media_file
        WHERE missing_since IS NULL AND (:everything OR title_id = ANY(:ids))
        GROUP BY title_id
    ), fmt AS (
        SELECT title_id, array_agg(DISTINCT f) AS formats
        FROM media_file, unnest(sub_formats) AS f
        WHERE missing_since IS NULL AND (:everything OR title_id = ANY(:ids))
        GROUP BY title_id
    )
    SELECT agg.*, (ARRAY[{_RANKED}])[worst_rank] AS worst_status,
        coalesce(fmt.formats, '{{}}') AS formats
    FROM agg LEFT JOIN fmt USING (title_id)
"""

_UPSERT_ROLLUP = text(f"""
    INSERT INTO title_rollup ({", ".join(_ROLLUP_COLUMNS)})
    SELECT {", ".join(_ROLLUP_COLUMNS)} FROM ({ROLLUP_SELECT}) AS fresh
    ON CONFLICT (title_id) DO UPDATE SET
    {", ".join(f"{c} = excluded.{c}" for c in _ROLLUP_COLUMNS[1:])}
""").bindparams(bindparam("ids", type_=ARRAY(INTEGER)))


def refresh_rollups(s: Session, title_ids: Iterable[int]) -> None:
    ids = sorted(set(title_ids))
    if not ids:
        return
    s.flush()
    s.execute(
        text("SELECT id FROM title WHERE id = ANY(:ids) ORDER BY id FOR NO KEY UPDATE"),
        {"ids": ids},
    )
    s.execute(_UPSERT_ROLLUP, {"ids": ids, "everything": False})
    s.execute(
        text("""
            DELETE FROM title_rollup r WHERE title_id = ANY(:ids) AND NOT EXISTS (
                SELECT 1 FROM media_file f
                WHERE f.title_id = r.title_id AND f.missing_since IS NULL)
        """),
        {"ids": ids},
    )


# A file's own override beats its title's. Dismissing never changes the status.
_EFFECTIVE = text("""
    UPDATE media_file f SET status = e.status, dismissed = e.dismissed,
        main_language = e.main_language
    FROM (
        SELECT m.id,
            coalesce(o.status, CASE WHEN m.scan_state = 'error' THEN 'ERROR' ELSE c.status END)
                AS status,
            EXISTS (SELECT 1 FROM override d WHERE d.action = 'dismiss'
                AND (d.file_id = m.id OR d.title_id = m.title_id)) AS dismissed,
            c.main_audio_language AS main_language
        FROM media_file m
        LEFT JOIN classification c ON c.file_id = m.id
        LEFT JOIN LATERAL (
            SELECT CASE action WHEN 'not_applicable' THEN 'NOT_APPLICABLE' ELSE value END
                AS status
            FROM override WHERE action IN ('not_applicable', 'force_status')
                AND (file_id = m.id OR title_id = m.title_id)
            ORDER BY file_id IS NULL, created_at DESC, id DESC LIMIT 1
        ) o ON true
        WHERE m.id = ANY(:ids)
    ) e
    WHERE f.id = e.id
""")


def lock_files(s: Session, file_ids: Iterable[int]) -> None:
    s.execute(
        text("SELECT id FROM media_file WHERE id = ANY(:ids) ORDER BY id FOR NO KEY UPDATE"),
        {"ids": sorted(set(file_ids))},
    )


def refresh_files(s: Session, file_ids: Iterable[int]) -> None:
    """Recompute effective status and the rollups of the affected titles."""
    ids = sorted(set(file_ids))
    if not ids:
        return
    s.flush()
    lock_files(s, ids)
    s.execute(_EFFECTIVE, {"ids": ids})
    titles = s.scalars(select(MediaFile.title_id).where(MediaFile.id.in_(ids)).distinct())
    refresh_rollups(s, titles)
    s.expire_all()


def _label(track: SubtitleTrack) -> str:
    if track.source == "external":
        return f"Sidecar \"{track.path.rsplit('/', 1)[-1]}\""
    return f"Track #{track.index}"


def _language_override(s: Session, file_id: int) -> str | None:
    return s.scalar(
        select(Override.value)
        .join(MediaFile, MediaFile.id == file_id)
        .where(
            Override.action == "set_language",
            (Override.file_id == file_id) | (Override.title_id == MediaFile.title_id),
        )
        .order_by(Override.file_id.is_(None))
        .limit(1)
    )


def classify_file(s: Session, settings: Settings, file_id: int) -> Result | None:
    """Classify from the stored tracks. The caller then calls refresh_files()."""
    if s.scalar(select(MediaFile.scan_state).where(MediaFile.id == file_id)) == "error":
        return None
    audio = s.scalars(
        select(AudioTrack).where(AudioTrack.file_id == file_id).order_by(AudioTrack.index)
    )
    # The first of several that would do is used: embedded tracks, then the best names.
    subs = s.scalars(
        select(SubtitleTrack).where(SubtitleTrack.file_id == file_id)
        .order_by(SubtitleTrack.source, SubtitleTrack.other_name, SubtitleTrack.index,
                  SubtitleTrack.path)
    ).all()
    result = classify(
        [Audio(a.index, a.language, a.is_default, a.title) for a in audio],
        [
            Subtitle(_label(t), t.language, t.format_kind, t.codec, t.title,
                     t.is_forced, t.frame_count, t.byte_count)
            for t in subs
        ],
        Thresholds(settings.forced_max_ratio, settings.forced_min_frames,
                   settings.forced_min_bytes),
        _language_override(s, file_id),
        settings.languages,
        settings.prefer_original_audio,
    )
    if result.matched is not None and subs[result.matched].other_name:
        result.reasons.append(
            f"{_label(subs[result.matched])} has a different name than the video, so check that it "
            "fits."
        )
    values = {
        "status": result.status,
        "main_audio_language": result.main_language,
        "main_language_source": result.language_source,
        "matched_track_id": subs[result.matched].id if result.matched is not None else None,
        "reasons": result.reasons,
        "rules_version": settings.rules_version,
        "computed_at": text("now()"),
    }
    s.execute(
        insert(Classification).values(file_id=file_id, **values)
        .on_conflict_do_update(index_elements=["file_id"], set_=values)
    )
    return result


def set_error(s: Session, file_id: int, message: str, transient: bool) -> None:
    """The stored tracks describe a file that can no longer be read, so drop them."""
    lock_files(s, [file_id])
    for table in (Classification, AudioTrack, SubtitleTrack):
        s.execute(delete(table).where(table.file_id == file_id))
    s.execute(
        text("""
            UPDATE media_file SET scan_state = 'error', error = :error,
                error_transient = :transient, last_probed_at = now(),
                sub_formats = '{}', has_pgs = false, other_name = false,
                unclear_subtitles = '{}'
            WHERE id = :id
        """),
        {"id": file_id, "error": message, "transient": transient},
    )
    refresh_files(s, [file_id])
