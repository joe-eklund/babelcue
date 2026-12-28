"""Incremental library scan: compare the disk with media_file and queue probes."""

import logging
from collections.abc import Callable
from itertools import batched

from sqlalchemy import exists, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.classify.store import refresh_rollups
from app.config import Settings
from app.jobs.queue import PROBE, JobQueue
from app.models import MediaFile, ScanChange, ScanRun, Title
from app.scanner.titles import guess
from app.scanner.walker import Found, Walk

log = logging.getLogger(__name__)
BATCH = 500
MAX_WARNINGS = 100
KEEP_CHANGES_DAYS = 90

# An upgrade often has another file name: one file gone, and a new one for the same movie or
# episode. Only when there is exactly one of each is it clear which replaced which.
_PAIR_REPLACED = text("""
    WITH found AS (
        SELECT c.id, c.kind, f.title_id, f.season, f.episode
        FROM scan_change c JOIN media_file f ON f.id = c.file_id
        WHERE c.run_id = :run AND c.kind IN ('new', 'gone')
          AND (f.kind = 'movie' OR f.episode IS NOT NULL)
    ), pairs AS (
        SELECT min(id) FILTER (WHERE kind = 'new') AS new_id,
            min(id) FILTER (WHERE kind = 'gone') AS gone_id
        FROM found GROUP BY title_id, season, episode
        HAVING count(*) FILTER (WHERE kind = 'new') = 1
           AND count(*) FILTER (WHERE kind = 'gone') = 1
    ), gone AS (
        DELETE FROM scan_change c USING pairs WHERE c.id = pairs.gone_id
        RETURNING pairs.new_id, c.file_id, c.old_size, c.status_before
    )
    UPDATE scan_change c SET kind = 'replaced', old_file_id = gone.file_id,
        old_size = gone.old_size, status_before = gone.status_before
    FROM gone WHERE c.id = gone.new_id
""")


def _change(row, found: Found) -> dict:
    """What differs from the known file."""
    subtitles = None
    if row.sidecar_sig != found.sidecar_sig:
        subtitles = ("added" if not row.sidecar_sig
                     else "removed" if not found.sidecar_sig else "changed")
    return {
        "kind": "changed" if row.missing_since is None else "returned",
        "status_before": row.status, "old_size": row.size, "size": found.size,
        "video_changed": (row.size, row.mtime_ns) != (found.size, found.mtime_ns),
        "subtitles": subtitles,
    }


class Interrupted(Exception):
    """The worker is shutting down or scans were paused; the job starts again later."""


class Scanner:
    def __init__(
        self, new_session: Callable[[], Session], settings: Settings, queue: JobQueue,
        should_stop: Callable[[], bool] = lambda: False,
    ):
        self.new_session = new_session
        self.settings = settings
        self.queue = queue
        self.should_stop = should_stop
        self.title_ids: dict[str, int] = {}
        self.warnings: list[str] = []

    def run(self) -> int:
        with self.new_session() as s:
            s.execute(
                update(ScanRun).where(ScanRun.state == "running")
                .values(state="interrupted", finished_at=func.now())
            )
            run = ScanRun()
            s.add(run)
            s.commit()
            self.run_id = run.id
            self.scanned_before = s.scalar(select(exists().where(ScanRun.state == "done")))
        try:
            for root in self.settings.roots:
                self._scan_root(root)
            self._tidy_changes()
        except Interrupted:
            self._finish("interrupted")
            raise
        except Exception:
            self._finish("failed")
            raise
        self._finish("done")
        return self.run_id

    def _finish(self, state: str) -> None:
        with self.new_session() as s:
            s.execute(
                update(ScanRun).where(ScanRun.id == self.run_id)
                .values(state=state, finished_at=func.now(), warnings=self.warnings,
                        current_root=None)
            )
            s.commit()

    def _tidy_changes(self) -> None:
        with self.new_session() as s:
            s.execute(_PAIR_REPLACED, {"run": self.run_id})
            s.execute(
                text("""
                    DELETE FROM scan_change c USING scan_run r WHERE r.id = c.run_id
                      AND r.started_at < now() - make_interval(days => :days)
                """),
                {"days": KEEP_CHANGES_DAYS},
            )
            s.commit()

    def _record(self, s: Session, changes: list[dict]) -> None:
        if changes:
            empty = dict.fromkeys(
                ("file_id", "status_before", "old_size", "size", "subtitles", "root", "files")
            ) | {"run_id": self.run_id, "video_changed": False}
            s.execute(insert(ScanChange), [empty | c for c in changes])

    def _warn(self, message: str) -> None:
        log.warning(message)
        if len(self.warnings) < MAX_WARNINGS:
            self.warnings.append(message)

    def _progress(self, s: Session, **deltas) -> None:
        s.execute(
            update(ScanRun).where(ScanRun.id == self.run_id)
            .values({k: getattr(ScanRun, k) + v for k, v in deltas.items()})
        )

    def _scan_root(self, root: str) -> None:
        with self.new_session() as s:
            s.execute(
                update(ScanRun).where(ScanRun.id == self.run_id).values(current_root=root)
            )
            known = {
                row.path: row
                for row in s.execute(
                    select(
                        MediaFile.id, MediaFile.path, MediaFile.size, MediaFile.mtime_ns,
                        MediaFile.sidecar_sig, MediaFile.scan_state, MediaFile.error_transient,
                        MediaFile.missing_since, MediaFile.title_id, MediaFile.status,
                    ).where(MediaFile.root == root)
                )
            }
            s.commit()

        # The first scan finds the whole library: one entry says so, instead of thousands.
        first = not known or not self.scanned_before
        walk = Walk(root, self.settings.extensions, self.settings.is_ignored)
        seen: set[str] = set()
        for batch in batched(walk, BATCH):
            if self.should_stop():
                raise Interrupted
            seen.update(f.path for f in batch)
            self._store(root, batch, known, first)

        for path in walk.unreadable[:20]:
            self._warn(f"Could not read {path}; its files were left as they are.")
        for path in walk.bad_names[:20]:
            self._warn(f"Skipped {path}: the name is not valid UTF-8.")
        with self.new_session() as s:
            self._progress(s, files_skipped=len(walk.unreadable) + len(walk.bad_names))
            if first and seen:
                self._record(s, [{"kind": "library", "root": root, "files": len(seen)}])
            s.commit()

        gone = [r for p, r in known.items() if p not in seen and r.missing_since is None]
        if not seen:
            # An unmounted share looks exactly like an empty folder.
            if gone or root in walk.unreadable:
                self._warn(
                    f"{root} is empty or unreadable. Its {len(gone)} known files were kept."
                )
            else:
                self._warn(f"No video files found in {root}.")
            return
        gone = [r for r in gone if not walk.is_protected(r.path)]
        for batch in batched(gone, BATCH):
            self._mark_missing(batch)

    def _store(self, root: str, batch: tuple[Found, ...], known: dict, first: bool) -> None:
        upserts, returned, probe_again, new = [], [], [], 0
        for found in batch:
            row = known.get(found.path)
            stamp = (found.size, found.mtime_ns, found.sidecar_sig)
            if row is None or stamp != (row.size, row.mtime_ns, row.sidecar_sig):
                upserts.append(found)
                new += row is None
                continue
            if row.missing_since is not None:
                returned.append(row)
            # 'pending' without an open job should not happen, but heals itself here.
            if row.scan_state == "pending" or (
                row.scan_state == "error" and row.error_transient
            ):
                probe_again.append(row.id)

        with self.new_session() as s:
            self._progress(
                s, files_seen=len(batch), files_new=new, files_changed=len(upserts) - new
            )
            touched = {r.title_id for r in returned}
            if upserts:
                rows = self._upsert(s, root, upserts)
                ids = {r.path: r.id for r in rows}
                self._record(s, [
                    {"file_id": ids[f.path]} | (
                        _change(known[f.path], f) if f.path in known
                        else {"kind": "new", "size": f.size}
                    )
                    for f in upserts if f.path in known or not first
                ])
                touched |= {r.title_id for r in rows}
                self.queue.enqueue(s, PROBE, [r.id for r in rows], reason="new or changed file")
            if returned:
                s.execute(
                    update(MediaFile).where(MediaFile.id.in_([r.id for r in returned]))
                    .values(missing_since=None)
                )
                self._record(s, [
                    {"file_id": r.id, "kind": "returned", "status_before": r.status,
                     "size": r.size}
                    for r in returned
                ])
            if probe_again:
                self.queue.enqueue(s, PROBE, probe_again, reason="earlier probe did not finish")
            refresh_rollups(s, touched)
            s.commit()

    def _upsert(self, s: Session, root: str, files: list[Found]):
        guesses = {f.path: guess(f.path, root) for f in files}
        wanted = {g.key: g for g in guesses.values() if g.key not in self.title_ids}
        fresh: dict[str, int] = {}
        if wanted:
            s.execute(
                insert(Title)
                .values([
                    {"key": g.key, "kind": g.title_kind, "name": g.name,
                     "sort_name": g.sort_name, "year": g.year}
                    for g in sorted(wanted.values(), key=lambda g: g.key)
                ])
                .on_conflict_do_nothing(index_elements=["key"])
            )
            fresh = dict(
                s.execute(select(Title.key, Title.id).where(Title.key.in_(wanted))).all()
            )
        ids = self.title_ids | fresh
        statement = insert(MediaFile).values([
            {
                "path": f.path, "root": root, "size": f.size, "mtime_ns": f.mtime_ns,
                "sidecar_sig": f.sidecar_sig, "kind": g.file_kind, "guessed_title": g.name,
                "guessed_year": g.year, "season": g.season, "episode": g.episode,
                "title_id": ids[g.key],
            }
            for f in files
            for g in [guesses[f.path]]
        ])
        rows = s.execute(
            statement.on_conflict_do_update(
                index_elements=["path"],
                set_={
                    **{c: statement.excluded[c] for c in ("size", "mtime_ns", "sidecar_sig")},
                    "scan_state": "pending",
                    "missing_since": None,
                },
            ).returning(MediaFile.id, MediaFile.title_id, MediaFile.path)
        ).all()
        self.title_ids = ids
        return rows

    def _mark_missing(self, rows) -> None:
        """Soft delete: a file that comes back keeps its overrides and results."""
        ids = [r.id for r in rows]
        with self.new_session() as s:
            s.execute(
                update(MediaFile).where(MediaFile.id.in_(ids)).values(missing_since=func.now())
            )
            s.execute(
                text("DELETE FROM job WHERE state = 'queued' AND file_id = ANY(:ids)"),
                {"ids": ids},
            )
            self._progress(s, files_missing=len(ids))
            self._record(s, [
                {"file_id": r.id, "kind": "gone", "status_before": r.status, "old_size": r.size}
                for r in rows
            ])
            refresh_rollups(s, {r.title_id for r in rows})
            s.commit()
