import xml.etree.ElementTree as ET
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone

from collector.adapters.base import Adapter, FormatError, Request, Value, gather
from collector.web import Answer, Web

BASE = "https://reports-public.ieso.ca/public/RealtimeTotals/PUB_RealtimeTotals"
SPACE = "{http://www.ieso.ca/schema}"
MARKET_TIME = timezone(timedelta(hours=-5))
HOUR = timedelta(hours=1)
FARTHEST = timedelta(days=7)
STEP = timedelta(minutes=5)


def hourly(begins: datetime) -> Request:
    local = begins.astimezone(MARKET_TIME)
    return f"{BASE}_{local:%Y%m%d}{local.hour + 1:02}.xml", None


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    current = now.replace(minute=0, second=0, microsecond=0)
    begins = max(since, now - FARTHEST).replace(minute=0, second=0, microsecond=0)
    past = []
    while begins < current - HOUR:
        past.append(hourly(begins))
        begins += HOUR
    return gather(web, past, [hourly(current - HOUR), hourly(current)])


def text(parent: ET.Element, name: str) -> str:
    found = parent.findtext(f"{SPACE}{name}")
    if found is None:
        raise FormatError(f"ieso: no {name}")
    return found


def parse(answer: Answer) -> list[Value]:
    try:
        root = ET.fromstring(answer.body)
        body = root.find(f"{SPACE}DocBody")
        if body is None:
            raise FormatError("ieso: no body")
        day = datetime.fromisoformat(text(body, "DeliveryDate")).replace(tzinfo=MARKET_TIME)
        begins = day + HOUR * (int(text(body, "DeliveryHour")) - 1)
        return [
            Value(
                "ON",
                (begins + STEP * (int(text(part, "Interval")) - 1)).astimezone(UTC),
                float(text(quantity, "EnergyMW")),
            )
            for part in body.iter(f"{SPACE}IntervalEnergy")
            for quantity in part.iter(f"{SPACE}MQ")
            if text(quantity, "MarketQuantity").upper() == "ONTARIO DEMAND"
        ]
    except (ET.ParseError, ValueError) as error:
        raise FormatError(f"ieso: {error!r}") from error


IESO = Adapter(fetch, parse, raw="newest")
