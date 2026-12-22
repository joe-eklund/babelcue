"""Subtitle files next to a video, such as 'Movie (2010).en.forced.srt'."""

import hashlib
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.classify.languages import from_filename_token
from app.probe.parser import SubtitleInfo

# extension -> (ffprobe-style codec name, kind)
FORMATS = {
    ".srt": ("subrip", "text"),
    ".ass": ("ass", "text"),
    ".ssa": ("ssa", "text"),
    ".vtt": ("webvtt", "text"),
    ".sup": ("hdmv_pgs_subtitle", "bitmap"),
    ".idx": ("dvd_subtitle", "bitmap"),
}
_IGNORED_TOKENS = {"default", "sdh", "cc", "hi"}
_CUE = re.compile(rb"-->|^Dialogue:", re.MULTILINE)
MAX_READ = 20 * 1024 * 1024


@dataclass(frozen=True)
class Sidecar:
    path: str
    size: int
    mtime_ns: int


def match(videos: Iterable[str], subtitles: Iterable[str]) -> dict[str, list[str]]:
    """Map each video name to its sidecar names.

    The longest matching stem wins, so 'Film.Extended.en.srt' belongs to
    'Film.Extended.mkv' and not to 'Film.mkv'.
    """
    stems: dict[str, list[str]] = {}
    for video in videos:
        stems.setdefault(os.path.splitext(video)[0], []).append(video)
    found: dict[str, list[str]] = {}
    for name in subtitles:
        stem = os.path.splitext(name)[0]
        while stem and stem not in stems:
            stem = stem.rpartition(".")[0]
        for video in stems.get(stem, []) if stem else []:
            found.setdefault(video, []).append(name)
    return found


def signature(sidecars: Iterable[Sidecar]) -> str:
    """Changes when a sidecar is added, edited or removed. Empty when there are none."""
    items = sorted((os.path.basename(s.path), s.size, s.mtime_ns) for s in sidecars)
    if not items:
        return ""
    return hashlib.blake2b(repr(items).encode(), digest_size=16).hexdigest()


def describe(video_path: str, sidecar_path: str) -> SubtitleInfo:
    stem = os.path.splitext(os.path.basename(video_path))[0]
    base, ext = os.path.splitext(os.path.basename(sidecar_path))
    codec, kind = FORMATS[ext.lower()]
    tokens = [t for t in base[len(stem):].split(".") if t]

    language, forced, rest = None, False, []
    for token in tokens:
        lower = token.lower()
        if lower == "forced":
            forced = True
        elif lower in _IGNORED_TOKENS:
            rest.append(token)
        elif language is None and (code := from_filename_token(token)):
            language = code
        else:
            rest.append(token)
    # '.hi.' means "hearing impaired" after a language, but Hindi on its own.
    if language is None and any(t.lower() == "hi" for t in rest):
        language = "hi"
        rest = [t for t in rest if t.lower() != "hi"]

    return SubtitleInfo(
        codec=codec, format_kind=kind, language=language, title=" ".join(rest) or None,
        is_forced=forced, is_default=any(t.lower() == "default" for t in rest),
        path=sidecar_path, source="external",
    )


def add_statistics(info: SubtitleInfo) -> None:
    """Count cues in a text sidecar. These files are small."""
    size = os.stat(info.path).st_size
    info.byte_count = size
    info.stats_source = "sidecar"
    if info.format_kind == "text" and size <= MAX_READ:
        with open(info.path, "rb") as handle:
            data = handle.read()
        if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            data = data.decode("utf-16", "replace").encode()
        info.frame_count = len(_CUE.findall(data))
