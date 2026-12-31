import json
import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Request, Value, gather
from collector.web import Answer, Web

BASE = "https://www.smard.de/app/chart_data/410"
ZONE = ZoneInfo("Europe/Berlin")
PLACE = re.compile(r"/410/([A-Z]{2})/")
COUNTRIES = ("AT", "DE", "LU")
QUARTERS = 4
LATE = timedelta(hours=36)
WEEK = timedelta(days=7)


def files(monday: date) -> list[Request]:
    begins = int(datetime.combine(monday, time(), ZONE).timestamp() * 1000)
    return [(f"{BASE}/{place}/410_{place}_quarterhour_{begins}.json", None) for place in COUNTRIES]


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


def parse(answer: Answer) -> list[Value]:
    try:
        place = PLACE.search(answer.url)
        series = json.loads(answer.body)["series"]
        if place is None:
            raise FormatError(f"smard: no country in {answer.url}")
        return [
            Value(place[1], datetime.fromtimestamp(stamp / 1000, UTC), round(energy * QUARTERS, 3))
            for stamp, energy in series
            if energy is not None
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise FormatError(f"smard: {error!r}") from error


SMARD = Adapter(fetch, parse, together=True, raw="newest")
