import json
from collections.abc import Iterator
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Value
from collector.web import Answer, Web

URL = "https://sitr.cnd.com.pa/m/pub/data/sin.json"
ZONE = ZoneInfo("America/Panama")
STEP = 5
PARTS = ("y", "m", "d", "h", "mi")


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    yield web.get(URL)


def parse(answer: Answer) -> list[Value]:
    values = []
    try:
        trend = json.loads(answer.body)["trend"]
        place = trend["names"].index("Demanda Real")
        for point in trend["series"]:
            year, month_from_zero, day, hour, minute = (int(point["time"][part]) for part in PARTS)
            moment = datetime(year, month_from_zero + 1, day, hour, minute, tzinfo=ZONE).astimezone(UTC)
            if moment.minute % STEP == 0:
                values.append(Value("PA", moment, float(point["value"][place])))
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as error:
        raise FormatError(f"cnd: {error!r}") from error
    return values


CND = Adapter(fetch, parse, raw="newest")
