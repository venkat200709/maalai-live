import re
from collections.abc import Iterator
from datetime import datetime
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Value, on_clock
from collector.web import Answer, Web

URL = "http://ets.aeso.ca/ets_web/ip/Market/Reports/CSDReportServlet"
ZONE = ZoneInfo("America/Edmonton")
UPDATED = re.compile(r"Last Update\s*:\s*([A-Z][a-z]{2} \d{1,2}, \d{4} \d{2}:\d{2})")
LOAD = re.compile(r"Alberta Internal Load \(AIL\)</TD>\s*<TD>\s*([\d,]+)\s*</TD>", re.IGNORECASE)


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    yield web.get(URL)


def parse(answer: Answer) -> list[Value]:
    page = answer.body.decode("utf-8", "replace")
    updated, load = UPDATED.search(page), LOAD.search(page)
    if updated is None or load is None:
        raise FormatError("aeso: the page holds no load or no time")
    moment = on_clock(datetime.strptime(updated[1], "%b %d, %Y %H:%M"), ZONE)
    return [Value("AB", moment, float(load[1].replace(",", "")))] if moment else []


AESO = Adapter(fetch, parse)
