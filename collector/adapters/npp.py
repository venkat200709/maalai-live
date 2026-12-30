import json
from collections.abc import Iterator
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Value, days
from collector.web import Answer, Web

URL = "https://npp.gov.in/dashBoard/demandmet1chartdata"
ZONE = ZoneInfo("Asia/Kolkata")


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    for day in days(since.astimezone(ZONE).date(), now.astimezone(ZONE).date()):
        yield web.get(URL, {"date": day.isoformat()})


def parse(answer: Answer) -> list[Value]:
    try:
        return [
            Value("IN", datetime.fromtimestamp(row["updated_on"] / 1000, UTC), float(row["value_of_data"]))
            for row in json.loads(answer.body)
            if row["name_of_data"] == "DEMAND MET" and row["value_of_data"] is not None
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise FormatError(f"npp: {error!r}") from error


NPP = Adapter(fetch, parse)
