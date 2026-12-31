import json
import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from functools import cache
from typing import Any
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Request, Value, gather
from collector.config import load
from collector.web import Answer, Web

BASE = "https://www.energy-charts.info/charts/power/data"
ZONE = ZoneInfo("Europe/Berlin")
PLACE = re.compile(r"/power/data/([a-z]{2})/week_")
LATE = timedelta(hours=36)
WEEK = timedelta(days=7)


@cache
def countries() -> tuple[str, ...]:
    return tuple(sorted(grid.key for grid in load()[1].values() if grid.source == "energy_charts"))


def files(monday: date) -> list[Request]:
    year, week, _ = monday.isocalendar()
    return [(f"{BASE}/{country}/week_{year}_{week:02}.json", None) for country in countries()]


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    first, today = (since - LATE).astimezone(ZONE).date(), now.astimezone(ZONE).date()
    monday = first - timedelta(days=first.weekday())
    settled: list[Request] = []
    while monday + WEEK <= today:
        settled += files(monday)
        monday += WEEK
    just_begun = today - monday < timedelta(days=1)
    current = files(monday)
    return gather(web, settled + ([] if just_begun else current), current if just_begun else [])


def is_load(series: dict[str, Any]) -> bool:
    names = series["name"] if isinstance(series["name"], list) else [series["name"]]
    return series.get("id") == "load" or names[0].get("en") == "Load"


def parse(answer: Answer) -> list[Value]:
    try:
        place = PLACE.search(answer.url)
        series = json.loads(answer.body)
        stamps = next(item["xAxisValues"] for item in series if "xAxisValues" in item)
        load_series = next(item["data"] for item in series if is_load(item))
        if place is None:
            raise FormatError(f"energy_charts: no country in {answer.url}")
        return [
            Value(place[1], datetime.fromtimestamp(stamp / 1000, UTC), float(megawatts))
            for stamp, megawatts in zip(stamps, load_series, strict=False)
            if megawatts is not None
        ]
    except StopIteration as error:
        raise FormatError(f"energy_charts: no load in {answer.url}") from error
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as error:
        raise FormatError(f"energy_charts: {error!r}") from error


ENERGY_CHARTS = Adapter(fetch, parse, together=True, raw="newest")
