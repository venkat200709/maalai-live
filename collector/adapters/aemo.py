import csv
import io
import re
import time
import zipfile
import zlib
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone

from collector.adapters.base import Adapter, FormatError, Value
from collector.web import MAX_BYTES, Answer, Web

HOST = "https://www.nemweb.com.au"
CURRENT = f"{HOST}/REPORTS/CURRENT/Operational_Demand/ACTUAL_HH/"
ARCHIVE = f"{HOST}/REPORTS/ARCHIVE/Operational_Demand/ACTUAL_HH/"
MARKET_TIME = timezone(timedelta(hours=10))
HALF_HOUR = timedelta(minutes=30)
PAUSE = 0.5
MOST = 96
LINK = re.compile(
    r'HREF="(/Reports/[A-Za-z_/]*/PUBLIC_ACTUAL_OPERATIONAL_DEMAND_HH_(\d{8,12})(?:_\d+)?\.zip)"'
)


def links(body: bytes) -> list[tuple[datetime, str]]:
    found = []
    for path, stamp in LINK.findall(body.decode("utf-8", "replace")):
        pattern = "%Y%m%d%H%M" if len(stamp) == 12 else "%Y%m%d"
        found.append((datetime.strptime(stamp, pattern).replace(tzinfo=MARKET_TIME), HOST + path))
    return sorted(found)


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    covered = since
    if now - since > timedelta(days=7):
        for week, url in links(web.get(ARCHIVE).body):
            if week + timedelta(days=7) > since:
                yield web.get(url)
                covered = max(covered, week + timedelta(days=7))
    listing = links(web.get(CURRENT).body)
    if not listing:
        raise FormatError("aemo: the folder lists no files")
    for url in [url for ends, url in listing if ends >= covered][:MOST]:
        yield web.get(url)
        time.sleep(PAUSE)


def unpacked(body: bytes, left: list[int]) -> Iterator[tuple[str, bytes]]:
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        for entry in archive.infolist():
            left[0] -= entry.file_size
            if left[0] < 0:
                raise FormatError("aemo: the archive unpacks to too much")
            yield entry.filename.lower(), archive.read(entry)


def tables(body: bytes) -> Iterator[str]:
    left = [MAX_BYTES]
    for name, content in unpacked(body, left):
        inner = unpacked(content, left) if name.endswith(".zip") else [(name, content)]
        for _, table in inner:
            yield table.decode("utf-8")


def parse(answer: Answer) -> list[Value]:
    values = []
    try:
        for table in tables(answer.body):
            header: list[str] = []
            for row in csv.reader(io.StringIO(table)):
                if row[0] == "I":
                    header = row
                elif row[0] == "D":
                    record = dict(zip(header, row, strict=False))
                    ends = datetime.strptime(record["INTERVAL_DATETIME"], "%Y/%m/%d %H:%M:%S")
                    measured = ends.replace(tzinfo=MARKET_TIME).astimezone(UTC) - HALF_HOUR
                    values.append(Value(record["REGIONID"], measured, float(record["OPERATIONAL_DEMAND"])))
    except (KeyError, IndexError, ValueError, zipfile.BadZipFile, zlib.error) as error:
        raise FormatError(f"aemo: {error!r}") from error
    return values


AEMO = Adapter(fetch, parse, together=True)
