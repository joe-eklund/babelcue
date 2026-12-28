"""Turn ffprobe JSON into track records."""

from dataclasses import dataclass, field

from app.classify.languages import normalize, of_audio

BITMAP_CODECS = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub"}
PGS_CODECS = {"hdmv_pgs_subtitle"}


@dataclass
class AudioInfo:
    index: int
    codec: str | None
    language: str | None
    title: str | None
    channels: int | None
    is_default: bool


@dataclass
class SubtitleInfo:
    codec: str | None
    format_kind: str
    language: str | None
    title: str | None = None
    is_default: bool = False
    is_forced: bool = False
    index: int | None = None
    path: str | None = None
    source: str = "embedded"
    frame_count: int | None = None
    byte_count: int | None = None
    duration: float | None = None
    stats_source: str = "none"
    other_name: bool = False  # than the video; external only


@dataclass
class ProbeResult:
    container: str | None
    duration: float | None
    audio: list[AudioInfo] = field(default_factory=list)
    subtitles: list[SubtitleInfo] = field(default_factory=list)
    unclear_subtitles: list[str] = field(default_factory=list)  # may be for another video


def _clean(value) -> str | None:
    """PostgreSQL text cannot hold NUL bytes, which broken muxers do produce."""
    if value is None:
        return None
    return str(value).replace("\x00", "").strip() or None


def _number(value, convert):
    try:
        number = convert(value)
        return number if 0 <= number < 2**62 else None
    except (TypeError, ValueError, OverflowError):
        return None


def _seconds(value) -> float | None:
    """'5025.12' or '01:23:45.120000000'."""
    if isinstance(value, str) and ":" in value:
        try:
            hours, minutes, seconds = value.split(":")
            return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
        except ValueError:
            return None
    return _number(value, float)


def _statistic(tags: dict, name: str):
    """mkvmerge tag, which older versions suffix with a language (NAME-eng)."""
    if name in tags:
        return tags[name]
    return next((v for k, v in tags.items() if k.startswith(name + "-")), None)


def container_name(format_name: str | None, path: str) -> str | None:
    if not format_name:
        return None
    if "matroska" in format_name:
        return "webm" if path.lower().endswith(".webm") else "mkv"
    if "mp4" in format_name:
        return "mov" if path.lower().endswith(".mov") else "mp4"
    return format_name.split(",")[0]


def parse(data: dict, path: str) -> ProbeResult:
    fmt = data.get("format") or {}
    result = ProbeResult(
        container=container_name(fmt.get("format_name"), path),
        duration=_seconds(fmt.get("duration")),
    )
    for stream in data.get("streams") or []:
        kind = stream.get("codec_type")
        if kind not in ("audio", "subtitle"):
            continue
        tags = {str(k).upper(): v for k, v in (stream.get("tags") or {}).items()}
        disposition = stream.get("disposition") or {}
        common = {
            "index": int(stream["index"]),
            "codec": _clean(stream.get("codec_name")),
            "language": normalize(_clean(tags.get("LANGUAGE"))),
            # MP4 keeps track names in handler_name; the muxers' defaults are noise.
            "title": _clean(tags.get("TITLE")) or _handler_title(tags.get("HANDLER_NAME")),
            "is_default": bool(disposition.get("default")),
        }
        if kind == "audio":
            common["language"] = of_audio(_clean(tags.get("LANGUAGE")))
            result.audio.append(
                AudioInfo(**common, channels=_number(stream.get("channels"), int))
            )
            continue
        frames = _number(_statistic(tags, "NUMBER_OF_FRAMES"), int)
        if frames is None:
            frames = _number(stream.get("nb_frames"), int)  # MP4 has it in the header
        size = _number(_statistic(tags, "NUMBER_OF_BYTES"), int)
        result.subtitles.append(
            SubtitleInfo(
                **common,
                format_kind="bitmap" if common["codec"] in BITMAP_CODECS else "text",
                is_forced=bool(disposition.get("forced")),
                frame_count=frames,
                byte_count=size,
                duration=_seconds(_statistic(tags, "DURATION") or stream.get("duration")),
                stats_source="tag" if frames is not None or size is not None else "none",
            )
        )
    return result


def _handler_title(value) -> str | None:
    title = _clean(value)
    if title and title.lower().replace(" ", "") in {
        "subtitlehandler", "soundhandler", "subtitlemediahandler", "soundmediahandler",
    }:
        return None
    return title


def parse_packet_counts(data: dict) -> dict[int, int]:
    counts = {}
    for stream in data.get("streams") or []:
        count = _number(stream.get("nb_read_packets"), int)
        if count is not None:
            counts[int(stream["index"])] = count
    return counts
