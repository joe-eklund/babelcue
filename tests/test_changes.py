"""What scans found, as listed on the History page."""

import os

import pytest
from sqlalchemy import text

from tests.media import Sub, srt
from tests.test_scan import drain, scan


def changes(client, **params):
    return client.get("/api/changes", params=params).json()


def brief(client, **params):
    return [
        (os.path.basename(c["path"] or c["root"]), c["kind"], c["before"], c["after"])
        for c in changes(client, **params)["items"]
    ]


def test_changes_of_each_kind(client, library, make_worker):
    library.video("A (2001).mkv")
    b = library.video("B (2001).mkv", subs=[Sub()])
    gone = library.video("C (2001).mkv")
    worker = make_worker()
    scan(worker)
    drain(worker)
    [first] = changes(client)["items"]
    assert (first["kind"], first["root"], first["files"]) == ("library", str(library.root), 3)
    assert brief(client, attention=True) == []

    scan(worker)  # finds nothing, so it is not listed
    assert changes(client)["total"] == 1

    library.text("A (2001).en.forced.srt", srt(4))
    os.utime(b, ns=(1, 1))
    aside = gone.rename(library.root.parent / "c")
    library.video("D (2001).mkv")
    scan(worker)
    items = {c["name"]: c for c in changes(client)["items"]}
    assert (items["A"]["before"], items["A"]["checking"]) == ("MISSING", True)
    assert (items["A"]["subtitles"], items["A"]["video_changed"]) == ("added", False)
    assert (items["B"]["subtitles"], items["B"]["video_changed"]) == (None, True)
    assert not items["C"]["checking"]
    drain(worker)
    found = brief(client)
    assert sorted(found[:4]) == [
        ("A (2001).mkv", "changed", "MISSING", "OK_TAGGED"),
        ("B (2001).mkv", "changed", "DERIVABLE", "DERIVABLE"),
        ("C (2001).mkv", "gone", "MISSING", None),
        ("D (2001).mkv", "new", None, "MISSING"),
    ]
    reply = changes(client, page_size=2, page=2)
    assert (len(reply["items"]), reply["total"]) == (2, 5)
    assert list(reply["runs"].values()) == [{"new": 1, "changed": 2, "gone": 1}]
    assert {n for n, *_ in brief(client, attention=True)} == {"B (2001).mkv", "D (2001).mkv"}

    # A later change does not rewrite what the earlier one led to.
    (library.root / "A (2001).en.forced.srt").unlink()
    aside.rename(gone)
    scan(worker)
    drain(worker)
    assert sorted(brief(client)[:2]) == [
        ("A (2001).mkv", "changed", "OK_TAGGED", "MISSING"),
        ("C (2001).mkv", "returned", "MISSING", "MISSING"),
    ]
    assert ("A (2001).mkv", "changed", "MISSING", "OK_TAGGED") in brief(client)
    assert [n for n, *_ in brief(client, attention=True)].count("A (2001).mkv") == 1
    history = client.get(f"/api/files/{items['A']['file_id']}").json()["changes"]
    assert [c["subtitles"] for c in history] == ["removed", "added"]


def test_replaced_files(client, library, make_worker):
    old = library.video("A (2001) 720p.mkv")
    episodes = [library.video(f"Show/Show S01E0{n} 720p.mkv") for n in (1, 2)]
    library.video("Two (2001) a.mkv").touch()
    worker = make_worker()
    scan(worker)
    drain(worker)

    old.unlink()
    library.video("A (2001) 1080p.mkv", subs=[Sub(forced=True)])
    for path in episodes:
        path.rename(path.with_name(path.name.replace("720p", "1080p")))
    (library.root / "Two (2001) a.mkv").unlink()
    for name in "bc":  # which of them replaced it is not clear
        library.video(f"Two (2001) {name}.mkv")
    scan(worker)
    drain(worker)
    items = changes(client)["items"][:-1]
    assert sorted((c["kind"], c["name"], c["episode"]) for c in items if c["name"] != "Two") == [
        ("replaced", "A", None), ("replaced", "Show", 1), ("replaced", "Show", 2)]
    assert sorted(c["kind"] for c in items if c["name"] == "Two") == ["gone", "new", "new"]
    a = next(c for c in items if c["name"] == "A")
    assert (os.path.basename(a["old_path"]), a["before"], a["after"]) == (
        "A (2001) 720p.mkv", "MISSING", "OK_TAGGED")
    assert a["old_size"] != a["size"]
    for file_id in (a["file_id"], a["old_file_id"]):  # on the pages of both
        assert client.get(f"/api/files/{file_id}").json()["changes"][0]["id"] == a["id"]


@pytest.mark.parametrize(("days", "left"), [(89, 2), (91, 1)])
def test_old_changes_are_forgotten(client, s, library, make_worker, days, left):
    library.text("A (2001).mkv", "x")
    worker = make_worker()
    scan(worker)
    s.execute(text("UPDATE scan_run SET started_at = now() - make_interval(days => :d)"),
              {"d": days})
    s.commit()
    library.text("B (2001).mkv", "x")
    scan(worker)
    assert changes(client)["total"] == left
