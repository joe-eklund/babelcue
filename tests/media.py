"""Generate tiny videos with ffmpeg."""

import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Sub:
    language: str | None = "eng"
    codec: str = "srt"  # srt, ass, mov_text, pgs
    events: int = 40
    title: str | None = None
    forced: bool = False


def srt(events: int) -> str:
    def stamp(ms):
        return f"00:00:{ms // 1000:02d},{ms % 1000:03d}"

    return "\n".join(
        f"{i + 1}\n{stamp(i * 40)} --> {stamp(i * 40 + 30)}\nLine {i}\n" for i in range(events)
    )


def pgs(events: int) -> bytes:
    """A minimal PGS stream: ffmpeg cannot encode one, but it can copy it into MKV.
    Each event is a 'show' and a 'clear' display set, as on a real disc."""
    out = b""
    for i in range(events * 2):
        pts = i * 1800  # 90 kHz clock
        number = i.to_bytes(2)
        composition = b"\x02\xd0\x01\xe0\x10" + number + b"\x80\x00\x00\x00"
        for kind, body in ((0x16, composition), (0x80, b"")):
            out += b"PG" + pts.to_bytes(4) + bytes(4) + bytes([kind])
            out += len(body).to_bytes(2) + body
    return out


class Library:
    def __init__(self, root: Path):
        self.root = root
        self._sources = root.parent / "sources"
        self._sources.mkdir(exist_ok=True)

    def video(self, name: str, audio=("eng",), subs=(), default_audio: int | None = 0,
              statistics: bool = True) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        cmd = ["ffmpeg", "-v", "error", "-y",
               "-f", "lavfi", "-i", "color=black:s=720x480:r=5:d=1"]
        maps = ["-map", "0:v"]
        for _ in audio:
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=8000:cl=mono:d=1"]
        for i, sub in enumerate(subs):
            source = self._sources / f"{path.stem}-{i}.srt"
            source.write_text(srt(sub.events))
            if sub.codec == "pgs":
                source = source.with_suffix(".sup")
                source.write_bytes(pgs(sub.events))
            cmd += ["-i", str(source)]
        maps += [x for i in range(len(audio) + len(subs)) for x in ("-map", str(i + 1))]
        cmd += [*maps, "-c:v", "mpeg4", "-c:a", "aac", "-t", "3"]
        for i, language in enumerate(audio):
            if language:
                cmd += [f"-metadata:s:a:{i}", f"language={language}"]
            cmd += [f"-disposition:a:{i}", "default" if i == default_audio else "0"]
        for i, sub in enumerate(subs):
            cmd += [f"-c:s:{i}", "copy" if sub.codec == "pgs" else sub.codec]
            if sub.language:
                cmd += [f"-metadata:s:s:{i}", f"language={sub.language}"]
            if sub.title:
                cmd += [f"-metadata:s:s:{i}", f"title={sub.title}"]
            # mkvmerge writes these statistics; ffmpeg does not.
            if statistics and path.suffix == ".mkv":
                packets = sub.events * 2 if sub.codec == "pgs" else sub.events
                cmd += [f"-metadata:s:s:{i}", f"NUMBER_OF_FRAMES={packets}",
                        f"-metadata:s:s:{i}", f"NUMBER_OF_BYTES={sub.events * 7}"]
            cmd += [f"-disposition:s:{i}", "forced" if sub.forced else "0"]
        if path.suffix == ".mkv" and default_audio is None:
            cmd += ["-default_mode", "passthrough"]
        subprocess.run([*cmd, str(path)], check=True, capture_output=True, text=True)
        return path

    def text(self, name: str, content: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path
