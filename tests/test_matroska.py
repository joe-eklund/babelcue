"""Counting subtitle events from the index of real files."""

import pytest

from app.probe import matroska
from tests.media import Sub

CUES = b"\x1c\x53\xbb\x6b"


@pytest.fixture
def video(library):
    return library.video("A (2001).mkv", statistics=False,
                         subs=[Sub(events=60), Sub(codec="ass", events=5),
                               Sub(codec="pgs", events=7)])


def test_counts_every_track_in_order(video):
    assert matroska.count_events(str(video)) == [60, 5, 14]


def test_an_event_missing_from_the_index_is_noticed(video):
    data = video.read_bytes()
    at = data.rindex(CUES)
    # One entry of the first subtitle track (number 3) now belongs to the video.
    assert b"\xf7\x81\x03" in data[at:]
    video.write_bytes(data[:at] + data[at:].replace(b"\xf7\x81\x03", b"\xf7\x81\x01", 1))
    assert matroska.count_events(str(video)) is None


def test_a_track_missing_from_the_index_is_noticed(video):
    data = video.read_bytes()
    at = data.rindex(CUES)
    video.write_bytes(data[:at] + data[at:].replace(b"\xf7\x81\x04", b"\xf7\x81\x01"))
    assert matroska.count_events(str(video)) is None


def test_damaged_or_other_files(video, library):
    data = video.read_bytes()
    for size in [0, 1, 5, 40, 200, 1000, len(data) // 2, len(data) - 300, len(data) - 1]:
        video.write_bytes(data[:size])
        assert matroska.count_events(str(video)) is None, size
    video.write_bytes(data.replace(CUES, b"\xec\x53\xbb\x6b"))
    assert matroska.count_events(str(video)) is None
    video.write_bytes(bytes(100_000))
    assert matroska.count_events(str(video)) is None
    assert matroska.count_events(str(library.video("B.mp4", subs=[Sub(codec="mov_text")]))) is None
    assert matroska.count_events(str(library.video("C.mkv"))) is None
