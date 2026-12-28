"""Worker entrypoint: python -m app.worker (or --check, used as healthcheck)."""

import logging
import os
import signal
import socket
import sys
import threading
import time
import uuid
from datetime import timedelta

from sqlalchemy import exists, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError

from app import db
from app.classify.store import set_error
from app.config import Settings, get_settings
from app.jobs.handlers import Handlers
from app.jobs.queue import (
    COUNT_PACKETS,
    PROBE,
    RECLASSIFY,
    SCAN,
    Claim,
    JobQueue,
    LostLease,
)
from app.models import Classification, Job, ScanRun, WorkerHeartbeat
from app.scanner.scan import Interrupted

log = logging.getLogger("app.worker")
IDLE_SECONDS = 2
ERROR_PAUSE = 5


class Worker:
    def __init__(self, settings: Settings, new_session=db.session):
        self.settings = settings
        self.new_session = new_session
        self.hostname = socket.gethostname()
        self.id = f"{self.hostname}:{os.getpid()}:{uuid.uuid4().hex[:8]}"
        self.queue = JobQueue(settings.job_lease_seconds, settings.job_max_attempts)
        self.stop = threading.Event()
        self.handlers = Handlers(
            new_session, settings, self.queue, self._should_stop, self._gave_way)
        self._told_at = float("-inf")
        self._active: dict[Claim, float | None] = {}  # claim -> renewal deadline
        self._lock = threading.Lock()

    def _should_stop(self) -> bool:
        if self.stop.is_set():
            return True
        with self.new_session() as s:
            return self.queue.paused(s)

    def _gave_way(self) -> None:
        """Let the pages show it. Called every second, which is more often than they need."""
        if time.monotonic() - self._told_at < 5:
            return
        self._told_at = time.monotonic()
        with self.new_session() as s:
            s.execute(
                update(WorkerHeartbeat).where(WorkerHeartbeat.worker_id == self.id)
                .values(gave_way_at=func.now())
            )
            s.commit()

    def run_one(self, types: list[str]) -> bool:
        """Claim and run one job. Returns False if there was nothing to do."""
        claim = None
        for type_ in types:
            with self.new_session() as s:
                claim = self.queue.claim(s, type_, self.id)
            if claim:
                break
        if claim is None:
            return False
        limit = self.handlers.timeout(claim)
        with self._lock:
            self._active[claim] = time.monotonic() + limit if limit else None
        try:
            self.handlers.run(claim)
        except LostLease:
            log.warning("lost the lease on %s job %s; result dropped", claim.type, claim.id)
        except Interrupted:
            self._settle(claim, lambda s: self.queue.release(s, claim))
        except OperationalError:
            raise  # Database trouble: the lease expires and the job runs again.
        except Exception as exc:
            log.exception("%s job %s failed", claim.type, claim.id)
            message = f"Internal error: {type(exc).__name__}: {exc}".replace("\x00", "")[:500]

            def give_up(s):
                self.queue.fail(s, claim, message)
                if claim.type == PROBE:
                    set_error(s, claim.file_id, message, transient=False)

            self._settle(claim, give_up)
        finally:
            with self._lock:
                self._active.pop(claim, None)
        return True

    def _settle(self, claim: Claim, action) -> None:
        try:
            with self.new_session() as s:
                action(s)
                s.commit()
        except LostLease:
            pass

    def _loop(self, types: list[str]) -> None:
        while not self.stop.is_set():
            try:
                if not self.run_one(types):
                    self.stop.wait(IDLE_SECONDS)
            except Exception as exc:
                log.warning("job loop error: %s; continuing", exc)
                self.stop.wait(ERROR_PAUSE)

    def maintain(self) -> None:
        """Renew leases, write the heartbeat, recover dead jobs, start periodic scans."""
        now = time.monotonic()
        with self._lock:
            claims = [c for c, end in self._active.items() if end is None or now < end]
        with self.new_session() as s:
            self.queue.renew(s, claims)
            s.execute(
                insert(WorkerHeartbeat).values(worker_id=self.id, hostname=self.hostname)
                .on_conflict_do_update(index_elements=["worker_id"], set_={"seen_at": func.now()})
            )
            s.execute(text(
                "DELETE FROM worker_heartbeat WHERE seen_at < now() - interval '1 day'"
            ))
            s.commit()
            for type_, file_id in self.queue.recover_expired(s):
                if type_ == PROBE:
                    set_error(
                        s, file_id, "Probing this file stopped the worker repeatedly.", False
                    )
            s.commit()
            if self._scan_is_due(s):
                self.queue.enqueue(s, SCAN, reason="periodic scan")
            s.commit()

    def _scan_is_due(self, s) -> bool:
        minutes = self.settings.scan_interval_minutes
        if not minutes or self.queue.paused(s):
            return False
        # Counted from the end of the last scan, and only once the files it found are read.
        # Otherwise a scan that outlasts the interval would be followed by another at once.
        busy = select(Job.id).where(
            Job.type.in_([SCAN, PROBE]), Job.state.in_(["queued", "running"])
        )
        recent = select(ScanRun.id).where(
            func.coalesce(ScanRun.finished_at, ScanRun.started_at)
            > func.now() - timedelta(minutes=minutes)
        )
        return not s.scalar(select(exists(busy) | exists(recent)))

    def _queue_reclassify(self) -> None:
        with self.new_session() as s:
            outdated = select(Classification.file_id).where(
                Classification.rules_version != self.settings.rules_version
            )
            if s.scalar(select(exists(outdated))):
                self.queue.enqueue(s, RECLASSIFY, reason="classification settings changed")
                s.commit()

    def run(self) -> None:
        self._queue_reclassify()
        counting = [COUNT_PACKETS] if self.settings.count_packets_enabled else []
        # Only one thread counts packets: that reads whole files.
        plans = [[SCAN, RECLASSIFY], [PROBE, *counting]]
        plans += [[PROBE]] * (self.settings.effective_probe_concurrency - 1)
        threads = [
            threading.Thread(target=self._loop, args=(types,), daemon=True) for types in plans
        ]
        self.maintain()
        for thread in threads:
            thread.start()
        log.info("worker %s started, %d probe threads", self.id, len(plans) - 1)
        while not self.stop.wait(min(10, self.settings.job_lease_seconds / 3)):
            try:
                self.maintain()
            except Exception as exc:
                log.warning("maintenance failed: %s; continuing", exc)
        log.info("stopping")
        deadline = time.monotonic() + 8  # Compose kills the container after 10 s.
        for thread in threads:
            thread.join(max(0, deadline - time.monotonic()))
        with self._lock:
            unfinished = list(self._active)
        for claim in unfinished:
            self._settle(claim, lambda s, c=claim: self.queue.release(s, c))
        self._sign_off()

    def _sign_off(self) -> None:
        """Leave no entry behind: a new container has a new name, so they would pile up."""
        try:
            with self.new_session() as s:
                s.execute(
                    text("DELETE FROM worker_heartbeat WHERE worker_id = :id"), {"id": self.id}
                )
                s.commit()
        except Exception as exc:  # The daily cleanup removes it instead.
            log.warning("could not remove this worker's entry: %s", exc)


def check() -> int:
    """Healthy if a worker on this host wrote a heartbeat in the last minute."""
    with db.session() as s:
        recent = select(WorkerHeartbeat.worker_id).where(
            WorkerHeartbeat.hostname == socket.gethostname(),
            WorkerHeartbeat.seen_at > func.now() - text("interval '60 seconds'"),
        )
        return 0 if s.scalar(select(exists(recent))) else 1


def main() -> int:
    if "--check" in sys.argv:
        return check()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("alembic").setLevel(logging.WARNING)
    worker = Worker(get_settings())
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: worker.stop.set())
    db.wait_for_db()
    db.wait_for_schema()
    worker.run()
    return 0


if __name__ == "__main__":
    # os._exit: a probe stuck on a dead mount must not keep the process alive.
    code = main()
    logging.shutdown()
    os._exit(code)
