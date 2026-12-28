"""Subtitle files next to a video, such as 'Movie (2010).en.forced.srt'."""

import hashlib
import os
import re
import unicodedata
from collections.abc import Container, Iterable
from dataclasses import dataclass, field

from app.classify.languages import from_filename_token
from app.probe.parser import SubtitleInfo
from app.scanner.titles import Guess, guess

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
_CUE_END = re.compile(
    rb"-->[ \t]*(?:(\d{1,3}):)?(\d{1,2}):(\d{1,2})[,.]\d"
    rb"|^Dialogue:[^,\n]*,[^,\n]*,[ \t]*(\d{1,3}):(\d{1,2}):(\d{1,2})[.]\d", re.MULTILINE
)
_TAG_AT_END = re.compile(r"(.+)[_-]([^._-]+)")
_LAST_WORD = re.compile(r"(^|[._\-\s()\[\]]+)([^._\-\s()\[\]]+)[\s)\]]*$")
MAX_READ = 20 * 1024 * 1024


@dataclass(frozen=True)
class Sidecar:
    path: str
    size: int
    mtime_ns: int


def _stem(name: str) -> str:
    """Capitals and how accents are stored do not make another name."""
    return unicodedata.normalize("NFC", os.path.splitext(name)[0]).casefold()


def _is_tag(word: str) -> bool:
    word = word.lower()
    return word == "forced" or word in _IGNORED_TOKENS or bool(from_filename_token(word))


def _owner(subtitle: str, stems: Container[str]) -> str | None:
    """The longest of the stems that the subtitle's name starts with, so that
    'Film.Extended.en.srt' belongs to 'Film.Extended.mkv' and not to 'Film.mkv'."""
    stem = _stem(subtitle)
    while stem and stem not in stems:
        tag = _TAG_AT_END.fullmatch(stem)
        stem = tag[1] if tag and _is_tag(tag[2]) else stem.rpartition(".")[0]
        stem = stem.rstrip(" _-")
    return stem or None


_NAMELESS = "?"


def _identity(name: str) -> Guess:
    """From the name alone. 'S01E02.srt' is an episode of an unknown show."""
    return guess(f"/{_NAMELESS}/{name}", "/")


def _candidates(subtitle: str, videos: dict[str, Guess], own_folder: bool) -> list[str]:
    """Videos that a subtitle with another name can be for."""
    found = _identity(subtitle)
    if own_folder and len(videos) == 1:
        [(name, video)] = videos.items()
        same = None in (found.episode, video.episode) or (
            (found.season, found.episode) == (video.season, video.episode))
        return [name] if same else []
    if found.episode is not None:
        return [
            name for name, video in videos.items()
            if (video.season, video.episode) == (found.season, found.episode)
            and (_NAMELESS in (video.name, found.name) or video.sort_name == found.sort_name)
        ]
    if found.title_kind == "movie":
        return [name for name, video in videos.items() if video.key == found.key]
    # Such as 'en.srt'. Only versions of one movie are few enough to name them all.
    one_movie = len({v.key for v in videos.values()}) == 1 and all(
        v.title_kind == "movie" for v in videos.values())
    return list(videos) if own_folder and one_movie else []


@dataclass
class Matches:
    """Names of subtitle files, by the name of their video."""

    sure: dict[str, list[str]] = field(default_factory=dict)
    unclear: dict[str, list[str]] = field(default_factory=dict)  # for one of several videos

    def of(self, video: str) -> list[str]:
        return self.sure.get(video, []) + self.unclear.get(video, [])


def match(videos: Iterable[str], subtitles: Iterable[str], own_folder: bool = False) -> Matches:
    """Find the video of each subtitle in a folder. The same name counts most. If there is
    none, such as after an upgrade, the only video in the folder or the only one for the same
    movie or episode does. own_folder: this is not a library's top folder, where unrelated
    movies can be side by side."""
    videos = list(videos)
    stems: dict[str, list[str]] = {}
    for video in videos:
        stems.setdefault(_stem(video), []).append(video)
    result, identities = Matches(), None
    for name in subtitles:
        if owner := _owner(name, stems):
            for video in stems[owner]:
                result.sure.setdefault(video, []).append(name)
            continue
        if identities is None:
            identities = {v: _identity(v) for v in videos}
        found = _candidates(name, identities, own_folder)
        target = result.sure if len(found) == 1 else result.unclear
        for video in found:
            target.setdefault(video, []).append(name)
    return result


def signature(sidecars: Iterable[Sidecar]) -> str:
    """Changes when a sidecar is added, edited or removed. Empty when there are none."""
    items = sorted((os.path.basename(s.path), s.size, s.mtime_ns) for s in sidecars)
    if not items:
        return ""
    return hashlib.blake2b(repr(items).encode(), digest_size=16).hexdigest()


def _last_tags(name: str) -> list[str]:
    """'Other name.en.forced' -> ['en', 'forced']. Also for '2_English' and 'en'."""
    tags: list[str] = []
    while name:
        last = name.rpartition(".")[2]
        if _is_tag(last):  # a whole one first, such as 'en-US'
            tags.insert(0, last)
            name = name[: -len(last)].rstrip(".")
            continue
        found = _LAST_WORD.search(name)
        # After a space, two letters are more likely a word: 'Let It'.
        if not found or not _is_tag(found[2]) or (len(found[2]) == 2 and found[1].isspace()):
            break
        tags.insert(0, found[2])
        name = name[: found.start()]
    return tags


def describe(video_path: str, sidecar_path: str) -> SubtitleInfo:
    video, name = os.path.basename(video_path), os.path.basename(sidecar_path)
    base, ext = os.path.splitext(unicodedata.normalize("NFC", name))
    codec, kind = FORMATS[ext.lower()]
    stem = _stem(video)
    other_name = _owner(name, {stem}) is None
    if other_name:
        tokens = _last_tags(base)
    else:
        tokens = [t for part in base[len(stem):].split(".") if (t := part.strip(" _-"))]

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
        other_name=other_name,
    )


def add_statistics(info: SubtitleInfo) -> None:
    """Count the cues in a text sidecar, and see when they end. These files are small."""
    size = os.stat(info.path).st_size
    info.byte_count = size
    info.stats_source = "sidecar"
    if info.format_kind == "text" and size <= MAX_READ:
        with open(info.path, "rb") as handle:
            data = handle.read()
        if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            data = data.decode("utf-16", "replace").encode()
        info.frame_count = len(_CUE.findall(data))
        ends = sorted(
            int(h or 0) * 3600 + int(m) * 60 + int(s)
            for a, b, c, d, e, f in _CUE_END.findall(data)
            for h, m, s in [(a, b, c) if b else (d, e, f)]
        )
        # Not the very last one: that is often a credit with an impossible time.
        info.duration = float(ends[-2]) if len(ends) > 1 else None
