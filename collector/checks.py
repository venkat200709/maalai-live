from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from collector.config import Grid

SPIKE = 0.25
FLOOR = 0.05
NEAR = 3
EARLY = timedelta(minutes=15)


@dataclass(frozen=True)
class Checked:
    measured_at: datetime
    megawatts: float
    flag: str


def impossible(grid: Grid, measured_at: datetime, megawatts: float, received_at: datetime) -> str | None:
    low, high = grid.plausible_mw
    if measured_at > received_at + EARLY:
        return "from the future"
    if not low <= megawatts <= high:
        return "outside the possible range"
    return None


def far(grid: Grid, left: float, right: float) -> bool:
    return abs(left - right) > max(SPIKE * max(abs(left), abs(right)), FLOOR * grid.plausible_mw[1])


def check(
    grid: Grid, rows: Iterable[tuple[datetime, float, datetime]], interval: timedelta
) -> Sequence[Checked]:
    ordered = sorted(rows)
    flags = [impossible(grid, measured, mw, received) for measured, mw, received in ordered]
    sound = [index for index, flag in enumerate(flags) if flag is None]
    reach = interval * NEAR
    for before, here, after in zip(sound, sound[1:], sound[2:], strict=False):
        (t0, mw0, _), (t1, mw1, _), (t2, mw2, _) = ordered[before], ordered[here], ordered[after]
        close = t1 - t0 <= reach and t2 - t1 <= reach
        if close and far(grid, mw1, mw0) and far(grid, mw1, mw2) and not far(grid, mw0, mw2):
            flags[here] = "jumps away and back"
    return [Checked(row[0], row[1], flag or "ok") for row, flag in zip(ordered, flags, strict=True)]
