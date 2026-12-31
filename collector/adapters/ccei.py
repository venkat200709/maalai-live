import csv
import io
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Value, gather, on_clock
from collector.web import Answer, Web

URL = "https://api.statcan.gc.ca/hfed-dehf/sdmx/rest/data/CCEI,DF_HFED_{},1.0/N...{}"
OFTEN = {"NB": "DEMAND", "NS": "LOAD", "PE": "ON_ISL_LOAD", "NL": "DEMAND"}
HOURLY = {"YK": "TOTAL"}
RIGHT_ONLY_ON_LOCAL_CLOCK = {"NL": ZoneInfo("America/St_Johns"), "PE": ZoneInfo("America/Halifax")}
CLOCK_ERROR = timedelta(hours=1)


def asking(flows: dict[str, str]) -> Callable[[Web, datetime, datetime], Iterator[Answer]]:
    def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
        params = {
            "startPeriod": f"{since - CLOCK_ERROR:%Y-%m-%dT%H:%M:%S}",
            "dimensionAtObservation": "AllDimensions",
            "format": "csv",
        }
        return gather(web, [], [(URL.format(area, flow), params) for area, flow in flows.items()])

    return fetch


def parse(answer: Answer) -> list[Value]:
    values = []
    try:
        for row in csv.DictReader(io.StringIO(answer.body.decode("utf-8-sig"))):
            area = row["REF_AREA"].removeprefix("CA_")
            zone = RIGHT_ONLY_ON_LOCAL_CLOCK.get(area)
            clock = datetime.fromisoformat(row["DATETIME_LOCAL" if zone else "TIME_PERIOD"][:19])
            moment = on_clock(clock, zone) if zone else clock.replace(tzinfo=UTC)
            if row["OBS_VALUE"] and moment:
                values.append(Value(area, moment, float(row["OBS_VALUE"])))
    except (KeyError, TypeError, ValueError) as error:
        raise FormatError(f"ccei: {error!r}") from error
    return values


CCEI = Adapter(asking(OFTEN), parse, together=True)
CCEI_HOURLY = Adapter(asking(HOURLY), parse)
