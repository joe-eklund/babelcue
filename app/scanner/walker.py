"""Directory walk. Reads names, sizes and mtimes only; never opens a file."""

import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from app.scanner import sidecars


def _is_utf8(name: str) -> bool:
    try:
        name.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


@dataclass
class Found:
    path: str
    size: int
    mtime_ns: int
    sidecar_sig: str = ""


@dataclass
class Walk:
    """Iterate to walk. Afterward, `unreadable` lists what could not be seen."""

    root: str
    extensions: frozenset[str]
    is_ignored: Callable[[str], bool]
    unreadable: list[str] = field(default_factory=list)  # folders and files
    bad_names: list[str] = field(default_factory=list)

    def __iter__(self) -> Iterator[Found]:
        stack = [self.root]
        while stack:
            folder = stack.pop()
            try:
                with os.scandir(folder) as entries:
                    listing = sorted(entries, key=lambda e: e.name)
            except OSError:
                self.unreadable.append(folder)
                continue
            folders, videos, subtitles = [], {}, {}
            for entry in listing:
                if entry.name.startswith(".") or self.is_ignored(entry.name):
                    continue
                if not _is_utf8(entry.name):
                    self.bad_names.append(os.fsencode(entry.path).decode("utf-8", "replace"))
                    continue
                try:
                    # Folder symlinks are not followed: they can form loops.
                    if entry.is_dir(follow_symlinks=False):
                        folders.append(entry.path)
                        continue
                    ext = os.path.splitext(entry.name)[1].lower()
                    if ext in self.extensions:
                        videos[entry.name] = entry
                    elif ext in sidecars.FORMATS:
                        subtitles[entry.name] = entry
                except OSError:
                    self.unreadable.append(entry.path)
            yield from self._files(videos, subtitles, folder != self.root)
            stack.extend(reversed(folders))

    def _files(self, videos: dict, subtitles: dict, own_folder: bool) -> Iterator[Found]:
        matched = sidecars.match(videos, subtitles, own_folder)
        for name, entry in videos.items():
            try:
                info = entry.stat()
                sig = sidecars.signature(
                    sidecars.Sidecar(subtitles[s].path, st.st_size, st.st_mtime_ns)
                    for s in matched.of(name)
                    if (st := subtitles[s].stat())
                )
            except OSError:
                self.unreadable.append(entry.path)
                continue
            yield Found(entry.path, info.st_size, info.st_mtime_ns, sig)

    def is_protected(self, path: str) -> bool:
        """True if the path may exist but could not be checked."""
        return any(path == u or path.startswith(u.rstrip("/") + "/") for u in self.unreadable)


def sidecars_of(
    video_path: str, root: str, extensions: frozenset[str], is_ignored: Callable[[str], bool],
) -> tuple[list[str], list[str], str]:
    """Paths of the sidecars of one video, names of those that may be for another one, and
    the signature of both."""
    folder = os.path.dirname(video_path)
    videos, subtitles = [], {}
    with os.scandir(folder) as entries:
        for entry in entries:
            ext = os.path.splitext(entry.name)[1].lower()
            if (
                entry.name.startswith(".") or is_ignored(entry.name) or not _is_utf8(entry.name)
            ):
                continue
            if ext in extensions:
                videos.append(entry.name)
            elif ext in sidecars.FORMATS:
                subtitles[entry.name] = entry
        matched = sidecars.match(videos, subtitles, folder != root)
        video = os.path.basename(video_path)
        found = []
        for name in matched.of(video):
            info = subtitles[name].stat()
            found.append(sidecars.Sidecar(subtitles[name].path, info.st_size, info.st_mtime_ns))
    sure = sorted(subtitles[n].path for n in matched.sure.get(video, []))
    return sure, sorted(matched.unclear.get(video, [])), sidecars.signature(found)
