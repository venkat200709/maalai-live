import csv
import io
import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Value, days
from collector.web import Answer, Web

BASE = "https://www.caiso.com/outlook"
ZONE = ZoneInfo("America/Los_Angeles")


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    today = now.astimezone(ZONE).date()
    for day in days(since.astimezone(ZONE).date(), today - timedelta(days=1)):
        yield web.get(f"{BASE}/history/{day:%Y%m%d}/demand.csv")
    yield web.get(f"{BASE}/current/demand.csv")


def day_of(answer: Answer) -> date:
    dated = re.search(r"/history/(\d{8})/", answer.url)
    if dated:
        return datetime.strptime(dated[1], "%Y%m%d").date()
    if answer.last_modified is None:
        raise FormatError("caiso: the current file carries no date")
    return (answer.last_modified.astimezone(ZONE) - timedelta(minutes=5)).date()


def on_clock(day: date, clock: str) -> datetime | None:
    hour, minute = clock.split(":")
    local = datetime.combine(day, time(int(hour), int(minute)), ZONE)
    if local.utcoffset() != local.replace(fold=1).utcoffset():
        return None
    return local.astimezone(UTC)


def parse(answer: Answer) -> list[Value]:
    day = day_of(answer)
    rows = csv.DictReader(io.StringIO(answer.body.decode("utf-8-sig", "replace")))
    if not {"Time", "Current demand"} <= set(rows.fieldnames or []):
        raise FormatError(f"caiso: columns are {rows.fieldnames}")
    values, last = [], ""
    for row in rows:
        clock, demand = row["Time"], row["Current demand"]
        if clock < last:
            break
        last = clock
        try:
            measured = on_clock(day, clock) if demand else None
            if measured:
                values.append(Value("CAISO", measured, float(demand)))
        except ValueError as error:
            raise FormatError(f"caiso: {error!r}") from error
    return values


CAISO = Adapter(fetch, parse)
