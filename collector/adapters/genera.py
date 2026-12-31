import re
from collections.abc import Iterator
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Value
from collector.web import Answer, Web

URL = "https://operationdata.prepa.pr.gov/dataSource.js"
ZONE = ZoneInfo("America/Puerto_Rico")
WRITTEN = re.compile(r"dataFechaAcualizado = '([^']+)'")
TOTAL = re.compile(r"Desc: 'Total de Generación', value: ([\d.]+)")


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    yield web.get(URL)


def parse(answer: Answer) -> list[Value]:
    page = answer.body.decode("utf-8", "replace")
    written, total = WRITTEN.search(page), TOTAL.search(page)
    if not written or not total:
        raise FormatError("genera: the page has no time or no total")
    try:
        clock = datetime.strptime(written[1], "%m/%d/%Y %I:%M:%S %p").replace(tzinfo=ZONE)
    except ValueError as error:
        raise FormatError(f"genera: {error!r}") from error
    return [Value("PR", clock.astimezone(UTC), float(total[1]))]


GENERA = Adapter(fetch, parse)
