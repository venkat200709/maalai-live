import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone

from collector.adapters.base import Adapter, FormatError, Value
from collector.web import Answer, Web

URL = "https://service.taipower.com.tw/data/opendata/apply/file/d006020/001.json"
ZONE = timezone(timedelta(hours=8))
STAMP = re.compile(r"(\d{2,3})\.(\d{1,2})\.(\d{1,2})\D+(\d{1,2}):(\d{2})")
FIRST_YEAR = 1911
UNIT = 10


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    yield web.get(URL)


def parse(answer: Answer) -> list[Value]:
    try:
        merged = {key: value for part in json.loads(answer.body)["records"] for key, value in part.items()}
        stamp = STAMP.search(merged["publish_time"])
        if stamp is None:
            raise FormatError(f"taipower: the time is {merged['publish_time']!r}")
        year, month, day, hour, minute = map(int, stamp.groups())
        measured = datetime(year + FIRST_YEAR, month, day, tzinfo=ZONE) + timedelta(
            hours=hour, minutes=minute
        )
        return [Value("TW", measured.astimezone(UTC), float(merged["curr_load"].replace(",", "")) * UNIT)]
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise FormatError(f"taipower: {error!r}") from error


TAIPOWER = Adapter(fetch, parse)
