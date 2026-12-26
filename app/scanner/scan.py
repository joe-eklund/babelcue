"""Incremental library scan: compare the disk with media_file and queue probes."""

import logging
from collections.abc import Callable
from itertools import batched

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.classify.store import refresh_rollups
from app.config import Settings
from app.jobs.queue import PROBE, JobQueue
from app.models import MediaFile, ScanRun, Title
from app.scanner.titles import guess
from app.scanner.walker import Found, Walk

log = logging.getLogger(__name__)
BATCH = 500
MAX_WARNINGS = 100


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
        try:
            for root in self.settings.roots:
                self._scan_root(root)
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
                        MediaFile.missing_since, MediaFile.title_id,
                    ).where(MediaFile.root == root)
                )
            }
            s.commit()

        walk = Walk(root, self.settings.extensions, self.settings.is_ignored)
        seen: set[str] = set()
        for batch in batched(walk, BATCH):
            if self.should_stop():
                raise Interrupted
            seen.update(f.path for f in batch)
            self._store(root, batch, known)

        for path in walk.unreadable[:20]:
            self._warn(f"Could not read {path}; its files were left as they are.")
        for path in walk.bad_names[:20]:
            self._warn(f"Skipped {path}: the name is not valid UTF-8.")
        with self.new_session() as s:
            self._progress(s, files_skipped=len(walk.unreadable) + len(walk.bad_names))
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

    def _store(self, root: str, batch: tuple[Found, ...], known: dict) -> None:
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
                touched |= {r.title_id for r in rows}
                self.queue.enqueue(s, PROBE, [r.id for r in rows], reason="new or changed file")
            if returned:
                s.execute(
                    update(MediaFile).where(MediaFile.id.in_([r.id for r in returned]))
                    .values(missing_since=None)
                )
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
            ).returning(MediaFile.id, MediaFile.title_id)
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
            refresh_rollups(s, {r.title_id for r in rows})
            s.commit()
