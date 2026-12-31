import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

from collector.adapters.base import Adapter, FormatError, Request, Value, gather
from collector.web import Answer, Web

DATASETS = {
    "corse": "production-delectricite-par-filiere-en-temps-reel",
    "guadeloupe": "mix-temps-reel-guadeloupe",
    "guyane": "production-d-electricite-par-filiere-en-temps-reel-guyane",
    "martinique": "production-delectricite-par-filiere-en-temps-reel-martinique",
    "reunion": "prod-electricite-temps-reel-974",
}
PLACE = re.compile(r"//opendata-([a-z]+)\.edf\.fr/")
STEP = timedelta(minutes=5)
MOST = 2000


def request(island: str, count: int) -> Request:
    url = f"https://opendata-{island}.edf.fr/data-fair/api/v1/datasets/{DATASETS[island]}/lines"
    return url, {"size": str(count), "sort": "-date", "select": "date,total"}


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    count = min(int((now - since) / STEP) + 1, MOST)
    return gather(web, [request(island, count) for island in DATASETS])


def parse(answer: Answer) -> list[Value]:
    try:
        place = PLACE.search(answer.url)
        rows = json.loads(answer.body)["results"]
        if place is None:
            raise FormatError(f"edf: no island in {answer.url}")
        return [
            Value(place[1], datetime.fromisoformat(row["date"]).astimezone(UTC), round(row["total"], 3))
            for row in rows
            if row.get("total") is not None
        ]
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise FormatError(f"edf: {error!r}") from error


EDF = Adapter(fetch, parse)
