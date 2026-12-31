import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone

from collector.adapters.base import Adapter, FormatError, Request, Value, days, gather
from collector.web import Answer, Web

BASE = "https://data.wa.aemo.com.au/public/market-data/wemde/operationalDemandWithdrawal"
NOW_URL = f"{BASE}/realTime/OperationalDemandAndWithdrawalEstimate.json"
MARKET_TIME = timezone(timedelta(hours=8))
SETTLED_AFTER = timedelta(days=3)
PUBLISHED_AT = range(2, 5)
STEP = 5


def day_file(day: datetime) -> Request:
    return f"{BASE}/dailyFiles/OperationalDemandAndWithdrawal_{day:%Y-%m-%d}.json", None


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    newest = now - SETTLED_AFTER
    past: list[Request] = []
    if now - since > timedelta(hours=3) or now.hour in PUBLISHED_AT:
        first = min(since, newest).astimezone(MARKET_TIME).date()
        last = (now - timedelta(days=1)).astimezone(MARKET_TIME).date()
        past = [day_file(datetime(day.year, day.month, day.day)) for day in days(first, last)]
    return gather(web, [(NOW_URL, None)], past)


def moment(stamp: str) -> datetime:
    measured = datetime.fromisoformat(stamp).astimezone(UTC)
    return measured.replace(minute=measured.minute // STEP * STEP, second=0, microsecond=0)


def parse(answer: Answer) -> list[Value]:
    try:
        content = json.loads(answer.body)["data"]["data"]
        if isinstance(content, dict):
            return [
                Value("WEM", moment(content["asAtTimeStamp"]), float(content["operationalDemandEstimate"]))
            ]
        return [
            Value("WEM", moment(row["dispatchInterval"]), float(row["operationalDemand"]))
            for row in content
            if row["operationalDemand"] is not None
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise FormatError(f"aemo_wa: {error!r}") from error


AEMO_WA = Adapter(fetch, parse)
