"""Reading whole files and giving way to others, with a stand-in for ffprobe."""

from pathlib import Path

import pytest

from app.config import Settings
from app.probe import pressure
from app.probe.ffprobe import ProbeError, count_packets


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


def test_large_files_get_more_time():
    assert Settings().count_packets_timeout(1_000_000_000) == 1800 + 5000


class Disk:
    """A clock and a disk that others keep busy until a given time."""

    def __init__(self, monkeypatch, busy_until):
        self.now, self.busy_until = 0.0, busy_until
        monkeypatch.setattr(pressure.time, "monotonic", lambda: self.now)
        monkeypatch.setattr(pressure.time, "sleep", self.sleep)
        monkeypatch.setattr(pressure, "_waited", lambda: min(self.now, self.busy_until))

    def sleep(self, seconds):
        self.now += seconds


@pytest.mark.parametrize(("busy_until", "least", "most"), [
    (0, 0.2, 0.2),  # quiet: a short look
    (10, 11, 12.5),  # busy: wait for it to end, and a second more
    (10_000, 30, 31.5),  # always busy: go on after a while
])
def test_give_way(monkeypatch, busy_until, least, most):
    disk = Disk(monkeypatch, busy_until)
    told = []
    pressure.give_way(lambda: told.append(disk.now))
    assert least <= disk.now <= most
    assert len(told) == pytest.approx(min(busy_until, 30), abs=1.5)


def test_rests_where_linux_does_not_tell(monkeypatch, tmp_path):
    waited = pressure._waited
    disk = Disk(monkeypatch, 0)
    monkeypatch.setattr(pressure, "_waited", waited)
    monkeypatch.setattr(pressure, "SOURCE", str(tmp_path / "missing"))
    pressure.give_way()
    assert disk.now == pressure.BLIND_PAUSE
    (tmp_path / "io").write_text("some avg10=0.00 avg60=0.00 avg300=0.00 total=2500000\nfull x\n")
    monkeypatch.setattr(pressure, "SOURCE", str(tmp_path / "io"))
    assert waited() == 2.5


def test_failures(fake, video):
    with pytest.raises(ProbeError, match="bad file"):  # stops reading early
        count_packets(fake("echo 'bad file' >&2; exit 1"), video)
    Path(video).write_bytes(b"x")  # the time allowed grows with the size
    settings = fake("exec sleep 20", count_packets_timeout_seconds=1)
    with pytest.raises(ProbeError, match="timed out") as caught:
        count_packets(settings, video)
    assert caught.value.transient
