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


def reason(path) -> str:
    with pytest.raises(matroska.Unusable) as caught:
        matroska.count_events(str(path))
    return str(caught.value)


def test_counts_every_track_in_order(video):
    assert matroska.count_events(str(video)) == [60, 5, 14]


def test_an_event_missing_from_the_index_is_noticed(video):
    data = video.read_bytes()
    at = data.rindex(CUES)
    # One entry of the first subtitle track (number 3) now belongs to the video.
    assert b"\xf7\x81\x03" in data[at:]
    video.write_bytes(data[:at] + data[at:].replace(b"\xf7\x81\x03", b"\xf7\x81\x01", 1))
    assert reason(video) == "track 3 has 60 events in one part, the index lists 59"


def test_a_track_missing_from_the_index_is_noticed(video):
    data = video.read_bytes()
    at = data.rindex(CUES)
    video.write_bytes(data[:at] + data[at:].replace(b"\xf7\x81\x04", b"\xf7\x81\x01"))
    assert reason(video) == "1 of 3 subtitle tracks not in the index"


def test_damaged_or_other_files(video, library):
    data = video.read_bytes()
    for size in [0, 1, 5, 40, 200, 1000, len(data) // 2, len(data) - 300, len(data) - 1]:
        video.write_bytes(data[:size])
        assert reason(video), size
    video.write_bytes(data.replace(CUES, b"\xec\x53\xbb\x6b"))
    assert reason(video) == "no index"
    video.write_bytes(bytes(100_000))
    assert reason(video)
    assert reason(library.video("B.mp4", subs=[Sub(codec="mov_text")])) == "not an MKV file"
    assert reason(library.video("C.mkv")) == "no subtitle tracks"
