"""Leave the disks to other programs, in proportion to how much they use them.

After each second of reading, this rests and watches how often any program waits for a
disk. Linux counts those for the whole machine and on any file system. As this program
reads nothing meanwhile, all of that waiting is someone else's. I/O priorities would be
simpler, but ZFS and network shares ignore them.

  others wait     rest after each second of reading
  never           0.2 s
  10% of the time 0.3 s
  50%             1.2 s
  95%             19 s
  always          30 s
"""

import time
from collections.abc import Callable

SOURCE = "/proc/stat"
WORK_SECONDS = 1.0  # between two rests
LOOK_SECONDS = 0.2  # the shortest rest, long enough to see others
STEP_SECONDS = 0.02
NOTICE_SECONDS = 1.0  # a rest this long is worth telling the user about
LONGEST_REST = 30.0  # on a disk that is always busy, still get somewhere
BLIND_REST = 3.0  # where Linux does not tell: rest three quarters of the time


def _someone_waits() -> bool | None:
    try:
        with open(SOURCE, encoding="ascii") as file:
            return next(int(line.split()[1]) > 0 for line in file
                        if line.startswith("procs_blocked"))
    except (OSError, StopIteration, IndexError, ValueError):
        return None


def give_way(on_busy: Callable[[], None] = lambda: None) -> float | None:
    """Rest until the disks were quiet for long enough. The more others use them, the more
    quiet it takes, and the longer it takes to add up. on_busy is called during long rests.
    Returns the share of the rest in which others waited, if Linux tells."""
    start, looks, busy = time.monotonic(), 0, 0
    while True:
        waits = _someone_waits()
        if waits is None:
            time.sleep(BLIND_REST)
            return None
        time.sleep(STEP_SECONDS)
        looks += 1
        busy += waits
        share, rested = busy / looks, time.monotonic() - start
        if rested * (1 - share) >= LOOK_SECONDS + (WORK_SECONDS - LOOK_SECONDS) * share:
            return share
        if rested >= NOTICE_SECONDS:
            on_busy()
        if rested >= LONGEST_REST:
            return share
