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
CLOCK = re.compile(r"\d{2}:\d{2}")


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
    written = answer.last_modified.astimezone(ZONE)
    filled = max((row["Time"] for row in day_rows(answer) if row["Current demand"]), default="")
    whole_day_before = filled > f"{written:%H:%M}"
    return written.date() - timedelta(days=whole_day_before)


def day_rows(answer: Answer) -> list[dict[str, str]]:
    rows = csv.DictReader(io.StringIO(answer.body.decode("utf-8-sig", "replace")))
    if not {"Time", "Current demand"} <= set(rows.fieldnames or []):
        raise FormatError(f"caiso: columns are {rows.fieldnames}")
    found: list[dict[str, str]] = []
    for row in rows:
        if not CLOCK.fullmatch(row["Time"] or ""):
            raise FormatError(f"caiso: a time is {row['Time']!r}")
        if found and row["Time"] < found[-1]["Time"]:
            break
        found.append(row)
    return found


def on_clock(day: date, clock: str) -> datetime | None:
    hour, minute = clock.split(":")
    local = datetime.combine(day, time(int(hour), int(minute)), ZONE)
    if local.utcoffset() != local.replace(fold=1).utcoffset():
        return None
    return local.astimezone(UTC)


def parse(answer: Answer) -> list[Value]:
    day = day_of(answer)
    values = []
    for row in day_rows(answer):
        clock, demand = row["Time"], row["Current demand"]
        try:
            measured = on_clock(day, clock) if demand else None
            if measured:
                values.append(Value("CAISO", measured, float(demand)))
        except ValueError as error:
            raise FormatError(f"caiso: {error!r}") from error
    return values


CAISO = Adapter(fetch, parse)
