import json
from collections.abc import Iterator
from datetime import datetime
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Value, on_clock
from collector.web import Answer, Web

URL = "https://www.sev.fo/api/realtimemap/now"
ZONE = ZoneInfo("Atlantic/Faroe")


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    yield web.get(URL)


def parse(answer: Answer) -> list[Value]:
    try:
        now = json.loads(answer.body)
        moment = on_clock(datetime.fromisoformat(now["tiden"]), ZONE)
        return [Value("FO", moment, float(now["SumSev_E"].replace(",", ".")))] if moment else []
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise FormatError(f"sev: {error!r}") from error


SEV = Adapter(fetch, parse)
