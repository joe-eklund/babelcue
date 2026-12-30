import csv
import io
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app import db
from app.classify.store import refresh_files
from app.config import Settings, get_settings
from tests.test_scan import check_rollups

# path, status, language, container, formats, title
FILES = [
    ("/m/tv/Show/S01E01.mkv", "DERIVABLE", "en", "mkv", ["subrip"], 1),
    ("/m/tv/Show/S01E02.mkv", "OK_TAGGED", "ja", "mkv", ["hdmv_pgs_subtitle"], 1),
    ("/m/tv/Show/S02E01.mkv", "OK_TAGGED", "en", "mkv", ["subrip"], 1),
    ("/m/film/Alpha_One (2001).mkv", "MISSING", "en", "mkv", [], 2),
    ("/m/film/=Beta (2002).mp4", "FIXABLE_UNTAGGED", "fr", "mp4", ["mov_text"], 3),
    ("/m/film/Gamma (2003).mkv", "UNKNOWN", None, "mkv", ["subrip"], 4),
    ("/m/film/Delta 100% (2004).mkv", "OK_TAGGED", "en", "mkv", ["subrip"], 5),
]


@pytest.fixture
def data(s):
    for i, (name, kind) in enumerate([
        ("Show", "series"), ("Alpha One", "movie"), ("=Beta", "movie"), ("Gamma", "movie"),
        ("Delta 100%", "movie"),
    ]):
        s.execute(text("INSERT INTO title (key, kind, name, sort_name) VALUES (:k, :d, :n, :k)"),
                  {"k": f"k{i}", "d": kind, "n": name})
    for path, status, language, container, formats, title in FILES:
        season = int(path[path.index("/S0") + 2:][:2]) if "/S0" in path else None
        file_id = s.scalar(text("""
            INSERT INTO media_file (path, root, size, mtime_ns, kind, guessed_title, title_id,
                container, sub_formats, has_pgs, scan_state, season)
            VALUES (:p, :r, 1, 1, 'movie', 'x', :t, :c, :f, :pgs, 'done', :s) RETURNING id
        """), {"p": path, "r": "/".join(path.split("/")[:3]), "t": title, "c": container,
               "f": formats, "pgs": "hdmv_pgs_subtitle" in formats, "s": season})
        s.execute(text("""
            INSERT INTO classification (file_id, status, main_audio_language, reasons,
                rules_version) VALUES (:i, :s, :l, '["why", "because"]', 'x')
        """), {"i": file_id, "s": status, "l": language})
    refresh_files(s, range(1, len(FILES) + 1))
    s.commit()


def names(client, **params):
    reply = client.get("/api/titles", params=params)
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["total"] == len(body["items"])
    return [t["name"] for t in body["items"]]


@pytest.mark.parametrize(("params", "expected"), [
    ({}, ["Show", "Alpha One", "=Beta"]),
    ({"view": "all"}, ["Show", "Alpha One", "=Beta", "Gamma", "Delta 100%"]),
    ({"status": ["UNKNOWN", "MISSING"]}, ["Alpha One", "Gamma"]),
    ({"view": "all", "kind": "series"}, ["Show"]),
    ({"view": "all", "language": "ja"}, ["Show"]),
    ({"view": "all", "root": "/m/tv"}, ["Show"]),
    ({"view": "all", "container": "mp4"}, ["=Beta"]),
    ({"view": "all", "format": "hdmv_pgs_subtitle"}, ["Show"]),
    ({"view": "all", "has_pgs": True}, ["Show"]),
    ({"view": "all", "has_pgs": False}, ["Show", "Alpha One", "=Beta", "Gamma", "Delta 100%"]),
    # The derivable episode is English and has no PGS; the Japanese one does.
    ({"status": "DERIVABLE", "language": "ja"}, []),
    ({"status": "DERIVABLE", "has_pgs": True}, []),
    ({"status": "OK_TAGGED", "language": "ja", "has_pgs": True}, ["Show"]),
    ({"view": "all", "q": "alpha one"}, ["Alpha One"]),
    ({"view": "all", "q": "2001 alph"}, ["Alpha One"]),
    ({"view": "all", "q": "s01e02"}, ["Show"]),
    ({"view": "all", "q": "100%"}, ["Delta 100%"]),
    ({"view": "all", "q": "'; DROP TABLE title; --"}, []),
    ({"view": "all", "q": "!!! & | :*"}, []),
    ({"view": "all", "sort": "attention", "desc": True, "q": "a"},
     ["Alpha One", "=Beta", "Gamma", "Delta 100%"]),
])
def test_filters(client, data, params, expected):
    assert names(client, **params) == expected


@pytest.mark.parametrize("sort", ["name", "year", "files", "attention", "worst", "added"])
def test_sorts(client, data, sort):
    assert len(names(client, view="all", sort=sort)) == 5
    assert len(names(client, view="all", sort=sort, desc=True)) == 5


def test_paging(client, data):
    def page(n):
        return client.get("/api/titles", params={"view": "all", "page": n, "page_size": 2}).json()

    assert [len(page(n)["items"]) for n in (1, 2, 3, 4)] == [2, 2, 1, 0]
    assert {page(n)["total"] for n in (1, 3, 4)} == {5}
    assert client.get("/api/titles", params={"page_size": 5000}).status_code == 422


def test_facets_leave_out_their_own_filter(client, data):
    body = client.get("/api/facets", params={"view": "all", "container": "mp4"}).json()
    assert {x["value"]: x["count"] for x in body["container"]} == {"mkv": 4, "mp4": 1}
    assert body["language"] == [{"value": "fr", "count": 1}]
    assert body["status"] == [{"value": "FIXABLE_UNTAGGED", "count": 1}]


def test_overview_and_details(client, data):
    body = client.get("/api/overview").json()
    assert body["statuses"]["OK_TAGGED"] == 3
    assert (body["titles"], body["files"], body["dismissed"]) == (5, 7, 0)
    show = client.get("/api/titles/1/files", params={"view": "all"}).json()
    assert [f["season"] for f in show["files"]] == [1, 1, 2]
    assert len(client.get("/api/titles/1/files").json()["files"]) == 1
    detail = client.get("/api/files/1").json()
    assert detail["classification"]["reasons"] == ["why", "because"]
    assert "search" not in detail["file"]
    for path in ("/api/files/99", "/api/titles/99/files", "/api/nope"):
        assert client.get(path).status_code == 404


def override(client, **body):
    reply = client.post("/api/overrides", json=body)
    assert reply.status_code == 201, reply.text
    return reply.json()["id"]


def test_dismiss_title_and_undo(client, data, s):
    key = override(client, title_id=2, action="dismiss", reason="don't care")
    assert "Alpha One" not in names(client)
    assert names(client, view="dismissed") == ["Alpha One"]
    assert "Alpha One" in names(client, view="all")
    body = client.get("/api/overview").json()
    assert (body["dismissed"], body["statuses"]["MISSING"]) == (1, 0)
    assert client.get("/api/files/4").json()["file"]["status"] == "MISSING"
    check_rollups(s)
    assert client.delete(f"/api/overrides/{key}").status_code == 204
    assert "Alpha One" in names(client)
    check_rollups(s)


def test_status_overrides_replace_each_other_and_file_beats_title(client, data, s):
    def status(n):
        return client.get(f"/api/files/{n}").json()["file"]["status"]

    override(client, title_id=1, action="not_applicable")
    assert status(1) == status(2) == "NOT_APPLICABLE"
    mine = override(client, file_id=1, action="force_status", value="MISSING")
    assert (status(1), status(2)) == ("MISSING", "NOT_APPLICABLE")
    override(client, title_id=1, action="force_status", value="ERROR")
    assert (status(1), status(2)) == ("MISSING", "ERROR")
    client.delete(f"/api/overrides/{mine}")
    assert status(1) == "ERROR"
    check_rollups(s)


def test_set_language_reclassifies(client, data, s):
    s.execute(text("""INSERT INTO subtitle_track (file_id, source, "index", codec, format_kind,
        language, is_default, is_forced, stats_source)
        VALUES (6, 'embedded', 2, 'subrip', 'text', 'en', false, false, 'none')"""))
    s.commit()
    key = override(client, file_id=6, action="set_language", value="eng")
    detail = client.get("/api/files/6").json()
    assert (detail["file"]["status"], detail["file"]["main_language"]) == ("DERIVABLE", "en")
    client.delete(f"/api/overrides/{key}")
    assert client.get("/api/files/6").json()["file"]["status"] == "UNKNOWN"


@pytest.mark.parametrize("body", [
    {"action": "dismiss"}, {"action": "dismiss", "file_id": 1, "title_id": 1},
    {"action": "force_status", "file_id": 1, "value": "NOPE"},
    {"action": "set_language", "file_id": 1, "value": "und"}, {"action": "x", "file_id": 1},
])
def test_bad_overrides(client, data, body):
    assert client.post("/api/overrides", json=body).status_code == 422


def test_csv_export_follows_the_filters(client, data):
    reply = client.get("/api/export.csv", params={"status": ["DERIVABLE", "FIXABLE_UNTAGGED"]})
    rows = list(csv.DictReader(io.StringIO(reply.text)))
    assert [r["path"] for r in rows] == [FILES[0][0], FILES[4][0]]
    assert rows[1]["title"] == "'=Beta"  # not a formula
    assert rows[0]["reasons"] == "why because"


def test_scan_health_and_settings(client, data):
    assert client.get("/healthz").json()["database"] == "ok"
    assert client.post("/api/scan").json() == {"queued": True}
    assert client.post("/api/scan").json() == {"queued": False}
    assert client.get("/api/scan").json()["open_jobs"] == {"SCAN": 1}
    assert client.post("/api/files/1/probe").status_code == 202
    assert ":test@" not in client.get("/api/settings").text
    client.app.dependency_overrides[get_settings] = lambda: Settings(
        babelcue_version="2026.12.0", babelcue_revision="abc")
    assert client.get("/api/version").json() == {"version": "2026.12.0", "revision": "abc"}


def test_next_scan_is_when_the_worker_starts_it(client, s, make_worker):
    conf = Settings(scan_interval_minutes=60)
    client.app.dependency_overrides[get_settings] = lambda: conf
    worker = make_worker(scan_interval_minutes=60)

    def next_scan():
        s.rollback()
        return client.get("/api/scan").json()["next_scan_at"]

    def finished(minutes_ago):
        s.execute(text("DELETE FROM scan_run"))
        s.execute(text("""
            INSERT INTO scan_run (state, started_at, finished_at)
            VALUES ('done', now() - interval '9 hours', now() - make_interval(mins => :ago))
        """), {"ago": minutes_ago})
        s.commit()

    assert next_scan() is None  # never scanned
    for ago, due in ((59, False), (61, True)):
        finished(ago)
        left = datetime.fromisoformat(next_scan()) - datetime.now(UTC)
        assert abs(left - timedelta(minutes=60 - ago)) < timedelta(seconds=30)
        assert worker._scan_is_due(s) is due

    s.execute(text("INSERT INTO job (type, priority) VALUES ('COUNT_PACKETS', 50)"))
    s.commit()
    assert next_scan()  # counting does not hold up a scan
    s.execute(text("INSERT INTO job (type, priority) VALUES ('PROBE', 50)"))
    s.commit()
    assert next_scan() is None and not worker._scan_is_due(s)
    s.execute(text("DELETE FROM job"))
    s.commit()

    client.put("/api/scan/paused", json={"paused": True})
    assert next_scan() is None and not worker._scan_is_due(s)
    client.put("/api/scan/paused", json={"paused": False})
    assert next_scan() and worker._scan_is_due(s)

    conf = Settings(scan_interval_minutes=0)
    assert next_scan() is None
    assert client.get("/api/scan").json()["automatic"] is False


def test_time_left(client, s, data):
    def left():
        return client.get("/api/scan").json()["seconds_left"]

    # 30 files read in the last minute, 4 waiting: 2 seconds each.
    s.execute(text("""
        INSERT INTO job (type, state, priority, finished_at)
        SELECT 'PROBE', 'done', 50, now() - make_interval(secs => 2 * g)
        FROM generate_series(1, 30) g"""))
    s.execute(text(
        "INSERT INTO job (type, file_id, priority) SELECT 'PROBE', generate_series(1, 4), 50"))
    s.commit()
    assert left() is None  # no worker is running
    s.execute(text("INSERT INTO worker_heartbeat (worker_id, hostname) VALUES ('w', 'h')"))
    s.commit()
    assert left() == 8
    s.execute(text("INSERT INTO job (type, priority) VALUES ('SCAN', 50)"))
    s.commit()
    assert left() is None  # still finding files
    s.execute(text("DELETE FROM job WHERE type = 'SCAN' OR finished_at < now() - interval '30 s'"))
    s.commit()
    assert left() is None  # too few to tell


def add_whole_files(s):
    """File 1 is being read, 2 waits for that, 3 for a look at its index, 4 for its tracks."""
    s.execute(text("UPDATE media_file SET size = 1000 * id"))
    s.execute(text("""
        INSERT INTO job (type, state, file_id, priority, progress) VALUES
        ('COUNT_PACKETS', 'running', 1, 95,
         '{"done": 400, "size": 1000, "per_second": 10, "reading": 0.2, "others": 0.75}'),
        ('COUNT_PACKETS', 'queued', 2, 95, NULL), ('COUNT_PACKETS', 'queued', 3, 90, NULL),
        ('PROBE', 'queued', 4, 50, NULL), ('SCAN', 'queued', NULL, 50, NULL)"""))
    s.execute(text("INSERT INTO worker_heartbeat (worker_id, hostname) VALUES ('w', 'h')"))
    s.commit()


def test_time_left_for_whole_files(client, s, data):
    add_whole_files(s)
    s.execute(text("DELETE FROM job WHERE type IN ('SCAN', 'PROBE')"))
    s.commit()
    reply = client.get("/api/scan").json()
    assert reply["seconds_left"] is None  # the third may turn out to be quick or not
    assert (reply["reading"]["file_id"], reply["reading"]["progress"]["done"]) == (1, 400)
    s.execute(text("DELETE FROM job WHERE file_id = 3"))
    s.commit()
    assert client.get("/api/scan").json()["seconds_left"] == (600 + 2000) / 10


def test_queue(client, s, data):
    assert client.get("/api/queue").json() == {
        "steps": {}, "running": [], "waiting": [], "total": 0}
    add_whole_files(s)
    reply = client.get("/api/queue").json()
    assert reply["steps"] == {
        "tracks": {"files": 1, "bytes": 4000}, "index": {"files": 1, "bytes": 3000},
        "whole": {"files": 2, "bytes": 2600}}
    assert [(f["file_id"], f["step"]) for f in reply["running"]] == [(1, "whole")]
    assert [(f["file_id"], f["step"]) for f in reply["waiting"]] == [
        (4, "tracks"), (3, "index"), (2, "whole")]
    assert reply["total"] == 3
    second = client.get("/api/queue", params={"page": 2, "page_size": 2}).json()
    assert [f["file_id"] for f in second["waiting"]] == [2]


def test_only_running_workers_are_listed(client, s):
    def names():
        return [(w["hostname"], w["alive"]) for w in client.get("/api/scan").json()["workers"]]

    assert names() == []
    s.execute(text("""
        INSERT INTO worker_heartbeat (worker_id, hostname, seen_at) VALUES
        ('a', 'oldest', now() - interval '3 hours'), ('b', 'last', now() - interval '2 hours')"""))
    s.commit()
    assert names() == [("last", False)]  # none is running, so when did one last run?
    s.execute(text("INSERT INTO worker_heartbeat (worker_id, hostname) VALUES ('c', 'running')"))
    s.commit()
    assert names() == [("running", True)]


def test_healthz_reports_a_lost_database(client, monkeypatch):
    def gone():
        raise ConnectionError

    monkeypatch.setattr(db, "session", gone)
    assert client.get("/healthz").status_code == 503


def test_overrides_survive_a_rescan(client, s, library, make_worker):
    from app.jobs.queue import PROBE, SCAN

    path = library.video("Film (2001).mkv")
    worker = make_worker()

    def rescan():
        client.post("/api/scan")
        worker.run_one([SCAN])
        worker.run_one([PROBE])

    rescan()
    override(client, file_id=1, action="dismiss")
    override(client, file_id=1, action="not_applicable")
    import os
    os.utime(path, ns=(7, 7))
    rescan()
    media = client.get("/api/files/1").json()["file"]
    assert (media["mtime_ns"], media["status"], media["dismissed"]) == (7, "NOT_APPLICABLE", True)
    check_rollups(s)


def test_pause(client, s):
    def status():
        return client.get("/api/scan").json()

    assert status()["paused"] is False
    s.execute(text("INSERT INTO worker_heartbeat (worker_id, hostname) VALUES ('w', 'h')"))
    s.execute(text("""
        INSERT INTO job (type, state, priority, finished_at)
        SELECT 'PROBE', 'done', 50, now() - make_interval(secs => 2 * g)
        FROM generate_series(1, 100) g"""))
    s.execute(text("INSERT INTO job (type, file_id, priority) VALUES ('PROBE', NULL, 50)"))
    s.commit()
    assert status()["seconds_left"] is not None
    for _ in range(2):
        assert client.put("/api/scan/paused", json={"paused": True}).status_code == 204
        assert status()["paused"] is True
    assert status()["seconds_left"] is None
    client.put("/api/scan/paused", json={"paused": False})
    assert status()["paused"] is False
    assert status()["seconds_left"] is None  # the time in the pause says nothing about the speed
    assert client.put("/api/scan/paused", json={}).status_code == 422


def test_values_the_database_cannot_hold_are_refused(client, data):
    for address in ("/api/files/3390623135928490924", "/api/titles?q=%00",
                    "/api/changes/1/episodes?title_id=1&kind=%00"):
        assert client.get(address).status_code == 422, address
