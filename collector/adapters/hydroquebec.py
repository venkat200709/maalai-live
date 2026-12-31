import json
from collections.abc import Iterator
from datetime import datetime
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Value, on_clock
from collector.web import Answer, Web

URL = "https://www.hydroquebec.com/data/documents-donnees/donnees-ouvertes/json/demande.json"
ZONE = ZoneInfo("America/Toronto")


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    yield web.get(URL)


def parse(answer: Answer) -> list[Value]:
    try:
        return [
            Value("QC", moment, float(row["valeurs"]["demandeTotal"]))
            for row in json.loads(answer.body)["details"]
            if row["valeurs"].get("demandeTotal")
            and (moment := on_clock(datetime.fromisoformat(row["date"]), ZONE))
        ]
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise FormatError(f"hydroquebec: {error!r}") from error


HYDROQUEBEC = Adapter(fetch, parse)
