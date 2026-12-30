import json
from collections.abc import Iterator
from datetime import UTC, datetime

from collector.adapters.base import Adapter, FormatError, Value
from collector.web import Answer, Web

URL = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/eco2mix-national-tr/exports/json"


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    start = since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    yield web.get(
        URL,
        {
            "select": "date_heure,consommation,prevision_j1",
            "where": f"date_heure>='{start}' and consommation is not null",
            "order_by": "date_heure",
        },
    )


def parse(answer: Answer) -> list[Value]:
    try:
        return [
            Value("FR", datetime.fromisoformat(row["date_heure"]).astimezone(UTC), float(row["consommation"]))
            for row in json.loads(answer.body)
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise FormatError(f"eco2mix: {error!r}") from error


ECO2MIX = Adapter(fetch, parse)
