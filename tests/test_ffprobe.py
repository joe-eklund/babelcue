"""Reading whole files and giving way to others, with a stand-in for ffprobe."""

from pathlib import Path

import pytest

from app.config import Settings
from app.probe import pressure
from app.probe.ffprobe import ProbeError, count_packets
from app.probe.meter import Meter


@pytest.fixture
def fake(tmp_path):
    def make(script, **settings):
        path = tmp_path / "ffprobe"
        path.write_text(f"#!/bin/sh\n{script}\n")
        path.chmod(0o755)
        return Settings(ffprobe_path=str(path), **settings)

    return make


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "video.mkv"
    path.write_bytes(b"x" * 4_000_000)
    return str(path)


def test_whole_file_is_piped(fake, video):
    settings = fake("echo \"{\\\"bytes\\\": $(wc -c)}\"")
    assert count_packets(settings, video) == {"bytes": 4_000_000}


def test_looks_before_reading(fake, video, monkeypatch):
    looks = []
    monkeypatch.setattr(pressure, "give_way", lambda on_busy: looks.append(1))
    count_packets(fake("cat >/dev/null; echo {}"), video)
    assert looks == [1]


def test_full_speed_never_rests(fake, video, monkeypatch):
    monkeypatch.setattr(pressure, "give_way", None)  # must not be called
    monkeypatch.setattr(pressure, "WORK_SECONDS", 0)
    checks, reports = [], []
    result = count_packets(fake("echo \"{\\\"bytes\\\": $(wc -c)}\"", give_way=False), video,
                           checkpoint=lambda: checks.append(1), on_progress=reports.append)
    assert result == {"bytes": 4_000_000}
    assert len(checks) == len(reports) > 1  # a pause still works, and the speed still shows
    assert reports[-1]["others"] is None


def test_progress_is_reported(fake, video, monkeypatch):
    monkeypatch.setattr(pressure, "give_way", lambda on_busy: 0.5)
    monkeypatch.setattr(pressure, "WORK_SECONDS", 0)
    reports = []
    count_packets(fake("cat >/dev/null; echo {}"), video, on_progress=reports.append)
    assert reports[0] == {"done": 0, "size": 4_000_000, "per_second": None, "reading": None,
                          "others": None}
    assert reports[-1]["done"] == 4_000_000
    assert reports[-1]["per_second"] > 0


def test_speed_is_an_average_with_the_rests():
    meter = Meter(size=10_000)
    for _ in range(5):
        meter.add(read=100, working=1, resting=0, others=None)
    assert meter.report() == {
        "done": 500, "size": 10_000, "per_second": 100, "reading": 1, "others": None}
    for _ in range(10):  # the disks get busy; the first turns are forgotten
        meter.add(read=100, working=1, resting=4, others=0.75)
    assert meter.report() == {
        "done": 1500, "size": 10_000, "per_second": 20, "reading": 0.2, "others": 0.75}


def test_large_files_get_more_time():
    assert Settings().count_packets_timeout(1_000_000_000) == 1800 + 5000


@pytest.fixture
def clock(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(pressure.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(pressure.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    return now


@pytest.mark.parametrize(("share", "rest"), [
    (0, 0.2), (0.1, 0.31), (0.5, 1.2), (0.8, 4.2), (0.95, 19), (1, 30),
])
def test_rests_in_proportion_to_what_others_use(monkeypatch, clock, share, rest):
    looks, told = [0], []

    def someone_waits():
        looks[0] += 1
        return int(looks[0] * share) > int((looks[0] - 1) * share)

    monkeypatch.setattr(pressure, "_someone_waits", someone_waits)
    pressure.give_way(lambda: told.append(1))
    assert clock[0] == pytest.approx(rest, rel=0.15)
    assert bool(told) == (rest > 1)  # short rests are not worth a notice


def test_rests_where_linux_does_not_tell(monkeypatch, clock, tmp_path):
    monkeypatch.setattr(pressure, "SOURCE", str(tmp_path / "missing"))
    pressure.give_way()
    assert clock[0] == pressure.BLIND_REST
    monkeypatch.setattr(pressure, "SOURCE", str(tmp_path / "stat"))
    for count in (0, 2):
        (tmp_path / "stat").write_text(f"cpu 1 2\nprocs_running 3\nprocs_blocked {count}\n")
        assert pressure._someone_waits() is (count > 0)


def test_failures(fake, video):
    with pytest.raises(ProbeError, match="bad file"):  # stops reading early
        count_packets(fake("echo 'bad file' >&2; exit 1"), video)
    Path(video).write_bytes(b"x")  # the time allowed grows with the size
    settings = fake("exec sleep 20", count_packets_timeout_seconds=1)
    with pytest.raises(ProbeError, match="timed out") as caught:
        count_packets(settings, video)
    assert caught.value.transient
