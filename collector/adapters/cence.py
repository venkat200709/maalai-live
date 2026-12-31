import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Value, gather
from collector.web import Answer, Web

HOST = "https://apps.grupoice.com/CenceWeb/data/sen/json"
ZONE = ZoneInfo("America/Costa_Rica")
REVISED = timedelta(days=3)


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    today = now.astimezone(ZONE).date()
    first = min(since, now - REVISED).astimezone(ZONE).date()
    live = [
        (f"{HOST}/OperacionTiempoReal", {"fecha": f"{day:%Y%m%d} 23:59:59"})
        for day in (today - timedelta(days=1), today)
    ]
    settled = (
        f"{HOST}/DemandaMW",
        {"intervalo": "15", "inicio": f"{first:%Y%m%d}", "fin": f"{today:%Y%m%d}"},
    )
    return gather(web, [*live, settled])


def parse(answer: Answer) -> list[Value]:
    try:
        found = json.loads(answer.body)
        clock, demand = {"OperacionTiempoReal": ("fecha", "demanda"), "DemandaMW": ("fechaHora", "MW")}[
            found["nombreConsulta"]
        ]
        return [
            Value(
                "CR",
                datetime.fromisoformat(row[clock]).replace(tzinfo=ZONE).astimezone(UTC),
                float(row[demand]),
            )
            for row in found["data"]
            if row[demand]
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise FormatError(f"cence: {error!r}") from error


CENCE = Adapter(fetch, parse, raw="newest")
