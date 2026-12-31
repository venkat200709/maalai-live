import json
from collections.abc import Iterator
from datetime import UTC, datetime, time, timedelta
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Value, days, gather
from collector.web import Answer, Web

URL = "https://wl12.amm.org.gt/GraficaPW/graficaCombustible"
ZONE = ZoneInfo("America/Guatemala")
DAY = "%d/%m/%Y"


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    wanted = days(since.astimezone(ZONE).date(), now.astimezone(ZONE).date())
    return gather(web, [(URL, {"dt": f"{day:{DAY}}"}) for day in wanted])


def parse(answer: Answer) -> list[Value]:
    try:
        day = datetime.strptime(parse_qs(urlsplit(answer.url).query)["dt"][0], DAY).date()
        midnight = datetime.combine(day, time(), ZONE).astimezone(UTC)
        ends = {
            midnight + timedelta(hours=int(row["hora"])): float(row["potencia"])
            for row in json.loads(answer.body)
            if row["tipo"] == "DEM SNI"
        }
        return [
            Value("GT", end - timedelta(hours=1), megawatts)
            for end, megawatts in ends.items()
            if end <= answer.received_at
        ]
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise FormatError(f"amm: {error!r}") from error


AMM = Adapter(fetch, parse)
