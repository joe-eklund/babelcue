"""100k files: every dashboard request stays under 300 ms, idle and while probes are
being stored. Run alone: pytest -m scale -n 0"""

import os
import statistics
import threading
import time

import pytest
from sqlalchemy import text

from app import db
from app.classify.store import classify_file, refresh_files, refresh_rollups
from app.config import get_settings
from app.jobs.queue import PROBE, JobQueue

pytestmark = pytest.mark.scale
LIMIT_MS = int(os.environ.get("SCALE_LIMIT_MS", "300"))
MOVIES, SERIES, EPISODES = 40_000, 2_000, 60_000

REQUESTS = {
    "overview": ("/api/overview", {}),
    "scan status": ("/api/scan", {}),
    "default list": ("/api/titles", {}),
    "everything": ("/api/titles", {"view": "all"}),
    "last page": ("/api/titles", {"view": "all", "page": 840}),
    "sort by attention": ("/api/titles", {"sort": "attention", "desc": True}),
    "combined filters": ("/api/titles", {"language": "en", "has_pgs": True, "container": "mkv"}),
    "without PGS": ("/api/titles", {"view": "all", "has_pgs": False}),
    "different name": ("/api/titles", {"view": "all", "other_name": True}),
    "search word": ("/api/titles", {"q": "number 1234"}),
    "search two letters": ("/api/titles", {"q": "mo"}),
    "search nothing": ("/api/titles", {"q": "zzzzqq"}),
    "queue": ("/api/queue", {}),
    "facets": ("/api/facets", {}),
    "facets filtered": ("/api/facets", {"view": "all", "language": "en", "q": "movie"}),
    "episodes": ("/api/titles/41000/files", {"view": "all"}),
    "history": ("/api/changes", {}),
    "history attention": ("/api/changes", {"attention": True}),
    "one scan": ("/api/changes/2", {}),
    "one scan last page": ("/api/changes/2", {"page": 840}),
    "one scan attention": ("/api/changes/2", {"attention": True}),
    "scan episodes": ("/api/changes/2/episodes", {"title_id": 41000, "kind": "changed"}),
    "file": ("/api/files/50000", {}),
}


def fill(s):
    s.execute(text("""
        INSERT INTO title (key, kind, name, sort_name, year)
        SELECT 'm' || g, 'movie', 'Movie Number ' || g, 'movie number ' || g, 1950 + g % 75
        FROM generate_series(1, :movies) g
        UNION ALL
        SELECT 's' || g, 'series', 'Series Number ' || g, 'series number ' || g, NULL
        FROM generate_series(1, :series) g
    """), {"movies": MOVIES, "series": SERIES})
    s.execute(text("""
        INSERT INTO media_file (path, root, size, mtime_ns, kind, guessed_title, title_id,
            season, episode, scan_state, container, sub_formats, has_pgs)
        SELECT CASE WHEN g <= :movies
                THEN format('/media/movies/Movie Number %s (2001)/Movie Number %s.mkv', g, g)
                ELSE format('/media/tv/Series Number %s/Season 1/S01E%s.mkv',
                    g % :series + 1, g / :series) END,
            CASE WHEN g <= :movies THEN '/media/movies' ELSE '/media/tv' END,
            g, g, CASE WHEN g <= :movies THEN 'movie' ELSE 'episode' END, 'x',
            CASE WHEN g <= :movies THEN g ELSE :movies + g % :series + 1 END,
            CASE WHEN g > :movies THEN 1 END, CASE WHEN g > :movies THEN g / :series END,
            'done', CASE WHEN g % 9 = 0 THEN 'mp4' ELSE 'mkv' END,
            CASE WHEN g % 3 = 0 THEN ARRAY['hdmv_pgs_subtitle', 'subrip']
                ELSE ARRAY['subrip'] END, g % 3 = 0
        FROM generate_series(1, :files) g
    """), {"movies": MOVIES, "series": SERIES, "files": MOVIES + EPISODES})
    s.execute(text("""
        INSERT INTO classification
            (file_id, status, main_audio_language, reasons, rules_version)
        SELECT id, (ARRAY['DERIVABLE', 'DERIVABLE', 'OK_TAGGED', 'MISSING', 'BITMAP_ONLY',
                'FIXABLE_UNTAGGED', 'UNKNOWN'])[1 + id % 7],
            CASE WHEN id % 11 = 0 THEN 'ja' ELSE 'en' END, '["reason"]', 'x'
        FROM media_file
    """))
    s.execute(text("""
        INSERT INTO audio_track (file_id, "index", language, is_default)
        SELECT id, 1, 'en', true FROM media_file"""))
    s.execute(text("""
        INSERT INTO subtitle_track (file_id, source, "index", codec, format_kind, language,
            is_default, is_forced, stats_source)
        SELECT id, 'embedded', 2, 'subrip', 'text', 'en', false, false, 'none'
        FROM media_file"""))
    s.execute(text("""
        INSERT INTO job (type, file_id, priority) SELECT 'PROBE', id, 50 FROM media_file"""))
    s.execute(text("INSERT INTO worker_heartbeat (worker_id, hostname) VALUES ('w', 'h')"))
    s.execute(text("""
        UPDATE media_file f SET status = c.status, main_language = c.main_audio_language
        FROM classification c WHERE c.file_id = f.id"""))
    # Months of small scans, and one that found all files changed.
    s.execute(text("""
        INSERT INTO scan_run (state, started_at)
        SELECT 'done', now() - make_interval(hours => 6 * (300 - g))
        FROM generate_series(1, 300) g"""))
    s.execute(text("""
        INSERT INTO scan_change (run_id, kind, file_id, status_before, old_size, size)
        SELECT 2, 'changed', id, 'MISSING', 1, 2 FROM media_file"""))
    s.execute(text("""
        INSERT INTO scan_change (run_id, kind, file_id, size)
        SELECT 2 + g % 298, 'changed', g * 20, 1 FROM generate_series(1, 3000) g"""))
    s.commit()
    refresh_rollups(s, range(1, MOVIES + SERIES + 1))
    s.commit()
    with db.get_engine().connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("VACUUM ANALYZE"))


def measure(client) -> dict[str, float]:
    result = {}
    for name, (url, params) in REQUESTS.items():
        times = []
        for _ in range(7):
            start = time.perf_counter()
            assert client.get(url, params=params).status_code == 200
            times.append((time.perf_counter() - start) * 1000)
        result[name] = statistics.median(times)
    return result


def test_dashboard_at_100k_files(s, client):
    fill(s)
    idle = measure(client)

    # Four writers doing what four probe threads do to the database, without ffprobe's
    # pauses in between: harsher than a real scan.
    stop, written, settings, queue = threading.Event(), [], get_settings(), JobQueue()

    def write():
        with db.session() as own:
            while not stop.is_set() and (claim := queue.claim(own, PROBE, "w")):
                queue.complete(own, claim)
                classify_file(own, settings, claim.file_id)
                refresh_files(own, [claim.file_id])
                own.commit()
                written.append(claim.file_id)

    threads = [threading.Thread(target=write) for _ in range(4)]
    [t.start() for t in threads]
    start = time.perf_counter()
    try:
        busy = measure(client)
    finally:
        stop.set()
        [t.join() for t in threads]
    rate = len(written) / (time.perf_counter() - start)
    print(f"\n{'request':<20}{'idle ms':>9}{'busy ms':>9}   ({rate:.0f} files stored/s)")
    for name in REQUESTS:
        print(f"{name:<20}{idle[name]:>9.0f}{busy[name]:>9.0f}")
    assert written
    assert not {n: ms for n, ms in busy.items() if ms > LIMIT_MS}
    assert not {n: ms for n, ms in idle.items() if ms > LIMIT_MS}
