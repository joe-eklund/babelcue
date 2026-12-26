"""Give way to other programs that use the disks.

Linux counts how long programs wait for a disk, for the whole machine and on any file
system. While this program pauses, all of that waiting is someone else's. I/O priorities
would be simpler, but ZFS and network shares ignore them.
"""

import time
from collections.abc import Callable

SOURCE = "/proc/pressure/io"
WORK_SECONDS = 1.0  # between two looks
LOOK_SECONDS = 0.2
QUIET_SECONDS = 1.0  # after someone was busy, wait for this much quiet
LONGEST_PAUSE = 30.0  # on a disk that is always busy, still get somewhere
BUSY = 0.05  # share of the time that someone waited
BLIND_PAUSE = 3.0  # where Linux does not tell: rest three quarters of the time


def _waited() -> float | None:
    """Seconds since boot in which at least one program waited for a disk."""
    try:
        with open(SOURCE, encoding="ascii") as file:
            return int(file.readline().rsplit("total=", 1)[1]) / 1_000_000
    except (OSError, IndexError, ValueError):
        return None


def give_way(on_busy: Callable[[], None] = lambda: None) -> None:
    """Return at once if the disks are quiet, otherwise when they are. on_busy is called
    about every second while others wait for a disk."""
    end = time.monotonic() + LONGEST_PAUSE
    look = LOOK_SECONDS
    while True:
        before, start = _waited(), time.monotonic()
        if before is None:
            return time.sleep(BLIND_PAUSE)
        time.sleep(look)
        after, now = _waited(), time.monotonic()
        if after is None or after - before <= BUSY * (now - start):
            return None
        on_busy()
        if now >= end:
            return None
        look = QUIET_SECONDS
