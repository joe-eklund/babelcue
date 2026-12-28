"""Scanner, queue and worker against real files, ffprobe and PostgreSQL."""

import os
import threading
import time

import pytest
from sqlalchemy import func, select, text

from app import db
from app.classify.store import ROLLUP_SELECT
from app.config import Settings
from app.jobs.queue import COUNT_PACKETS, PROBE, RECLASSIFY, SCAN, JobQueue, LostLease
from app.models import Job, MediaFile, ScanRun, SubtitleTrack
from app.probe import ffprobe, matroska, pressure
from app.scanner import scan as scan_module
from app.scanner.scan import Interrupted, Scanner
from tests.media import Sub, srt


@pytest.fixture
def no_index(monkeypatch):
    """As if no file had a usable index, so that all of it must be read."""
    def count_events(path):
        raise matroska.Unusable("no index")

    monkeypatch.setattr(matroska, "count_events", count_events)


def scan(worker):
    with db.session() as s:
        worker.queue.enqueue(s, SCAN)
        s.commit()
    assert worker.run_one([SCAN])


def drain(worker, types=(PROBE,)):
    done = 0
    while worker.run_one(list(types)):
        done += 1
    return done


def statuses(s):
    s.rollback()
    return {
        os.path.basename(p): st
        for p, st in s.execute(
            select(MediaFile.path, MediaFile.status).where(MediaFile.missing_since.is_(None))
        )
    }


def check_rollups(s):
    """Incrementally kept rollups must equal a full recount."""
    s.rollback()
    fresh = {r["title_id"]: dict(r) for r in s.execute(
        text(ROLLUP_SELECT), {"everything": True, "ids": None}).mappings()}
    stored = {r["title_id"]: dict(r) for r in s.execute(
        text("SELECT * FROM title_rollup")).mappings()}
    assert stored == fresh


def test_real_files_end_to_end(s, library, make_worker):
    lib = library
    lib.video("Tagged (2001).mkv", subs=[Sub(), Sub(events=4, forced=True)])
    lib.video("Titled (2001).mkv", subs=[Sub(), Sub(title="English Forced")])
    lib.video("Small (2001).mkv", subs=[Sub(events=70), Sub(events=4)])
    lib.video("Full (2001).mkv", subs=[Sub(codec="ass")])
    lib.video("Images (2001).mkv", subs=[Sub(codec="pgs")])
    lib.video("ForcedImages (2001).mkv", subs=[Sub(codec="pgs", forced=True)])
    lib.video("None (2001).mkv")
    lib.video("Other (2001).mkv", subs=[Sub(language="fre")])
    lib.video("NoLang (2001).mkv", audio=(None,), subs=[Sub()])
    lib.video("Second (2001).mkv", audio=("jpn", "eng"), default_audio=1, subs=[Sub()])
    lib.video("Mp4 (2001).mp4", subs=[Sub(codec="mov_text")])
    lib.text("Broken (2001).mkv", "this is not a video")
    lib.video("Side (2001).mkv")
    lib.text("Side (2001).en.forced.srt", srt(5))
    lib.video("SideFull (2001).mkv")
    lib.text("SideFull (2001).en.srt", srt(50))
    lib.video("-v 'quote\" $(x) (2001).mkv", subs=[Sub()])
    lib.text(".hidden.mkv", "x")
    worker = make_worker()
    scan(worker)
    assert drain(worker) == 16 - 1
    assert statuses(s) == {
        "Tagged (2001).mkv": "OK_TAGGED", "Titled (2001).mkv": "FIXABLE_UNTAGGED",
        "Small (2001).mkv": "FIXABLE_UNTAGGED", "Full (2001).mkv": "DERIVABLE",
        "Images (2001).mkv": "BITMAP_ONLY", "ForcedImages (2001).mkv": "OK_TAGGED",
        "None (2001).mkv": "MISSING", "Other (2001).mkv": "MISSING",
        "NoLang (2001).mkv": "UNKNOWN", "Second (2001).mkv": "DERIVABLE",
        "Mp4 (2001).mp4": "DERIVABLE", "Broken (2001).mkv": "ERROR",
        "Side (2001).mkv": "OK_TAGGED", "SideFull (2001).mkv": "DERIVABLE",
        "-v 'quote\" $(x) (2001).mkv": "DERIVABLE",
    }
    broken = s.scalar(select(MediaFile).where(MediaFile.status == "ERROR"))
    assert "ffprobe failed" in broken.error
    check_rollups(s)


def test_index_finds_a_small_track(s, library, make_worker, monkeypatch):
    library.video("A (2001).mkv", audio=("eng", "fre"), statistics=False,
                  subs=[Sub(events=70), Sub(codec="pgs", events=9), Sub(events=4)])
    monkeypatch.setattr(ffprobe, "count_packets", None)  # must not be needed
    worker = make_worker()
    scan(worker)
    drain(worker)
    assert drain(worker, [COUNT_PACKETS]) == 1
    assert statuses(s) == {"A (2001).mkv": "FIXABLE_UNTAGGED"}
    assert s.execute(select(SubtitleTrack.frame_count, SubtitleTrack.stats_source)
                     .order_by(SubtitleTrack.index)).all() == [
        (70, "index"), (18, "index"), (4, "index")]
    check_rollups(s)


def test_files_without_an_index_are_read_last(s, library, make_worker, monkeypatch, caplog):
    for name in "ABC":
        library.video(f"{name} (2001).mkv", statistics=False,
                      subs=[Sub(events=70), Sub(events=4)])
    count_events = matroska.count_events

    def all_but_a(path):
        if "A (2001)" in path:
            raise matroska.Unusable("no index")
        return count_events(path)

    monkeypatch.setattr(matroska, "count_events", all_but_a)
    caplog.set_level("INFO", "app.jobs.handlers")
    worker = make_worker()
    scan(worker)
    drain(worker)
    for _ in range(3):
        assert worker.run_one([COUNT_PACKETS])
    assert open_jobs(s) == [("COUNT_PACKETS", "queued", 0, None)]
    assert "no complete subtitle index (no index), will read all of" in caplog.text
    assert statuses(s) == {"A (2001).mkv": "DERIVABLE", "B (2001).mkv": "FIXABLE_UNTAGGED",
                           "C (2001).mkv": "FIXABLE_UNTAGGED"}
    assert drain(worker, [COUNT_PACKETS]) == 1
    assert set(statuses(s).values()) == {"FIXABLE_UNTAGGED"}


def test_packet_count_finds_a_small_track(s, library, make_worker, no_index):
    library.video("A (2001).mkv", subs=[Sub(events=70), Sub(events=4)], statistics=False)
    library.video("B (2001).mkv", subs=[Sub()], statistics=False)
    worker = make_worker()
    scan(worker)
    drain(worker)
    assert set(statuses(s).values()) == {"DERIVABLE"}
    assert drain(worker, [COUNT_PACKETS]) == 2  # index, then all of A; B has nothing to compare
    assert statuses(s)["A (2001).mkv"] == "FIXABLE_UNTAGGED"
    counts = s.execute(select(SubtitleTrack.frame_count, SubtitleTrack.stats_source)
                       .where(SubtitleTrack.stats_source == "packet_count")).all()
    assert sorted(c for c, _ in counts) == [4, 70]
    check_rollups(s)


def test_rescan_only_probes_changes(s, library, make_worker):
    a = library.video("A (2001).mkv")
    library.video("B (2001).mkv")
    worker = make_worker()
    scan(worker)
    assert drain(worker) == 2
    scan(worker)
    assert drain(worker) == 0

    os.utime(a, ns=(1, 1))
    scan(worker)
    assert drain(worker) == 1

    sidecar = library.text("B (2001).en.forced.srt", srt(4))
    scan(worker)
    assert drain(worker) == 1
    assert statuses(s)["B (2001).mkv"] == "OK_TAGGED"
    sidecar.unlink()
    scan(worker)
    assert drain(worker) == 1
    assert statuses(s)["B (2001).mkv"] == "MISSING"
    run = s.scalar(select(ScanRun).order_by(ScanRun.id.desc()).limit(1))
    assert (run.state, run.files_seen, run.files_new, run.files_changed) == ("done", 2, 0, 1)


def test_ignored_names(s, library, make_worker):
    for name in ("Film (2001).mkv", "Film (2001)-Trailer.mkv", "Trailer Park (2001).mkv",
                 "Extras/Interview.mkv"):
        library.text(name, "broken")
    library.text("Film (2001)-trailer.en.srt", srt(4))

    def names():
        return {n.removesuffix(".mkv") for n in statuses(s)}

    scan(make_worker(ignore_patterns=""))
    assert len(names()) == 4
    scan(make_worker())  # what matches the new list disappears
    assert names() == {"Film (2001)", "Trailer Park (2001)", "Interview"}
    scan(make_worker(ignore_patterns=" *-trailer.* , extras,"))
    assert names() == {"Film (2001)", "Trailer Park (2001)"}
    check_rollups(s)


def test_empty_root_marks_nothing_missing(s, library, make_worker):
    a = library.text("A (2001).mkv", "x")
    b = library.text("sub/B (2001).mkv", "x")
    worker = make_worker()
    scan(worker)
    hidden = library.root.rename(library.root.with_name("elsewhere"))
    scan(worker)  # root gone
    assert len(statuses(s)) == 2
    (library.root / "sub").mkdir(parents=True)
    scan(worker)  # root there, but without a single video
    assert len(statuses(s)) == 2
    run = s.scalar(select(ScanRun).order_by(ScanRun.id.desc()).limit(1))
    assert "2 known files were kept" in run.warnings[-1]

    (library.root / "sub").rmdir()
    library.root.rmdir()
    hidden.rename(library.root)
    b.unlink()
    scan(worker)  # a normal scan does notice deletions
    assert set(statuses(s)) == {a.name}
    check_rollups(s)


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read everything")
def test_unreadable_folder_protects_its_files(s, library, make_worker):
    library.text("A (2001).mkv", "x")
    locked = library.text("locked/B (2001).mkv", "x").parent
    gone = library.text("C (2001).mkv", "x")
    worker = make_worker()
    scan(worker)
    gone.unlink()
    locked.chmod(0)
    try:
        scan(worker)
    finally:
        locked.chmod(0o755)
    assert set(statuses(s)) == {"A (2001).mkv", "B (2001).mkv"}


def test_deleted_file_returns_with_its_result(s, library, make_worker):
    library.video("A (2001).mkv")
    b = library.video("B (2001).mkv")
    worker = make_worker()
    scan(worker)
    drain(worker)
    aside = b.rename(library.root.parent / "b")
    scan(worker)
    assert set(statuses(s)) == {"A (2001).mkv"}
    aside.rename(b)
    scan(worker)
    assert drain(worker) == 0
    assert statuses(s)["B (2001).mkv"] == "MISSING"
    check_rollups(s)


def test_interrupted_scan_resumes_without_redoing_probes(s, library, make_worker, monkeypatch):
    for i in range(6):
        library.text(f"M{i} (2001).mkv", "x")
    monkeypatch.setattr(scan_module, "BATCH", 2)
    worker = make_worker()
    calls = iter([False, False, True])
    scanner = Scanner(db.session, worker.settings, worker.queue, lambda: next(calls))
    with pytest.raises(Interrupted):
        scanner.run()
    assert drain(worker) == 4
    scan(worker)
    assert drain(worker) == 2
    s.rollback()
    assert s.scalar(select(func.count()).select_from(Job).where(Job.type == PROBE)) == 6


def test_file_changed_during_probe_is_probed_again(s, library, make_worker, monkeypatch):
    path = library.video("A (2001).mkv")
    worker = make_worker()
    scan(worker)
    real = ffprobe.probe

    def slow_probe(settings, name):
        data = real(settings, name)
        monkeypatch.setattr(ffprobe, "probe", real)
        os.utime(path, ns=(5, 5))
        scan(worker)
        return data

    monkeypatch.setattr(ffprobe, "probe", slow_probe)
    assert drain(worker) == 2
    s.rollback()
    row = s.scalar(select(MediaFile))
    assert (row.mtime_ns, row.scan_state) == (5, "done")


def test_changed_thresholds_reclassify_without_probing(s, library, make_worker):
    library.video("A (2001).mkv", subs=[Sub(events=70), Sub(events=20)])
    worker = make_worker()
    scan(worker)
    drain(worker)
    assert statuses(s)["A (2001).mkv"] == "DERIVABLE"
    worker = make_worker(forced_max_ratio=0.5)
    worker._queue_reclassify()
    assert drain(worker, [RECLASSIFY]) == 1
    assert statuses(s)["A (2001).mkv"] == "FIXABLE_UNTAGGED"
    worker._queue_reclassify()
    assert drain(worker, [RECLASSIFY]) == 0


def test_original_audio_setting_updates_results(s, library, make_worker):
    library.video("A (2001).mkv", audio=("chi", "eng"), subs=[Sub()])
    scan(make_worker())
    drain(make_worker())
    assert statuses(s)["A (2001).mkv"] == "DERIVABLE"
    original = make_worker(prefer_original_audio=True)
    original._queue_reclassify()
    assert drain(original, [RECLASSIFY]) == 1
    assert statuses(s)["A (2001).mkv"] == "OK_TAGGED"
    check_rollups(s)


def test_audio_labels_from_before_they_were_kept(s, library, make_worker):
    library.video("Silent (1922).mkv", audio=("zxx",))
    library.video("Unlabeled (2001).mkv", audio=(None,))
    library.video("English (2001).mkv")
    worker = make_worker()
    scan(worker)
    drain(worker)
    after = {"Silent (1922).mkv": "NOT_APPLICABLE", "Unlabeled (2001).mkv": "UNKNOWN",
             "English (2001).mkv": "MISSING"}
    assert statuses(s) == after
    # As version 3 left it.
    s.execute(text("UPDATE audio_track SET language = NULL WHERE language = 'zxx'"))
    s.execute(text("UPDATE classification SET status = 'UNKNOWN' WHERE status = 'NOT_APPLICABLE'"))
    s.execute(text("UPDATE classification SET rules_version = '3' || substr(rules_version, 2)"))
    s.commit()
    worker._queue_reclassify()
    assert drain(worker, [RECLASSIFY]) == 1
    assert statuses(s)["Silent (1922).mkv"] == "UNKNOWN"
    assert drain(worker) == 2  # not the English one
    assert statuses(s) == after
    check_rollups(s)
    # Only once, also when the rules or settings change again.
    changed = make_worker(forced_max_ratio=0.5)
    changed._queue_reclassify()
    assert drain(changed, [RECLASSIFY]) == 1
    assert drain(changed) == 0


def test_changed_languages_update_results_and_counts(s, library, make_worker):
    library.video("A (2001).mkv", audio=("chi",), statistics=False,
                  subs=[Sub(language="chi", events=70), Sub(language="chi", events=4), Sub()])
    scan(make_worker())
    drain(make_worker())
    assert statuses(s)["A (2001).mkv"] == "OK_TAGGED"
    assert drain(make_worker(), [COUNT_PACKETS]) == 0  # Chinese tracks do not matter

    chinese = make_worker(my_languages="zh")
    chinese._queue_reclassify()
    assert drain(chinese, [RECLASSIFY]) == 1
    assert statuses(s)["A (2001).mkv"] == "DERIVABLE"
    english = make_worker()
    english._queue_reclassify()
    assert drain(english, [RECLASSIFY]) == 1
    # The count was queued for Chinese, and is skipped now that nobody needs it.
    assert drain(english, [COUNT_PACKETS]) == 1
    s.rollback()
    assert not s.scalar(select(func.count()).where(SubtitleTrack.stats_source == "packet_count"))

    chinese._queue_reclassify()
    assert drain(chinese, [RECLASSIFY]) == 1
    assert drain(chinese, [COUNT_PACKETS]) == 1
    assert statuses(s)["A (2001).mkv"] == "FIXABLE_UNTAGGED"
    check_rollups(s)


@pytest.mark.parametrize("profile", ["local", "network"])
def test_transient_errors(s, library, make_worker, monkeypatch, profile):
    library.video("A (2001).mkv")
    worker = make_worker(storage_profile=profile)
    scan(worker)
    real = ffprobe.probe

    def broken(*_):
        raise OSError(ffprobe.errno.EIO, "Input/output error")

    monkeypatch.setattr(ffprobe, "probe", broken)
    assert drain(worker) == 1
    monkeypatch.setattr(ffprobe, "probe", real)
    s.rollback()
    job = s.scalar(select(Job).where(Job.type == PROBE))
    if profile == "network":  # waits for its backoff
        assert (job.state, statuses(s)["A (2001).mkv"]) == ("queued", None)
        return
    assert (job.state, statuses(s)["A (2001).mkv"]) == ("failed", "ERROR")
    scan(worker)  # storage trouble is not the file's fault, so a rescan tries again
    assert drain(worker) == 1
    assert statuses(s)["A (2001).mkv"] == "MISSING"


# Queue


def add_files(s, n):
    s.execute(text("INSERT INTO title (key, kind, name, sort_name) VALUES ('t','movie','T','t')"))
    s.execute(text("""
        INSERT INTO media_file (path, root, size, mtime_ns, kind, guessed_title, title_id)
        SELECT '/m/' || g, '/m', 1, 1, 'movie', 'T', 1 FROM generate_series(1, :n) g"""), {"n": n})
    s.commit()
    return list(range(1, n + 1))


def test_concurrent_claims_never_overlap(s):
    ids, queue, claimed = add_files(s, 200), JobQueue(), []
    queue.enqueue(s, PROBE, ids)
    s.commit()

    def work(name):
        with db.session() as own:
            while claim := queue.claim(own, PROBE, name):
                claimed.append(claim.file_id)

    threads = [threading.Thread(target=work, args=(f"w{i}",)) for i in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(claimed) == ids


def test_one_open_job_per_file_and_priority_upgrade(s):
    ids, queue = add_files(s, 2), JobQueue()
    assert queue.enqueue(s, PROBE, ids) == 2
    assert queue.enqueue(s, PROBE, ids) == 0
    queue.enqueue(s, PROBE, [2], priority=10)
    s.commit()
    assert queue.claim(s, PROBE, "w").file_id == 2
    assert queue.enqueue(s, SCAN) == 1
    assert queue.enqueue(s, SCAN) == 0


def test_expired_lease_is_requeued_and_old_owner_is_refused(s):
    add_files(s, 1)
    queue = JobQueue(max_attempts=2)
    queue.enqueue(s, PROBE, [1])
    old = queue.claim(s, PROBE, "dead")
    assert queue.recover_expired(s) == []
    assert queue.claim(s, PROBE, "alive") is None

    def expire():
        s.execute(text("UPDATE job SET lease_expires_at = now() - interval '1 s'"))
        return queue.recover_expired(s)

    assert expire() == []
    new = queue.claim(s, PROBE, "alive")
    assert new.attempts == 2
    with pytest.raises(LostLease):
        queue.complete(s, old)
    assert expire() == [(PROBE, 1)]  # given up after max_attempts


def test_job_that_kills_workers_becomes_an_error(s, library, make_worker):
    library.video("A (2001).mkv")
    worker = make_worker(job_max_attempts=1)
    scan(worker)
    worker.queue.claim(s, PROBE, "dead")
    s.execute(text("UPDATE job SET lease_expires_at = now() - interval '1 s' "
                   "WHERE state = 'running'"))
    s.commit()
    worker.maintain()
    assert statuses(s)["A (2001).mkv"] == "ERROR"
    check_rollups(s)


def test_parallel_probes_of_one_series_keep_the_rollup_right(s, library, make_worker):
    for i in range(24):
        library.text(f"Show/Season 1/Show S01E{i:02d}.mkv", "broken")
    worker = make_worker()
    scan(worker)
    threads = [threading.Thread(target=drain, args=(worker,)) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    s.rollback()
    row = s.execute(text("SELECT file_count, pending_count, n_error FROM title_rollup")).one()
    assert tuple(row) == (24, 0, 24)
    check_rollups(s)


def test_a_stopped_worker_leaves_no_entry(s, make_worker):
    def entries():
        s.rollback()
        return s.scalars(text("SELECT hostname FROM worker_heartbeat")).all()

    s.execute(text("INSERT INTO worker_heartbeat (worker_id, hostname) VALUES ('w', 'other')"))
    s.commit()
    worker = make_worker()
    thread = threading.Thread(target=worker.run)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while len(entries()) < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert sorted(entries()) == sorted(["other", worker.hostname])
    finally:
        worker.stop.set()
        thread.join(15)
    assert not thread.is_alive()
    assert entries() == ["other"]


def test_periodic_scan(s, make_worker):
    worker = make_worker(scan_interval_minutes=5)
    worker.maintain()
    assert drain(worker, [SCAN]) == 1
    worker.maintain()
    assert drain(worker, [SCAN]) == 0
    s.execute(text("UPDATE scan_run SET started_at = now() - interval '6 min', "
                   "finished_at = now() - interval '6 min'"))
    s.commit()
    worker.maintain()
    assert drain(worker, [SCAN]) == 1


def open_scans(s):
    s.rollback()
    return s.scalar(text("SELECT count(*) FROM job WHERE type = 'SCAN' "
                         "AND state IN ('queued', 'running')"))


def test_no_scan_is_added_while_one_runs(s, make_worker):
    worker = make_worker(scan_interval_minutes=5)
    worker.queue.enqueue(s, SCAN)
    s.commit()
    assert worker.queue.claim(s, SCAN, worker.id)
    s.execute(text("INSERT INTO scan_run (started_at) VALUES (now() - interval '1 hour')"))
    s.commit()
    worker.maintain()
    assert open_scans(s) == 1


def test_interval_counts_from_the_end_of_a_long_scan(s, make_worker):
    worker = make_worker(scan_interval_minutes=5)
    s.execute(text("INSERT INTO scan_run (state, started_at, finished_at) "
                   "VALUES ('done', now() - interval '1 hour', now())"))
    s.commit()
    worker.maintain()
    assert open_scans(s) == 0


def test_rescan_waits_until_the_found_files_are_read(s, library, make_worker):
    library.text("A (2001).mkv", "broken")
    worker = make_worker(scan_interval_minutes=5)
    worker.maintain()
    assert drain(worker, [SCAN]) == 1
    s.execute(text("UPDATE scan_run SET started_at = now() - interval '1 hour', "
                   "finished_at = now() - interval '1 hour'"))
    s.commit()
    worker.maintain()
    assert open_scans(s) == 0
    drain(worker)
    worker.maintain()
    assert open_scans(s) == 1


def test_rescans_every_six_hours_by_default():
    assert Settings().scan_interval_minutes == 360


def pause(paused=True):
    with db.session() as s:
        JobQueue().set_paused(s, paused)
        s.commit()


def open_jobs(s):
    s.rollback()
    return s.execute(text("SELECT type, state, attempts, locked_by FROM job "
                          "WHERE state IN ('queued', 'running')")).all()


def test_nothing_starts_while_paused(s, library, make_worker):
    library.text("A (2001).mkv", "broken")
    worker = make_worker(scan_interval_minutes=5)
    pause()
    worker.maintain()
    assert open_jobs(s) == []  # no periodic scan either
    worker.queue.enqueue(s, SCAN)
    s.commit()
    everything = [SCAN, RECLASSIFY, PROBE, COUNT_PACKETS]
    assert drain(make_worker(), everything) == 0  # also after a restart
    pause(False)
    assert drain(worker, everything) == 2


def test_pause_during_the_walk(s, library, make_worker, monkeypatch):
    for name in ("A (2001).mkv", "B (2002).mkv", "C (2003).mkv"):
        library.text(name, "broken")
    monkeypatch.setattr(scan_module, "BATCH", 1)
    store = Scanner._store
    monkeypatch.setattr(Scanner, "_store", lambda *args: (store(*args), pause()))
    worker = make_worker()
    scan(worker)
    s.rollback()
    assert s.scalar(select(func.count()).select_from(MediaFile)) == 1
    assert s.scalar(select(ScanRun.state)) == "interrupted"
    assert ("SCAN", "queued", 0, None) in open_jobs(s)

    monkeypatch.setattr(Scanner, "_store", store)
    pause(False)
    assert drain(worker, [SCAN]) == 1
    s.rollback()
    assert s.scalar(select(func.count()).select_from(MediaFile)) == 3
    assert s.scalar(text("SELECT count(*) FROM media_file WHERE missing_since IS NOT NULL")) == 0


def test_pause_while_counting(s, library, make_worker, monkeypatch, no_index):
    library.video("A (2001).mkv", subs=[Sub(events=70), Sub(events=4)], statistics=False)
    worker = make_worker()
    scan(worker)
    drain(worker)
    assert worker.run_one([COUNT_PACKETS])  # looks for an index
    give_way = pressure.give_way
    monkeypatch.setattr(pressure, "give_way", lambda on_busy: pause())
    assert worker.run_one([COUNT_PACKETS])
    assert open_jobs(s) == [("COUNT_PACKETS", "queued", 0, None)]

    monkeypatch.setattr(pressure, "give_way", give_way)
    assert drain(worker, [COUNT_PACKETS]) == 0
    pause(False)
    assert drain(worker, [COUNT_PACKETS]) == 1
    assert open_jobs(s) == []
    assert s.scalar(select(func.count()).where(SubtitleTrack.stats_source == "packet_count")) == 2


def test_progress_is_kept_only_while_running(
    s, client, library, make_worker, monkeypatch, no_index,
):
    path = library.video("A (2001).mkv", statistics=False, subs=[Sub(events=70), Sub(events=4)])
    worker = make_worker()
    scan(worker)
    drain(worker)
    assert worker.run_one([COUNT_PACKETS])  # looks for an index
    seen = []

    def stop_after_the_first_look():
        seen.append(client.get("/api/queue").json()["running"])
        return len(seen) > 1

    monkeypatch.setattr(ffprobe, "CHUNK", 1000)
    monkeypatch.setattr(pressure, "WORK_SECONDS", 0)
    worker.handlers.should_stop = stop_after_the_first_look
    assert worker.run_one([COUNT_PACKETS])
    assert seen[0][0]["progress"] is None
    assert seen[1][0]["progress"]["size"] == path.stat().st_size
    assert open_jobs(s) == [("COUNT_PACKETS", "queued", 0, None)]
    assert s.scalar(select(Job.progress).where(Job.state == "queued")) is None


def test_giving_way_is_shown(s, client, library, make_worker, monkeypatch, no_index):
    library.video("A (2001).mkv", subs=[Sub(events=70), Sub(events=4)], statistics=False)
    worker = make_worker()
    worker.maintain()
    scan(worker)
    drain(worker)
    assert worker.run_one([COUNT_PACKETS])  # looks for an index
    seen = []

    def shown():
        return client.get("/api/scan").json()["giving_way"]

    def give_way(on_busy):
        seen.append(shown())
        on_busy()
        seen.append(shown())
        s.execute(text("UPDATE worker_heartbeat SET gave_way_at = now() - interval '20 s'"))
        s.commit()
        seen.append(shown())

    monkeypatch.setattr(pressure, "give_way", give_way)
    assert worker.run_one([COUNT_PACKETS])
    assert seen == [False, True, False]
    s.execute(text("UPDATE worker_heartbeat SET gave_way_at = now()"))
    s.commit()
    assert shown() is False  # nothing is being counted any more


def test_subtitle_left_over_from_an_older_version(s, client, library, make_worker):
    old = library.video("Movie (2010)/Movie (2010) 720p.mkv")
    library.text("Movie (2010)/Movie (2010) 720p.en.forced.srt", srt(5))
    library.video("Two (2011)/Two (2011) 4K.mkv")
    library.video("Two (2011)/Two (2011) 1080p.mkv")
    library.text("Two (2011)/en.srt", srt(5))
    worker = make_worker()
    scan(worker)
    drain(worker)
    assert client.get("/api/titles", params={"view": "all", "other_name": True}).json()[
        "total"] == 0

    old.rename(old.with_name("Movie (2010) 1080p.mkv"))
    scan(worker)
    drain(worker)
    scan(worker)
    assert drain(worker) == 0  # the scan and the read agree on what belongs to a video
    assert statuses(s) == {"Movie (2010) 1080p.mkv": "OK_TAGGED", "Two (2011) 4K.mkv": "MISSING",
                           "Two (2011) 1080p.mkv": "MISSING"}
    [title] = client.get("/api/titles", params={"view": "all", "other_name": True}).json()["items"]
    assert title["name"] == "Movie"
    file = client.get(f"/api/files/{title['single_file_id']}").json()
    assert [t["other_name"] for t in file["subtitles"]] == [True]
    assert "different name" in file["classification"]["reasons"][-1]
    two = s.scalar(select(MediaFile).where(MediaFile.path.contains("4K")))
    assert two.unclear_subtitles == ["en.srt"]
    check_rollups(s)
