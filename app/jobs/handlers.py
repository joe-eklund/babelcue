"""What each job type does. Slow work happens outside any transaction."""

import logging
import os
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict
from itertools import batched

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.orm import Session

from app.classify.rules import LABELS_SINCE
from app.classify.store import classify_file, lock_files, refresh_files, set_error
from app.config import Settings
from app.jobs.queue import (
    COUNT_PACKETS,
    PRIORITY_LAST,
    PRIORITY_LOW,
    PROBE,
    RECLASSIFY,
    SCAN,
    Claim,
    JobQueue,
)
from app.models import AudioTrack, Classification, MediaFile, SubtitleTrack
from app.probe import ffprobe, matroska
from app.probe.ffprobe import ProbeError
from app.probe.parser import PGS_CODECS, ProbeResult, parse, parse_packet_counts
from app.scanner.scan import Interrupted, Scanner
from app.scanner.sidecars import add_statistics, describe
from app.scanner.walker import sidecars_of

log = logging.getLogger(__name__)
REPORT_SECONDS = 5  # between two updates of the progress


class Handlers:
    def __init__(
        self, new_session: Callable[[], Session], settings: Settings, queue: JobQueue,
        should_stop: Callable[[], bool] = lambda: False,
        on_busy: Callable[[], None] = lambda: None,
    ):
        self.new_session = new_session
        self.settings = settings
        self.queue = queue
        self.should_stop = should_stop
        self.on_busy = on_busy

    def _checkpoint(self) -> None:
        if self.should_stop():
            raise Interrupted

    def timeout(self, claim: Claim) -> float | None:
        """After this long the lease is no longer renewed (a hung mount, say)."""
        if claim.type == PROBE:
            return self.settings.effective_probe_timeout + 120.0
        if claim.type == COUNT_PACKETS:
            with self.new_session() as s:
                size = s.scalar(select(MediaFile.size).where(MediaFile.id == claim.file_id))
            return self.settings.count_packets_timeout(size or 0) + 120.0
        return None

    def run(self, claim: Claim) -> None:
        {
            SCAN: self.scan, PROBE: self.probe,
            COUNT_PACKETS: self.count_packets, RECLASSIFY: self.reclassify,
        }[claim.type](claim)

    def scan(self, claim: Claim) -> None:
        Scanner(self.new_session, self.settings, self.queue, self.should_stop).run()
        self._complete(claim)

    def _complete(self, claim: Claim) -> None:
        with self.new_session() as s:
            self.queue.complete(s, claim)
            s.commit()

    # PROBE

    def probe(self, claim: Claim) -> None:
        with self.new_session() as s:
            media = s.get(MediaFile, claim.file_id)
        if media is None or media.missing_since is not None:
            return self._complete(claim)
        before = (media.size, media.mtime_ns, media.sidecar_sig)
        try:
            actual, result = self._read(media.path, media.root)
        except ProbeError as exc:
            return self._probe_failed(claim, exc)

        with self.new_session() as s:
            self.queue.complete(s, claim)
            lock_files(s, [media.id])
            current = s.execute(
                select(MediaFile.size, MediaFile.mtime_ns, MediaFile.sidecar_sig)
                .where(MediaFile.id == media.id)
            ).one()
            # A scan may have seen a newer version of the file while ffprobe ran.
            stale = tuple(current) not in (before, actual)
            self._save(s, media.id, None if stale else actual, result)
            outcome = classify_file(s, self.settings, media.id)
            refresh_files(s, [media.id])
            if stale:
                self.queue.enqueue(s, PROBE, [media.id], reason="changed during the last probe")
            elif outcome.needs_packet_count and self.settings.count_packets_enabled:
                self.queue.enqueue(
                    s, COUNT_PACKETS, [media.id], PRIORITY_LOW, "tracks without statistics"
                )
            s.commit()

    def _read(self, path: str, root: str) -> tuple[tuple[int, int, str], ProbeResult]:
        try:
            info = os.stat(path)
            result = parse(ffprobe.probe(self.settings, path), path)
            paths, result.unclear_subtitles, signature = sidecars_of(
                path, root, self.settings.extensions, self.settings.is_ignored
            )
            for sidecar_path in paths:
                sidecar = describe(path, sidecar_path)
                add_statistics(sidecar)
                result.subtitles.append(sidecar)
        except FileNotFoundError:
            raise ProbeError("The file or a sidecar disappeared.", transient=True) from None
        except OSError as exc:
            raise ProbeError(
                f"Could not read the file: {exc.strerror}", ffprobe.is_transient(exc)
            ) from exc
        return (info.st_size, info.st_mtime_ns, signature), result

    def _save(self, s: Session, file_id: int, stamp, result: ProbeResult) -> None:
        # The classification points at a track, so it goes first.
        for table in (Classification, AudioTrack, SubtitleTrack):
            s.execute(delete(table).where(table.file_id == file_id))
        s.add_all(AudioTrack(file_id=file_id, **asdict(a)) for a in result.audio)
        s.add_all(SubtitleTrack(file_id=file_id, **asdict(t)) for t in result.subtitles)
        codecs = {t.codec for t in result.subtitles if t.codec}
        values = {
            "container": result.container, "duration": result.duration,
            "last_probed_at": func.now(), "error": None, "error_transient": False,
            "sub_formats": sorted(codecs), "has_pgs": bool(codecs & PGS_CODECS),
            "other_name": any(t.other_name for t in result.subtitles),
            "unclear_subtitles": result.unclear_subtitles,
            "scan_state": "done" if stamp else "pending",
        }
        if stamp:
            values |= dict(zip(("size", "mtime_ns", "sidecar_sig"), stamp, strict=True))
        s.execute(update(MediaFile).where(MediaFile.id == file_id).values(values))
        s.flush()

    def _probe_failed(self, claim: Claim, exc: ProbeError) -> None:
        with self.new_session() as s:
            retry = (
                exc.transient and self.settings.is_network
                and claim.attempts < self.queue.max_attempts
            )
            if retry:
                self.queue.retry(s, claim, str(exc), delay=30 * 2 ** (claim.attempts - 1))
            else:
                self.queue.fail(s, claim, str(exc))
                set_error(s, claim.file_id, str(exc), exc.transient)
            s.commit()

    # COUNT_PACKETS

    def count_packets(self, claim: Claim) -> None:
        with self.new_session() as s:
            # Changed settings can make the count pointless while it waits.
            media = s.get(MediaFile, claim.file_id)
            result = classify_file(s, self.settings, claim.file_id) if media else None
            s.rollback()
            media = s.get(MediaFile, claim.file_id)
        if media is None or media.missing_since is not None or not (
            result and result.needs_packet_count
        ):
            return self._complete(claim)
        if claim.priority < PRIORITY_LAST:
            # Quick for most files. The others go last, so that they hold up none of these.
            try:
                counts = self._counts_from_index(media)
            except (matroska.Unusable, OSError) as exc:
                log.info("no complete subtitle index (%s), will read all of %s", exc, media.path)
            else:
                return self._save_counts(claim, media, counts, "index")
            with self.new_session() as s:
                self.queue.put_off(s, claim)
                s.commit()
            return
        try:
            counts = parse_packet_counts(
                ffprobe.count_packets(
                    self.settings, media.path, self._checkpoint, self.on_busy,
                    self._reporter(claim))
            )
        except (ProbeError, OSError) as exc:
            # The file stays classified as it was; only the extra evidence is missing.
            with self.new_session() as s:
                self.queue.fail(s, claim, str(exc))
                s.commit()
            return
        self._save_counts(claim, media, counts, "packet_count")

    def _reporter(self, claim: Claim) -> Callable[[dict], None]:
        reported_at = float("-inf")

        def report(progress: dict) -> None:
            nonlocal reported_at
            if time.monotonic() - reported_at < REPORT_SECONDS:
                return
            reported_at = time.monotonic()
            with self.new_session() as s:
                self.queue.report(s, claim, progress)
                s.commit()

        return report

    def _counts_from_index(self, media: MediaFile) -> dict[int, int]:
        events = matroska.count_events(media.path)
        with self.new_session() as s:
            tracks = s.scalars(
                select(SubtitleTrack.index).where(
                    SubtitleTrack.file_id == media.id, SubtitleTrack.source == "embedded"
                ).order_by(SubtitleTrack.index)
            ).all()
        if len(tracks) != len(events):
            raise matroska.Unusable(f"{len(events)} subtitle tracks instead of {len(tracks)}")
        return dict(zip(tracks, events, strict=True))  # both are in the order of the file

    def _save_counts(
        self, claim: Claim, media: MediaFile, counts: dict[int, int], source: str,
    ) -> None:
        with self.new_session() as s:
            self.queue.complete(s, claim)
            lock_files(s, [media.id])
            now = s.get(MediaFile, media.id)
            if (now.size, now.mtime_ns, now.scan_state) == (media.size, media.mtime_ns, "done"):
                for track in s.scalars(
                    select(SubtitleTrack).where(
                        SubtitleTrack.file_id == media.id, SubtitleTrack.source == "embedded",
                        SubtitleTrack.frame_count.is_(None),
                    )
                ):
                    if track.index in counts:
                        track.frame_count = counts[track.index]
                        track.stats_source = source
                s.flush()
                classify_file(s, self.settings, media.id)
                refresh_files(s, [media.id])
            s.commit()

    # RECLASSIFY

    def _read_labels_again(self, s: Session, file_ids: Iterable[int]) -> None:
        """Earlier versions stored 'no speech' and 'multiple languages' as unlabeled."""
        ids = s.scalars(text("""
            UPDATE media_file m SET scan_state = 'pending' FROM classification c
            WHERE m.id = ANY(:ids) AND c.file_id = m.id AND m.scan_state = 'done'
              AND split_part(c.rules_version, ':', 1)::int < :since
              AND (SELECT a.language IS NULL FROM audio_track a WHERE a.file_id = m.id
                   ORDER BY a.is_default DESC, a.index LIMIT 1)
            RETURNING m.id
        """), {"ids": list(file_ids), "since": LABELS_SINCE}).all()
        self.queue.enqueue(s, PROBE, ids, reason="to read the audio label again")

    def reclassify(self, claim: Claim) -> None:
        """Apply changed thresholds or rules to stored tracks, without probing again."""
        with self.new_session() as s:
            ids = s.scalars(
                select(Classification.file_id)
                .where(Classification.rules_version != self.settings.rules_version)
                .order_by(Classification.file_id)
            ).all()
        for batch in batched(ids, 200):
            self._checkpoint()
            with self.new_session() as s:
                lock_files(s, batch)
                self._read_labels_again(s, batch)
                unclear = [
                    file_id for file_id in batch
                    if (result := classify_file(s, self.settings, file_id))
                    and result.needs_packet_count
                ]
                refresh_files(s, batch)
                if self.settings.count_packets_enabled:
                    self.queue.enqueue(
                        s, COUNT_PACKETS, unclear, PRIORITY_LOW, "tracks without statistics"
                    )
                s.commit()
        self._complete(claim)
