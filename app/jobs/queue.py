"""Job queue in PostgreSQL. Everything else goes through JobQueue, so it can be swapped."""

import json
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

SCAN, PROBE, COUNT_PACKETS, RECLASSIFY = "SCAN", "PROBE", "COUNT_PACKETS", "RECLASSIFY"

# Lower runs first.
PRIORITY_USER = 10
PRIORITY_NORMAL = 50
PRIORITY_LOW = 90
PRIORITY_LAST = 95


class LostLease(Exception):
    """Another worker owns the job now; the current result must be discarded."""


@dataclass(frozen=True)
class Claim:
    id: int
    type: str
    file_id: int | None
    attempts: int
    worker_id: str
    priority: int = PRIORITY_NORMAL


class JobQueue:
    def __init__(self, lease_seconds: int = 60, max_attempts: int = 5):
        self.lease_seconds = lease_seconds
        self.max_attempts = max_attempts

    def enqueue(
        self, s: Session, type_: str, file_ids: Iterable[int | None] = (None,),
        priority: int = PRIORITY_NORMAL, reason: str | None = None,
    ) -> int:
        """Add jobs. A file that already has an open job of this type is skipped,
        except that a more urgent request raises the priority of a queued one."""
        done = s.execute(
            text("""
                INSERT INTO job (type, file_id, priority, queued_reason)
                SELECT :type, f, :priority, :reason FROM unnest(CAST(:ids AS int[])) AS f
                ON CONFLICT (type, file_id) WHERE state IN ('queued', 'running')
                DO UPDATE SET priority = excluded.priority, run_after = now()
                WHERE job.state = 'queued' AND job.priority > excluded.priority
            """),
            {"type": type_, "ids": list(file_ids), "priority": priority, "reason": reason},
        )
        return done.rowcount

    def paused(self, s: Session) -> bool:
        return bool(s.scalar(text("SELECT paused FROM scan_pause")))

    def set_paused(self, s: Session, paused: bool) -> None:
        """While paused, no worker claims a job, and long ones are given back."""
        s.execute(text("""
            INSERT INTO scan_pause (paused) VALUES (:paused)
            ON CONFLICT (id) DO UPDATE SET paused = excluded.paused, changed_at = now()
            WHERE scan_pause.paused <> excluded.paused
        """), {"paused": paused})

    def claim(self, s: Session, type_: str, worker_id: str) -> Claim | None:
        row = s.execute(
            text("""
                UPDATE job SET state = 'running', locked_by = :worker,
                    attempts = attempts + 1, started_at = now(), error = NULL,
                    lease_expires_at = now() + make_interval(secs => :lease)
                WHERE id = (
                    SELECT id FROM job
                    WHERE state = 'queued' AND type = :type AND run_after <= now()
                      AND NOT EXISTS (SELECT 1 FROM scan_pause WHERE paused)
                    ORDER BY priority, id FOR UPDATE SKIP LOCKED LIMIT 1
                )
                RETURNING id, type, file_id, attempts, priority
            """),
            {"type": type_, "worker": worker_id, "lease": self.lease_seconds},
        ).one_or_none()
        s.commit()  # The claim must be visible (and unlocked) before the work starts.
        if row is None:
            return None
        return Claim(row.id, row.type, row.file_id, row.attempts, worker_id, row.priority)

    def _own(self, s: Session, claim: Claim, assignments: str, **params) -> None:
        done = s.execute(
            text(f"""
                UPDATE job SET locked_by = NULL, lease_expires_at = NULL, progress = NULL,
                    {assignments}
                WHERE id = :id AND state = 'running'
                  AND locked_by = :worker AND attempts = :attempts
            """),
            {"id": claim.id, "worker": claim.worker_id, "attempts": claim.attempts, **params},
        )
        if done.rowcount != 1:
            raise LostLease(claim)

    # These five run in the caller's transaction, together with the job's results.

    def complete(self, s: Session, claim: Claim) -> None:
        self._own(s, claim, "state = 'done', finished_at = now()")

    def fail(self, s: Session, claim: Claim, error: str) -> None:
        self._own(s, claim, "state = 'failed', finished_at = now(), error = :error", error=error)

    def retry(self, s: Session, claim: Claim, error: str, delay: float) -> None:
        self._own(
            s, claim,
            "state = 'queued', error = :error, run_after = now() + make_interval(secs => :delay)",
            error=error, delay=delay,
        )

    def release(self, s: Session, claim: Claim) -> None:
        """Give an unfinished job back, at shutdown or a pause, without counting the attempt."""
        self._own(s, claim, "state = 'queued', attempts = attempts - 1")

    def put_off(self, s: Session, claim: Claim) -> None:
        """Give a job back that turned out to be slow, to run after all others of its type."""
        self._own(
            s, claim, "state = 'queued', attempts = attempts - 1, priority = :priority",
            priority=PRIORITY_LAST,
        )

    def renew(self, s: Session, claims: Iterable[Claim]) -> None:
        for claim in claims:
            s.execute(
                text("""
                    UPDATE job SET lease_expires_at = now() + make_interval(secs => :lease)
                    WHERE id = :id AND state = 'running'
                      AND locked_by = :worker AND attempts = :attempts
                """),
                {"id": claim.id, "worker": claim.worker_id, "attempts": claim.attempts,
                 "lease": self.lease_seconds},
            )

    def report(self, s: Session, claim: Claim, progress: dict) -> None:
        """Let the pages show how far a long job is."""
        s.execute(
            text("""
                UPDATE job SET progress = CAST(:progress AS jsonb)
                WHERE id = :id AND state = 'running'
                  AND locked_by = :worker AND attempts = :attempts
            """),
            {"id": claim.id, "worker": claim.worker_id, "attempts": claim.attempts,
             "progress": json.dumps(progress)},
        )

    def recover_expired(self, s: Session) -> list[tuple[str, int | None]]:
        """Requeue jobs of dead workers. Returns (type, file_id) of those given up on."""
        rows = s.execute(
            text("""
                UPDATE job SET locked_by = NULL, lease_expires_at = NULL, progress = NULL,
                    state = CASE WHEN attempts >= :max THEN 'failed' ELSE 'queued' END,
                    finished_at = CASE WHEN attempts >= :max THEN now() END,
                    error = 'The worker stopped while running this job.'
                WHERE id IN (
                    SELECT id FROM job WHERE state = 'running' AND lease_expires_at < now()
                    ORDER BY id FOR UPDATE SKIP LOCKED
                )
                RETURNING type, file_id, state
            """),
            {"max": self.max_attempts},
        ).all()
        return [(r.type, r.file_id) for r in rows if r.state == "failed"]
