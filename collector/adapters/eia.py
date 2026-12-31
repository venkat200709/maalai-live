import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from functools import cache

from collector.adapters.base import Adapter, FormatError, Request, Value, gather
from collector.config import load
from collector.web import Answer, Web

URL = "https://www.eia.gov/electricity/930-api/region_data/series_data"
LONGEST = timedelta(days=5)
HOUR = timedelta(hours=1)


@cache
def operators() -> tuple[str, ...]:
    return tuple(sorted(grid.key for grid in load()[1].values() if grid.source == "eia"))


def requests(since: datetime, now: datetime) -> Iterator[Request]:
    start = since
    while start < now:
        stop = min(start + LONGEST, now)
        asked = {f"respondent[{place}]": key for place, key in enumerate(operators())}
        yield (
            URL,
            {
                "type[0]": "D",
                **asked,
                "start": f"{start:%m%d%Y %H}:00:00",
                "end": f"{stop:%m%d%Y %H}:00:00",
                "frequency": "hourly",
                "timezone": "UTC",
                "limit": "10000",
                "offset": "0",
            },
        )
        start = stop


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    return gather(web, requests(since, now))


def parse(answer: Answer) -> list[Value]:
    try:
        return [
            Value(
                series["RESPONDENT_ID"],
                datetime.strptime(stamp, "%m/%d/%Y %H:%M:%S").replace(tzinfo=UTC) - HOUR,
                float(megawatts),
            )
            for part in json.loads(answer.body)
            for series in part["data"]
            if series["TYPE_ID"] == "D"
            for stamp, megawatts in zip(series["VALUES"]["DATES"], series["VALUES"]["DATA"], strict=True)
            if megawatts is not None
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise FormatError(f"eia: {error!r}") from error


EIA = Adapter(fetch, parse)
