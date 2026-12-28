"""How fast a whole file is read, and how much of the time."""

from collections import deque
from dataclasses import dataclass, field

WINDOW_SECONDS = 30.0  # Reading comes in bursts, so a shorter time would jump around.


@dataclass(frozen=True)
class _Turn:
    """One burst of reading and the rest after it."""
    read: int
    working: float
    resting: float
    others: float | None  # share of the rest in which other programs waited for a disk


@dataclass
class Meter:
    size: int
    done: int = 0
    _turns: deque[_Turn] = field(default_factory=deque)

    def add(self, read: int, working: float, resting: float, others: float | None) -> None:
        self.done += read
        self._turns.append(_Turn(read, working, resting, others))
        while sum(t.working + t.resting for t in self._turns) - (
            self._turns[0].working + self._turns[0].resting
        ) >= WINDOW_SECONDS:
            self._turns.popleft()

    def report(self) -> dict:
        """per_second includes the rests. Values that are not known are None."""
        working = sum(t.working for t in self._turns)
        resting = sum(t.resting for t in self._turns)
        seen = [t for t in self._turns if t.others is not None and t.resting]
        watched = sum(t.resting for t in seen)
        total = working + resting
        return {
            "done": self.done, "size": self.size,
            "per_second": round(sum(t.read for t in self._turns) / total) if total else None,
            "reading": round(working / total, 3) if total else None,
            "others": round(sum(t.others * t.resting for t in seen) / watched, 3)
            if watched else None,
        }
