"""Reading whole files at a limited speed, with a stand-in for ffprobe."""

import time

import pytest

from app.config import Settings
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


@pytest.mark.parametrize(("limit", "least", "most"), [(8, 0.45, 2), (0, 0, 0.4)])
def test_speed_limit(fake, video, limit, least, most):
    settings = fake("echo \"{\\\"bytes\\\": $(wc -c)}\"", count_packets_mb_per_second=limit)
    start = time.monotonic()
    assert count_packets(settings, video) == {"bytes": 4_000_000}
    assert least <= time.monotonic() - start < most


def test_large_files_get_more_time():
    assert Settings().count_packets_timeout(60_000_000_000) == 1800 + 3000
    assert Settings(count_packets_mb_per_second=0).count_packets_timeout(10**12) == 1800


def test_failures(fake, video):
    with pytest.raises(ProbeError, match="bad file"):  # stops reading early
        count_packets(fake("echo 'bad file' >&2; exit 1"), video)
    settings = fake("exec sleep 20", count_packets_timeout_seconds=1, count_packets_mb_per_second=0)
    with pytest.raises(ProbeError, match="timed out") as caught:
        count_packets(settings, video)
    assert caught.value.transient
