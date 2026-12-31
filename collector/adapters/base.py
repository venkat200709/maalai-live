from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from collector.web import Answer, Web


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


def days(first: date, last: date) -> Iterator[date]:
    while first <= last:
        yield first
        first += timedelta(days=1)
