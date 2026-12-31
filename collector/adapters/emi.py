import csv
import io
from collections import defaultdict
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from collector.adapters.base import Adapter, FormatError, Request, Value, days, gather
from collector.web import Answer, Web

BASE = "https://www.emi.ea.govt.nz/Wholesale/Datasets/DispatchAndPricing/NodalPricesAndVolumes"
ZONE = ZoneInfo("Pacific/Auckland")
HELD = timedelta(hours=3)
ISLANDS = {"North Island", "South Island"}


def day_file(day: date) -> Request:
    return f"{BASE}/{day.year}/{day:%Y%m%d}_DispatchNodalPricesAndVolumes.csv", None


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    today = now.astimezone(ZONE).date()
    first = min((since + HELD).astimezone(ZONE).date(), today)
    wanted = [day_file(day) for day in days(first, today)]
    return gather(web, wanted[:-2], wanted[-2:])


def parse(answer: Answer) -> list[Value]:
    runs: dict[tuple[str, str], dict[str, float]] = defaultdict(lambda: defaultdict(float))
    try:
        for row in csv.DictReader(io.StringIO(answer.body.decode("utf-8-sig"))):
            load = float(row["LoadMegawatts"])
            if row["Island"] not in ISLANDS:
                if load:
                    raise FormatError(f"emi: load on an unknown island {row['Island']!r}")
                continue
            runs[row["Island"], row["IntervalDateTime"]][row["RunDateTime"]] += load
        return [
            Value(island, datetime.fromisoformat(stamp).astimezone(UTC), round(totals[max(totals)], 3))
            for (island, stamp), totals in runs.items()
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise FormatError(f"emi: {error!r}") from error


EMI = Adapter(fetch, parse, together=True, raw="none")
