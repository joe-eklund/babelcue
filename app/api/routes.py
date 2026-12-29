"""JSON API under /api."""

import csv
import io
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import db
from app.api import changes, query
from app.api.query import SORTS, Filters
from app.classify.languages import normalize
from app.classify.store import classify_file, refresh_files
from app.config import Settings, get_settings
from app.jobs.queue import COUNT_PACKETS, PRIORITY_LAST, PRIORITY_USER, PROBE, SCAN, JobQueue
from app.models import (
    STATUSES,
    AudioTrack,
    Classification,
    Job,
    MediaFile,
    Override,
    ScanRun,
    SubtitleTrack,
    Title,
)

router = APIRouter(prefix="/api")


def get_session() -> Iterator[Session]:
    with db.session() as s:
        yield s


Db = Annotated[Session, Depends(get_session)]
Conf = Annotated[Settings, Depends(get_settings)]
FilterArgs = Annotated[Filters, Depends()]


def _columns(row, *skip: str) -> dict:
    return {
        c.name: getattr(row, c.name) for c in row.__table__.columns
        if c.name not in ("search", *skip)
    }


@router.get("/overview")
def overview(s: Db):
    sums = ", ".join(f"coalesce(sum(n_{x.lower()}), 0) AS {x}" for x in STATUSES)
    row = s.execute(text(f"""
        SELECT {sums}, count(*) AS titles, coalesce(sum(file_count), 0) AS files,
            coalesce(sum(pending_count), 0) AS pending,
            coalesce(sum(dismissed_count), 0) AS dismissed
        FROM title_rollup
    """)).mappings().one()
    counts = {k.upper(): int(v) for k, v in row.items()}
    return {
        "statuses": {x: counts[x] for x in STATUSES},
        **{k: counts[k.upper()] for k in ("titles", "files", "pending", "dismissed")},
    }


@router.get("/titles")
def titles(
    s: Db, f: FilterArgs,
    sort: Literal[*SORTS] = "name",
    desc: bool = False,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
):
    return query.list_titles(s, f, sort, desc, page, page_size)


@router.get("/facets")
def facets(s: Db, f: FilterArgs):
    return query.facets(s, f)


@router.get("/titles/{title_id}/files")
def title_files(title_id: int, s: Db, f: FilterArgs):
    title = s.get(Title, title_id)
    if title is None:
        raise HTTPException(404, "No such title")
    overrides = s.scalars(select(Override).where(Override.title_id == title_id))
    return {
        "title": _columns(title),
        "overrides": [_columns(o) for o in overrides],
        "files": query.title_files(s, title_id, f),
    }


@router.get("/files/{file_id}")
def file_detail(file_id: int, s: Db):
    media = s.get(MediaFile, file_id)
    if media is None:
        raise HTTPException(404, "No such file")
    classification = s.get(Classification, file_id)
    tracks = {
        "audio": select(AudioTrack).where(AudioTrack.file_id == file_id)
        .order_by(AudioTrack.index),
        "subtitles": select(SubtitleTrack).where(SubtitleTrack.file_id == file_id)
        .order_by(SubtitleTrack.source, SubtitleTrack.index, SubtitleTrack.path),
        "overrides": select(Override).where(
            (Override.file_id == file_id) | (Override.title_id == media.title_id)
        ).order_by(Override.created_at),
        "history": select(Job).where(Job.file_id == file_id).order_by(Job.id.desc()).limit(20),
    }
    return {
        "file": _columns(media),
        "title": _columns(s.get(Title, media.title_id)),
        "classification": _columns(classification) if classification else None,
        **{name: [_columns(r) for r in s.scalars(q)] for name, q in tracks.items()},
        "changes": changes.of_file(s, file_id),
    }


@router.post("/files/{file_id}/probe", status_code=202)
def probe_again(file_id: int, s: Db):
    media = s.get(MediaFile, file_id)
    if media is None or media.missing_since is not None:
        raise HTTPException(404, "No such file")
    JobQueue().enqueue(s, PROBE, [file_id], PRIORITY_USER, "requested by user")
    s.commit()
    return {"queued": True}


class NewOverride(BaseModel):
    title_id: int | None = None
    file_id: int | None = None
    action: Literal["dismiss", "not_applicable", "force_status", "set_language"]
    value: str | None = None
    reason: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def _check(self):
        if (self.title_id is None) == (self.file_id is None):
            raise ValueError("give either title_id or file_id")
        if self.action == "force_status":
            if self.value not in STATUSES:
                raise ValueError(f"value must be one of {', '.join(STATUSES)}")
        elif self.action == "set_language":
            self.value = normalize(self.value)
            if self.value is None:
                raise ValueError("value must be a language code such as 'en'")
        else:
            self.value = None
        if self.reason:
            self.reason = self.reason.replace("\x00", "").strip() or None
        return self


def _apply_override(s: Session, conf: Settings, override: Override, action: str) -> None:
    if override.file_id is not None:
        ids = [override.file_id]
    else:
        ids = s.scalars(
            select(MediaFile.id).where(MediaFile.title_id == override.title_id)
            .order_by(MediaFile.id)
        ).all()
    if action == "set_language":
        probed = s.scalars(
            select(Classification.file_id).where(Classification.file_id.in_(ids))
            .order_by(Classification.file_id)
        ).all()
        for file_id in probed:
            classify_file(s, conf, file_id)
    refresh_files(s, ids)


@router.post("/overrides", status_code=201)
def create_override(body: NewOverride, s: Db, conf: Conf):
    model, target = (Title, body.title_id) if body.title_id is not None else (
        MediaFile, body.file_id)
    if s.get(model, target) is None:
        raise HTTPException(404, "No such title or file")
    same_target = (
        Override.title_id == body.title_id if body.title_id is not None
        else Override.file_id == body.file_id
    )
    # "Not applicable" and a forced status both set the status: the newest replaces the other.
    if body.action in ("not_applicable", "force_status"):
        s.execute(delete(Override).where(
            same_target, Override.action.in_(["not_applicable", "force_status"])
        ))
    row = s.scalars(
        insert(Override).values(**body.model_dump())
        .on_conflict_do_update(
            constraint="uq_override_target_action",
            set_={"value": body.value, "reason": body.reason, "created_at": text("now()")},
        ).returning(Override)
    ).one()
    saved = _columns(row)
    _apply_override(s, conf, row, body.action)
    s.commit()
    return saved


@router.delete("/overrides/{override_id}", status_code=204)
def delete_override(override_id: int, s: Db, conf: Conf):
    row = s.get(Override, override_id)
    if row is None:
        raise HTTPException(404, "No such override")
    target = Override(title_id=row.title_id, file_id=row.file_id)
    action = row.action
    s.delete(row)
    s.flush()
    _apply_override(s, conf, target, action)
    s.commit()
    return Response(status_code=204)


class PauseIn(BaseModel):
    paused: bool


@router.post("/scan", status_code=202)
def start_scan(s: Db):
    added = JobQueue().enqueue(s, SCAN, priority=PRIORITY_USER, reason="requested by user")
    s.commit()
    return {"queued": bool(added)}


@router.put("/scan/paused", status_code=204)
def set_paused(body: PauseIn, s: Db):
    JobQueue().set_paused(s, body.paused)
    s.commit()
    return Response(status_code=204)


def _probe_seconds_left(s: Session, waiting: int) -> int | None:
    """At the speed of the last 5 minutes. None until enough were finished to tell."""
    done, seconds = s.execute(text("""
        SELECT count(*), extract(epoch FROM now() - min(finished_at)) FROM job
        WHERE type = 'PROBE' AND finished_at > now() - interval '5 minutes'
          AND finished_at > coalesce((SELECT changed_at FROM scan_pause), '-infinity')
    """)).one()
    return round(waiting * float(seconds) / done) if done >= 20 and seconds >= 20 else None


# What a job does to its file. An index is a quick look; a whole file is not.
STEP = f"""CASE WHEN j.type = 'PROBE' THEN 'tracks'
    WHEN j.priority < {PRIORITY_LAST} THEN 'index' ELSE 'whole' END"""
QUEUED_FILE = f"""
    SELECT j.id, j.file_id, {STEP} AS step, f.path, f.size, f.season, f.episode,
        t.name, t.year, j.attempts, j.error, j.started_at, j.progress,
        CASE WHEN j.run_after > now() THEN j.run_after END AS retry_at
    FROM job j JOIN media_file f ON f.id = j.file_id LEFT JOIN title t ON t.id = f.title_id
"""


def _running(s: Session) -> list[dict]:
    return [dict(r) for r in s.execute(text(
        f"{QUEUED_FILE} WHERE j.state = 'running' AND j.type IN ('PROBE', 'COUNT_PACKETS') "
        "ORDER BY j.started_at, j.id"
    )).mappings()]


def _open_steps(s: Session) -> dict[str, dict[str, int]]:
    """Files and bytes that each step still has to do, with the running ones."""
    return {r.step: {"files": r.files, "bytes": int(r.bytes)} for r in s.execute(text(f"""
        SELECT {STEP} AS step, count(*) AS files,
            sum(greatest(f.size - coalesce((j.progress->>'done')::bigint, 0), 0)) AS bytes
        FROM job j JOIN media_file f ON f.id = j.file_id
        WHERE j.state IN ('queued', 'running') AND j.type IN ('PROBE', 'COUNT_PACKETS')
        GROUP BY 1
    """))}


@router.get("/queue")
def queue(
    s: Db,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
):
    """Files with work left, in the order in which the worker takes them."""
    waiting = s.execute(text(f"""
        {QUEUED_FILE} WHERE j.id IN (
            SELECT id FROM job WHERE state = 'queued' AND type IN ('PROBE', 'COUNT_PACKETS')
            ORDER BY type = 'PROBE' DESC, priority, id LIMIT :size OFFSET :skip)
        ORDER BY j.type = 'PROBE' DESC, j.priority, j.id
    """), {"size": page_size, "skip": (page - 1) * page_size}).mappings()
    return {
        "steps": _open_steps(s),
        "running": _running(s),
        "waiting": [dict(w) for w in waiting],
        "total": s.scalar(text("""
            SELECT count(*) FROM job
            WHERE state = 'queued' AND type IN ('PROBE', 'COUNT_PACKETS')
        """)),
    }


@router.get("/changes")
def list_changes(
    s: Db,
    attention: bool = False,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 10,
):
    return changes.list_scans(s, attention, page, page_size)


@router.get("/changes/{run_id}")
def scan_changes(
    run_id: int, s: Db,
    attention: bool = False,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
):
    found = changes.one_scan(s, run_id, attention, page, page_size)
    if found is None:
        raise HTTPException(404, "No such scan")
    return found


@router.get("/changes/{run_id}/episodes")
def changed_episodes(run_id: int, title_id: int, kind: str, s: Db, attention: bool = False):
    return changes.episodes(s, run_id, title_id, kind, attention)


def _counted(s: Session) -> int:
    """Packet counts finished since the oldest waiting one was queued: the progress of
    this round, even when another scan starts meanwhile."""
    return s.scalar(text("""
        SELECT count(*) FROM job WHERE type = 'COUNT_PACKETS' AND finished_at >= (
            SELECT min(created_at) FROM job
            WHERE type = 'COUNT_PACKETS' AND state IN ('queued', 'running'))
    """))


def _next_scan_at(last: ScanRun | None, jobs: dict[str, int], minutes: int) -> datetime | None:
    """When the worker starts the next scan by itself: see Worker._scan_is_due. None while
    that is unknown, because the time counts from the end of the work that is still open."""
    if not minutes or not last or SCAN in jobs or PROBE in jobs:
        return None
    return (last.finished_at or last.started_at) + timedelta(minutes=minutes)


@router.get("/scan")
def scan_status(s: Db, conf: Conf):
    last = s.scalar(select(ScanRun).order_by(ScanRun.id.desc()).limit(1))
    jobs = {type_: n for type_, n in s.execute(text(
        "SELECT type, count(*) FROM job WHERE state IN ('queued', 'running') GROUP BY type"
    ))}
    # The running ones. If there are none, the last one that ran, as a hint to what went wrong.
    workers = [dict(w) for w in s.execute(text("""
        SELECT hostname, started_at, seen_at, seen_at > now() - interval '60 seconds' AS alive
        FROM worker_heartbeat
        WHERE seen_at > now() - interval '60 seconds'
           OR seen_at = (SELECT max(seen_at) FROM worker_heartbeat)
        ORDER BY seen_at DESC LIMIT 10
    """)).mappings()]
    paused = JobQueue().paused(s)
    # Shown a little longer than each wait, or the notice would flicker.
    giving_way = not paused and COUNT_PACKETS in jobs and s.scalar(text("""
        SELECT EXISTS (SELECT 1 FROM worker_heartbeat
                       WHERE gave_way_at > now() - interval '15 seconds')
    """))
    reading = None if paused else next((r for r in _running(s) if r["progress"]), None)
    # While the scan still finds files, the number waiting says little.
    seconds_left = None
    if not paused and SCAN not in jobs and any(w["alive"] for w in workers):
        if PROBE in jobs:
            seconds_left = _probe_seconds_left(s, jobs[PROBE])
        elif reading and reading["progress"]["per_second"]:
            steps = _open_steps(s)
            if "index" not in steps:  # Those may add more whole files.
                seconds_left = round(
                    steps["whole"]["bytes"] / reading["progress"]["per_second"])
    return {
        "last": _columns(last) if last else None,
        "automatic": conf.scan_interval_minutes > 0,
        "next_scan_at":
            None if paused else _next_scan_at(last, jobs, conf.scan_interval_minutes),
        "open_jobs": jobs,
        "paused": paused,
        "giving_way": giving_way,
        "reading": reading,
        "counted": _counted(s) if COUNT_PACKETS in jobs else 0,
        "seconds_left": seconds_left,
        "workers": workers,
    }


@router.get("/version")
def version(conf: Conf):
    return {"version": conf.babelcue_version, "revision": conf.babelcue_revision}


@router.get("/settings")
def settings(conf: Conf):
    return conf.public_view()


def _cell(value):
    """Spreadsheets run cells that start like a formula; a quote disarms them."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


@router.get("/export.csv")
def export(f: FilterArgs):
    def lines():
        with db.session() as s:
            rows = query.export_rows(s, f)
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(rows.keys())
            for chunk in rows.partitions():
                writer.writerows([_cell(v) for v in row] for row in chunk)
                yield buffer.getvalue()
                buffer.seek(0)
                buffer.truncate()
            yield buffer.getvalue()

    return StreamingResponse(
        lines(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="babelcue.csv"'},
    )
