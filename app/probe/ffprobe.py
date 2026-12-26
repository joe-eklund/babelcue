"""Run ffprobe. Arguments are always a list, so no shell sees file names."""

import errno
import json
import os
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable

from app.config import Settings
from app.probe import pressure

TRANSIENT_ERRNOS = {
    errno.ESTALE, errno.EIO, errno.ETIMEDOUT, errno.ENOTCONN, errno.EHOSTDOWN,
    errno.EHOSTUNREACH, errno.ENETDOWN, errno.ENETUNREACH,
}
_TRANSIENT_TEXT = (
    "input/output error", "stale file handle", "stale nfs file handle",
    "connection timed out", "transport endpoint is not connected", "host is down",
)


CHUNK = 1024 * 1024


class ProbeError(Exception):
    """transient means the storage misbehaved, not the file."""

    def __init__(self, message: str, transient: bool = False):
        super().__init__(message)
        self.transient = transient


def is_transient(exc: OSError) -> bool:
    return exc.errno in TRANSIENT_ERRNOS


def _run(settings: Settings, args: list[str], path: str, timeout: float) -> dict:
    command = _command(settings, args, f"file:{path}")
    try:
        done = subprocess.run(
            command, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL
        )
    except subprocess.TimeoutExpired:
        raise ProbeError(f"ffprobe timed out after {timeout:.0f} s", transient=True) from None
    except OSError as exc:
        raise ProbeError(f"could not run ffprobe: {exc}") from exc
    return _result(done)


def _command(settings: Settings, args: list[str], source: str) -> list[str]:
    return [settings.ffprobe_path, "-v", "error", "-print_format", "json", *args, "-i", source]


def _result(done: subprocess.CompletedProcess) -> dict:
    if done.returncode != 0:
        lines = done.stderr.decode("utf-8", "replace").replace("\x00", "").strip().splitlines()
        message = (lines[-1] if lines else f"exit code {done.returncode}")[-500:]
        transient = any(t in message.lower() for t in _TRANSIENT_TEXT)
        raise ProbeError(f"ffprobe failed: {message}", transient=transient)
    try:
        return json.loads(done.stdout.decode("utf-8", "replace"))
    except ValueError as exc:
        raise ProbeError("ffprobe returned invalid JSON") from exc


def probe(settings: Settings, path: str) -> dict:
    limits = ["-probesize", "1000000", "-analyzeduration", "1000000"]
    args = [*(limits if settings.is_network else []), "-show_format", "-show_streams"]
    return _run(settings, args, path, settings.effective_probe_timeout)


def count_packets(
    settings: Settings, path: str, checkpoint: Callable[[], None] = lambda: None,
    on_busy: Callable[[], None] = lambda: None,
) -> dict:
    """Reads the whole file: only for ambiguous files, at the lowest priority. The file is
    read here and piped to ffprobe, so that reading can pause for other programs.
    checkpoint is called about every second and may raise to give up;
    on_busy while others wait for a disk."""
    args = [
        "-count_packets", "-select_streams", "s",
        "-show_entries", "stream=index,nb_read_packets",
    ]
    with (
        open(path, "rb", buffering=0) as source,
        tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err,
    ):
        timeout = settings.count_packets_timeout(os.fstat(source.fileno()).st_size)
        command = _command(settings, args, "pipe:0")
        try:
            # Files for the output: a full pipe would block ffprobe while it is being fed.
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=out, stderr=err)
        except OSError as exc:
            raise ProbeError(f"could not run ffprobe: {exc}") from exc
        expired = threading.Event()
        timer = threading.Timer(timeout, lambda: (expired.set(), process.kill()))
        timer.start()
        try:
            _feed(source, process.stdin, checkpoint, on_busy)
            process.wait()
        finally:
            timer.cancel()
            process.kill()
            process.wait()
        if expired.is_set():
            raise ProbeError(f"ffprobe timed out after {timeout:.0f} s", transient=True)
        out.seek(0)
        err.seek(0)
        return _result(
            subprocess.CompletedProcess(command, process.returncode, out.read(), err.read())
        )


def _feed(
    source, target, checkpoint: Callable[[], None], on_busy: Callable[[], None],
) -> None:
    """Copy the file, giving way whenever other programs wait for a disk."""
    done, slice_end = 0, 0.0  # so it looks before the first read too
    try:
        with target:
            while True:
                if time.monotonic() >= slice_end:
                    pressure.give_way(on_busy)
                    checkpoint()
                    slice_end = time.monotonic() + pressure.WORK_SECONDS
                if not (chunk := source.read(CHUNK)):
                    break
                target.write(chunk)
                if hasattr(os, "posix_fadvise"):
                    # Read once and never again, so do not push other data out of memory.
                    os.posix_fadvise(source.fileno(), done, len(chunk), os.POSIX_FADV_DONTNEED)
                done += len(chunk)
    except BrokenPipeError:
        pass  # ffprobe stopped early; its exit code says why.
