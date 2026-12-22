"""Run ffprobe. Arguments are always a list, so no shell sees file names."""

import errno
import json
import subprocess

from app.config import Settings

TRANSIENT_ERRNOS = {
    errno.ESTALE, errno.EIO, errno.ETIMEDOUT, errno.ENOTCONN, errno.EHOSTDOWN,
    errno.EHOSTUNREACH, errno.ENETDOWN, errno.ENETUNREACH,
}
_TRANSIENT_TEXT = (
    "input/output error", "stale file handle", "stale nfs file handle",
    "connection timed out", "transport endpoint is not connected", "host is down",
)


class ProbeError(Exception):
    """transient means the storage misbehaved, not the file."""

    def __init__(self, message: str, transient: bool = False):
        super().__init__(message)
        self.transient = transient


def is_transient(exc: OSError) -> bool:
    return exc.errno in TRANSIENT_ERRNOS


def _run(settings: Settings, args: list[str], path: str, timeout: float) -> dict:
    command = [
        settings.ffprobe_path, "-v", "error", "-print_format", "json", *args,
        "-i", f"file:{path}",
    ]
    try:
        done = subprocess.run(
            command, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL
        )
    except subprocess.TimeoutExpired:
        raise ProbeError(f"ffprobe timed out after {timeout:.0f} s", transient=True) from None
    except OSError as exc:
        raise ProbeError(f"could not run ffprobe: {exc}") from exc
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


def count_packets(settings: Settings, path: str) -> dict:
    """Reads the whole file: only for ambiguous files, at the lowest priority."""
    args = [
        "-count_packets", "-select_streams", "s",
        "-show_entries", "stream=index,nb_read_packets",
    ]
    return _run(settings, args, path, settings.count_packets_timeout_seconds)
