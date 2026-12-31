import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

from collector.adapters.base import Adapter, FormatError, Request, Value, gather
from collector.web import Answer, Web

URL = "https://api.energidataservice.dk/dataset/ElectricityProdex5MinRealtime"
LONGEST = timedelta(days=36)
MADE = ("ProductionLt100MW", "ProductionGe100MW", "OffshoreWindPower", "OnshoreWindPower", "SolarPower")
BROUGHT = (
    "ExchangeGreatBelt",
    "ExchangeGermany",
    "ExchangeNetherlands",
    "ExchangeGreatBritain",
    "ExchangeNorway",
    "ExchangeSweden",
    "BornholmSE4",
)


def requests(since: datetime, now: datetime) -> Iterator[Request]:
    start = since
    while start < now:
        stop = min(start + LONGEST, now)
        yield (
            URL,
            {
                "start": f"{start:%Y-%m-%dT%H:%M}",
                "end": f"{stop:%Y-%m-%dT%H:%M}",
                "timezone": "utc",
                "sort": "Minutes5UTC",
            },
        )
        start = stop


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    return gather(web, requests(since, now))


def parse(answer: Answer) -> list[Value]:
    try:
        return [
            Value(
                row["PriceArea"],
                datetime.fromisoformat(row["Minutes5UTC"]).replace(tzinfo=UTC),
                round(sum(row[part] for part in MADE) + sum(row[part] or 0 for part in BROUGHT), 3),
            )
            for row in json.loads(answer.body)["records"]
            if all(row[part] is not None for part in MADE)
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise FormatError(f"energinet: {error!r}") from error


ENERGINET = Adapter(fetch, parse)
