"""Forced-subtitle classification (plan section 7). Pure functions, no I/O."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from app.classify.languages import MULTIPLE, NO_SPEECH, named_in

# Bump when the rules change, so workers recompute stored classifications.
LOGIC_VERSION = 4
# Before this version, the labels NO_SPEECH and MULTIPLE were not stored.
LABELS_SINCE = 4

COMMENTARY = re.compile(r"comment", re.IGNORECASE)
FORCED_TITLE = re.compile(r"forced|foreign|signs", re.IGNORECASE)


@dataclass(frozen=True)
class Audio:
    index: int
    language: str | None  # normalized
    is_default: bool = False
    title: str | None = None


@dataclass(frozen=True)
class Subtitle:
    label: str  # how reasons refer to the track, e.g. "Track #3"
    language: str | None  # normalized
    format_kind: str  # text, bitmap
    codec: str | None = None
    title: str | None = None
    is_forced: bool = False
    frame_count: int | None = None
    byte_count: int | None = None


@dataclass(frozen=True)
class Thresholds:
    max_ratio: float = 0.15
    min_frames: int = 3
    min_bytes: int = 100


@dataclass
class Result:
    status: str
    main_language: str | None = None
    language_source: str | None = None
    matched: int | None = None  # index into the subtitle list
    reasons: list[str] = field(default_factory=list)
    needs_packet_count: bool = False


def main_language(audio: Sequence[Audio]) -> tuple[str | None, str | None, str]:
    """Return (language, source, reason)."""
    if not audio:
        return None, None, "The file has no audio tracks."
    default = next((a for a in audio if a.is_default), None)
    if default and default.language:
        reason = f"Main language is '{default.language}', from default audio track"
        return default.language, "default_flag", f"{reason} #{default.index}."
    usable = next((a for a in audio if a.language), None)
    why = "the default audio track has no language" if default else "no default audio track"
    if usable:
        return (
            usable.language,
            "heuristic",
            f"Main language is '{usable.language}', from audio track #{usable.index} ({why}).",
        )
    return None, None, "No audio track has a usable language tag."


def _understood(audio: Sequence[Audio], languages: Sequence[str]) -> Audio | None:
    """The track in one of the viewer's languages that they would choose."""
    spoken = [a for a in audio if not COMMENTARY.search(a.title or "")]
    return next((a for x in languages for a in spoken if a.language == x), None)


def watched_language(
    audio: Sequence[Audio], languages: Sequence[str], prefer_original: bool = False
) -> tuple[str | None, str | None, str]:
    """The language the viewer will hear: one of theirs if the file has it, else the
    main language. With prefer_original always the main one, which stands in for the
    original. Return (language, source, reason)."""
    main = main_language(audio)
    if main[0] in languages or prefer_original:
        return main
    if track := _understood(audio, languages):
        return (
            track.language, "my_language",
            f"Audio track #{track.index} is in '{track.language}', one of your languages.",
        )
    return main


def _resolve_multiple(
    audio: Sequence[Audio], languages: Sequence[str]
) -> tuple[list[Audio], list[str]]:
    """Give tracks labeled as multiple languages the one that matters to the viewer: theirs
    if the title names it, as only the rest then needs translating. Return (audio, reasons)."""
    resolved, reasons = [], []
    for track in audio:
        if track.language == MULTIPLE:
            named = named_in(track.title)
            mine = next((x for x in languages if x in named), None)
            track = replace(track, language=mine or next(iter(named), None))
            reasons.append(
                f"Audio track #{track.index} is labeled as multiple languages, and its title "
                + (f"names {', '.join(repr(x) for x in named)}." if named else
                   "does not say which.")
            )
        resolved.append(track)
    return resolved, reasons


def _is_silent(audio: Sequence[Audio]) -> bool:
    """The main track has no speech, and no other one has any, except for commentary."""
    main = next((a for a in audio if a.is_default), audio[0] if audio else None)
    return main is not None and main.language == NO_SPEECH and not any(
        a.language not in (None, NO_SPEECH) and not COMMENTARY.search(a.title or "")
        for a in audio
    )


def _silent(subtitles: Sequence[Subtitle], languages: Sequence[str]) -> Result:
    """Such as a silent movie. A subtitle can only be for text in the picture."""
    result = Result("NOT_APPLICABLE", NO_SPEECH, "default_flag", reasons=[
        "The audio is labeled as having no speech (no linguistic content)."
    ])
    for i, sub in enumerate(subtitles):
        if sub.language in languages:
            result.status, result.matched = "OK_TAGGED", i
            result.reasons.append(f"{sub.label} is a '{sub.language}' subtitle.")
            return result
    result.reasons.append(
        "Babelcue can't see whether there are title cards in another language. If there are, "
        "set the status to Missing."
    )
    return result


def _events(track: Subtitle) -> float | None:
    """Comparable event count. PGS stores a 'show' and a 'clear' packet per event."""
    if track.frame_count is None:
        return None
    is_pgs = track.codec == "hdmv_pgs_subtitle"
    return track.frame_count / 2 if is_pgs else track.frame_count


def _small_reason(track: Subtitle, others: Sequence[Subtitle], t: Thresholds) -> str | None:
    """Why the track is small enough to look forced, or None."""
    frames = _events(track)
    other_frames = [f for o in others if (f := _events(o)) is not None]
    if frames is not None and other_frames:
        largest = max(other_frames)
        if frames >= t.min_frames and frames < largest * t.max_ratio:
            return (
                f"has {frames:.0f} events, {frames / largest:.0%} of the largest "
                f"track ({largest:.0f})"
            )
        return None  # Frame counts are the better signal; don't second-guess with bytes.
    # Bytes are only comparable within one format.
    other_bytes = [o.byte_count for o in others if o.codec == track.codec and o.byte_count]
    if track.byte_count is not None and other_bytes:
        largest = max(other_bytes)
        if track.byte_count >= t.min_bytes and track.byte_count < largest * t.max_ratio:
            return (
                f"is {track.byte_count} bytes, {track.byte_count / largest:.0%} of the "
                f"largest {track.codec} track ({largest})"
            )
    return None


def _can_compare(track: Subtitle, others: Sequence[Subtitle]) -> bool:
    if track.frame_count is not None and any(o.frame_count is not None for o in others):
        return True
    return track.byte_count is not None and any(
        o.byte_count and o.codec == track.codec for o in others
    )


def _says_forced(track: Subtitle) -> bool:
    return track.is_forced or bool(FORCED_TITLE.search(track.title or ""))


def _foreign(
    result: Result, subtitles: Sequence[Subtitle], languages: Sequence[str], t: Thresholds,
    dub: Audio | None = None,
) -> Result:
    """The viewer does not understand what they hear, so they need every line translated.
    A full subtitle does that, whether or not it is marked as forced. But if there is also
    a dub in their language, a forced one is probably made for that, and not full."""
    wanted = " or ".join(f"'{x}'" for x in languages)
    result.reasons.append(
        f"You need a full subtitle, because there is no audio in {wanted} (MY_LANGUAGES)."
        if dub is None else
        f"You need a full subtitle to watch it in '{result.main_language}' "
        f"(PREFER_ORIGINAL_AUDIO). Audio track #{dub.index} is a '{dub.language}' dub."
    )
    partial = []
    for i, sub in enumerate(subtitles):
        if sub.language not in languages:
            continue
        if small := _small_reason(sub, [s for j, s in enumerate(subtitles) if j != i], t):
            partial.append(f"{sub.label} is not a full subtitle: it {small}.")
            continue
        full = [s for j, s in enumerate(subtitles) if j != i and not _says_forced(s)]
        if dub and _says_forced(sub) and not _can_compare(sub, full):
            partial.append(f"{sub.label} is a forced subtitle, probably for the dub.")
            continue
        result.status, result.matched = "OK_TAGGED", i
        result.reasons.append(f"{sub.label} is a '{sub.language}' subtitle.")
        return result
    result.status = "MISSING"
    result.reasons += partial or [f"There is no {wanted} subtitle track."]
    return result


def classify(
    audio: Sequence[Audio],
    subtitles: Sequence[Subtitle],
    thresholds: Thresholds | None = None,
    language_override: str | None = None,
    languages: Sequence[str] = ("en",),
    prefer_original: bool = False,
) -> Result:
    """`languages` are the ones the viewer understands. With prefer_original, they do not
    want to watch a dub."""
    t = thresholds or Thresholds()
    audio, notes = _resolve_multiple(audio, languages)
    if not language_override and _is_silent(audio):
        return _silent(subtitles, languages)
    audio = [replace(a, language=None) if a.language == NO_SPEECH else a for a in audio]
    if language_override:
        lang, source = language_override, "override"
        why = f"Main language was set to '{lang}' by hand."
    else:
        lang, source, why = watched_language(audio, languages, prefer_original)
    result = Result("UNKNOWN", lang, source, reasons=[*notes, why])
    if lang is None:
        return result

    unlabeled = [s.label for s in subtitles if s.language is None]
    if unlabeled:
        result.reasons.append(
            f"Ignored {', '.join(unlabeled)}: the subtitle language is not labeled."
        )

    if lang not in languages:
        dub = _understood(audio, languages) if prefer_original else None
        return _foreign(result, subtitles, languages, t, dub)

    mine = [(i, s) for i, s in enumerate(subtitles) if s.language == lang]

    for i, sub in mine:
        if sub.is_forced:
            result.status, result.matched = "OK_TAGGED", i
            result.reasons.append(f"{sub.label} is a '{lang}' subtitle marked as forced.")
            return result

    texts = [(i, s) for i, s in mine if s.format_kind == "text"]
    bitmaps = [(i, s) for i, s in mine if s.format_kind == "bitmap"]

    for i, sub in texts:
        if sub.title and (found := FORCED_TITLE.search(sub.title)):
            result.status, result.matched = "FIXABLE_UNTAGGED", i
            result.reasons.append(
                f"{sub.label} is not marked as forced, but its title "
                f"\"{sub.title}\" contains \"{found[0].lower()}\"."
            )
            return result
    for i, sub in texts:
        others = [s for j, s in mine if j != i]
        if small := _small_reason(sub, others, t):
            result.status, result.matched = "FIXABLE_UNTAGGED", i
            result.reasons.append(f"{sub.label} is not marked as forced, but it {small}.")
            return result

    if texts:
        result.status, result.matched = "DERIVABLE", texts[0][0]
        result.reasons.append(
            f"No forced '{lang}' subtitle, but {texts[0][1].label} is a full text track "
            "that one could be derived from."
        )
        # Size could still reveal a forced track, but nothing here has usable statistics.
        result.needs_packet_count = len(mine) > 1 and any(
            not _can_compare(s, [o for j, o in mine if j != i]) for i, s in texts
        )
        if result.needs_packet_count:
            result.reasons.append(
                "Some tracks have no size statistics, so a small forced track may be "
                "hidden among them."
            )
        return result

    if bitmaps:
        result.status = "BITMAP_ONLY"
        labels = ", ".join(s.label for _, s in bitmaps)
        result.reasons.append(
            f"The only '{lang}' subtitles are images ({labels}) and none is marked as "
            "forced. Unsupported for generation."
        )
        return result

    result.status = "MISSING"
    result.reasons.append(f"There is no '{lang}' subtitle track.")
    return result
