from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from collector.web import Answer, FetchError, MissingError, Web


class FormatError(Exception):
    pass


@dataclass(frozen=True)
class Value:
    key: str
    measured_at: datetime
    megawatts: float


@dataclass(frozen=True)
class Adapter:
    fetch: Callable[[Web, datetime, datetime], Iterator[Answer]]
    parse: Callable[[Answer], list[Value]]
    together: bool = False
    raw: Literal["every", "newest", "none"] = "every"


Request = tuple[str, dict[str, str] | None]


def days(first: date, last: date) -> Iterator[date]:
    while first <= last:
        yield first
        first += timedelta(days=1)


def on_clock(clock: datetime, zone: ZoneInfo) -> datetime | None:
    first, second = (clock.replace(tzinfo=zone, fold=fold) for fold in (0, 1))
    return first.astimezone(UTC) if first.utcoffset() == second.utcoffset() else None


def gather(web: Web, wanted: Iterable[Request], may_miss: Iterable[Request] = ()) -> Iterator[Answer]:
    faults = []
    for url, params in wanted:
        try:
            yield web.get(url, params)
        except FetchError as error:
            faults.append(str(error))
    for url, params in may_miss:
        try:
            yield web.get(url, params)
        except MissingError:
            continue
        except FetchError as error:
            faults.append(str(error))
    if faults:
        raise FetchError("; ".join(faults))
