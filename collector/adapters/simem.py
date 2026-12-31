import json
from collections import defaultdict
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Request, Value, gather
from collector.web import Answer, Web

URL = "https://www.simem.co/backend-files/api/PublicData"
DATASET = "14fabb"
ZONE = ZoneInfo("America/Bogota")
LONGEST = timedelta(days=9)
LATE = timedelta(days=8)
HOURLY_DEMAND = ("DdaReal", "kWh", "PT1H")
RUNS = ("TX1", "TX2", "TXR", "TXF")


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    start, today = min(since, now - LATE).astimezone(ZONE).date(), now.astimezone(ZONE).date()
    wanted: list[Request] = []
    while start <= today:
        stop = min(start + LONGEST, today)
        wanted.append((URL, {"startDate": f"{start}", "endDate": f"{stop}", "datasetId": DATASET}))
        start = stop + timedelta(days=1)
    return gather(web, wanted)


def parse(answer: Answer) -> list[Value]:
    hours: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    try:
        for row in json.loads(answer.body)["result"]["records"]:
            if (row["CodigoVariable"], row["UnidadMedida"], row["CodigoDuracion"]) != HOURLY_DEMAND:
                raise FormatError(f"simem: an unknown kind of record {row}")
            hours[row["FechaHora"]][RUNS.index(row["Version"])] += float(row["Valor"])
        return [
            Value(
                "CO",
                datetime.fromisoformat(stamp).replace(tzinfo=ZONE).astimezone(UTC),
                round(runs[max(runs)] / 1000, 3),
            )
            for stamp, runs in hours.items()
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise FormatError(f"simem: {error!r}") from error


SIMEM = Adapter(fetch, parse, raw="none")
