"""Count the events of each subtitle track from the index (Cues) of a Matroska file.

Players use the index to seek. Most programs that write these files list every subtitle
event in it, so a few megabytes say what otherwise takes reading the whole file. Not all
do, and nothing in the file says so. The index is therefore compared with a few parts of
the file, and not used if an event is missing there.
"""

import os
from collections import Counter
from dataclasses import dataclass, field

EBML, SEGMENT, SEEK_HEAD, TRACKS, CLUSTER, CUES = (
    0x1A45DFA3, 0x18538067, 0x114D9B74, 0x1654AE6B, 0x1F43B675, 0x1C53BB6B)
SEEK, SEEK_ID, SEEK_POSITION = 0x4DBB, 0x53AB, 0x53AC
TRACK_ENTRY, TRACK_NUMBER, TRACK_TYPE = 0xAE, 0xD7, 0x83
CUE_POINT, CUE_POSITIONS, CUE_TRACK, CUE_CLUSTER = 0xBB, 0xB7, 0xF7, 0xF1
BLOCK_GROUP, BLOCK, SIMPLE_BLOCK = 0xA0, 0xA1, 0xA3
SUBTITLE = 0x11

HEADER = 12  # the longest ID and size
LONGEST = 64 << 20  # of an element read into memory; real ones are far shorter
SAMPLES = 4  # parts compared, of each of the two kinds in _compare


class Unusable(Exception):
    """The index is missing, incomplete or not understood. The message says which."""

    def __init__(self, reason: str = "damaged or not understood"):
        super().__init__(reason)


@dataclass
class _Index:
    subtitles: list[int]  # track numbers, in the order of the file
    events: Counter = field(default_factory=Counter)  # track number -> events
    # cluster position -> track number -> events
    clusters: dict[int, Counter] = field(default_factory=dict)


def count_events(path: str) -> list[int]:
    """The events of each subtitle track, in the order of the file. Raises Unusable if the
    index does not reliably tell."""
    with open(path, "rb") as file:
        try:
            index = _read_index(file)
            if not index.subtitles:
                raise Unusable("no subtitle tracks")
            # A track without any event is more likely one that was not indexed.
            if empty := sum(not index.events[t] for t in index.subtitles):
                raise Unusable(
                    f"{empty} of {len(index.subtitles)} subtitle tracks not in the index")
            _compare(file, index)
        except (IndexError, KeyError):
            raise Unusable from None
        return [index.events[t] for t in index.subtitles]


def _number(data: bytes, at: int, keep_marker: bool) -> tuple[int, int]:
    """A variable-length number and where it ends. IDs keep the bit that marks the length."""
    first = data[at]
    if not first:
        raise Unusable
    length = 9 - first.bit_length()
    end = at + length
    if end > len(data):
        raise Unusable
    value = int.from_bytes(data[at:end])
    if keep_marker:
        return value, end
    value &= (1 << 7 * length) - 1
    if value == (1 << 7 * length) - 1:
        raise Unusable  # "unknown size", as in live recordings
    return value, end


def _header(file, at: int) -> tuple[int, int, int]:
    """ID, start of the content and its size, of the element at this position."""
    if at >= os.fstat(file.fileno()).st_size:
        raise Unusable
    file.seek(at)
    data = file.read(HEADER)
    name, end = _number(data, 0, True)
    size, end = _number(data, end, False)
    return name, at + end, size


def _content(file, start: int, size: int) -> bytes:
    if size > LONGEST:
        raise Unusable
    file.seek(start)
    data = file.read(size)
    if len(data) < size:
        raise Unusable
    return data


def _children(data: bytes):
    at = 0
    while at < len(data):
        name, at = _number(data, at, True)
        size, at = _number(data, at, False)
        yield name, data[at:at + size]
        at += size


def _read_index(file) -> _Index:
    if file.read(4) != EBML.to_bytes(4):
        raise Unusable("not an MKV file")
    _, start, size = _header(file, 0)
    name, segment, size = _header(file, start + size)
    if name != SEGMENT:
        raise Unusable
    cues_at, tracks, at = None, None, segment
    while at < segment + size and (cues_at is None or tracks is None):
        name, start, length = _header(file, at)
        if name == SEEK_HEAD:
            for child, seek in _children(_content(file, start, length)):
                if child == SEEK:
                    entry = dict(_children(seek))
                    if int.from_bytes(entry[SEEK_ID]) == CUES:
                        cues_at = segment + int.from_bytes(entry[SEEK_POSITION])
        elif name == TRACKS:
            tracks = _content(file, start, length)
        elif name == CUES:
            cues_at = at
        elif name == CLUSTER:
            break  # Everything else needed comes before the first one.
        at = start + length
    if cues_at is None:
        raise Unusable("no index")
    if tracks is None:
        raise Unusable

    entries = [dict(_children(e)) for name, e in _children(tracks) if name == TRACK_ENTRY]
    index = _Index([
        int.from_bytes(e[TRACK_NUMBER]) for e in entries
        if int.from_bytes(e[TRACK_TYPE]) == SUBTITLE
    ])
    name, start, length = _header(file, cues_at)
    if name != CUES:
        raise Unusable
    for name, point in _children(_content(file, start, length)):
        if name != CUE_POINT:
            continue
        for name, positions in _children(point):
            if name == CUE_POSITIONS:
                entry = dict(_children(positions))
                track = int.from_bytes(entry[CUE_TRACK])
                cluster = segment + int.from_bytes(entry[CUE_CLUSTER])
                index.events[track] += 1
                index.clusters.setdefault(cluster, Counter())[track] += 1
    return index


def _spread(items: list[int]) -> list[int]:
    """A few of these, evenly spread and away from both ends."""
    return [items[len(items) * (2 * i + 1) // (2 * SAMPLES)] for i in range(SAMPLES)] \
        if len(items) > SAMPLES else items


def _compare(file, index: _Index) -> None:
    """Check that a few clusters hold exactly the subtitle events that the index lists: some
    where it lists any, and some where it lists none."""
    wanted = set(index.subtitles)
    listed, others = [], []
    for position, events in sorted(index.clusters.items()):
        (listed if wanted & events.keys() else others).append(position)
    for position in _spread(listed) + _spread(others):
        name, start, size = _header(file, position)
        if name != CLUSTER:
            raise Unusable
        found = Counter()
        for name, data in _children(_content(file, start, size)):
            if name == BLOCK_GROUP:
                name, data = next(((n, d) for n, d in _children(data) if n == BLOCK), (0, b""))
            if name in (BLOCK, SIMPLE_BLOCK):
                found[_number(data, 0, False)[0]] += 1
        for track in wanted:
            listed_here = index.clusters[position][track]
            if found[track] != listed_here:
                raise Unusable(
                    f"track {track} has {found[track]} events in one part, "
                    f"the index lists {listed_here}")
