import json
from collections.abc import Iterator
from datetime import datetime, timedelta

from collector.adapters.base import Adapter, FormatError, Value
from collector.web import Answer, Web

URL = "https://data.elexon.co.uk/bmrs/api/v1/demand/outturn"
LONGEST = timedelta(days=27)


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    start, end = since.date(), (now + timedelta(hours=1)).date()
    while start <= end:
        stop = min(start + LONGEST, end)
        yield web.get(
            URL,
            {"settlementDateFrom": start.isoformat(), "settlementDateTo": stop.isoformat(), "format": "json"},
        )
        start = stop + timedelta(days=1)


def parse(answer: Answer) -> list[Value]:
    try:
        return [
            Value("GB", datetime.fromisoformat(row["startTime"]), float(row["initialDemandOutturn"]))
            for row in json.loads(answer.body)["data"]
            if row["initialDemandOutturn"] is not None
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise FormatError(f"elexon: {error!r}") from error


ELEXON = Adapter(fetch, parse)
