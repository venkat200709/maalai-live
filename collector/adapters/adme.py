import io
import re
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone

from collector.adapters.base import Adapter, FormatError, Value
from collector.web import MAX_BYTES, Answer, Web

HOST = "https://pronos.adme.com.uy"
LINK = re.compile(r"/cache/gpf_\d+_\d+_horario\.ods")
ZONE = timezone(timedelta(hours=-3))
TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    link = LINK.search(web.get(f"{HOST}/gpf.php").body.decode("utf-8", "replace"))
    if link is None:
        raise FormatError("adme: the page links no hourly file")
    yield web.get(HOST + link[0])


def cells(row: ET.Element) -> list[ET.Element]:
    return row.findall(f"{TABLE}table-cell")


def parse(answer: Answer) -> list[Value]:
    try:
        with zipfile.ZipFile(io.BytesIO(answer.body)) as archive:
            if archive.getinfo("content.xml").file_size > MAX_BYTES:
                raise FormatError("adme: the file unpacks to too much")
            root = ET.fromstring(archive.read("content.xml"))
        sheet = next(root.iter(f"{TABLE}table"))
        rows = [cells(row) for row in sheet.iter(f"{TABLE}table-row")]
        titles = next(row for row in rows if row and "".join(row[0].itertext()).strip() == "Fecha")
        place = ["".join(cell.itertext()).strip() for cell in titles].index("Demanda")
        return [
            Value(
                "UY",
                datetime.fromisoformat(row[0].attrib[f"{OFFICE}date-value"])
                .replace(tzinfo=ZONE)
                .astimezone(UTC),
                float(row[place].attrib[f"{OFFICE}value"]),
            )
            for row in rows
            if row and f"{OFFICE}date-value" in row[0].attrib and f"{OFFICE}value" in row[place].attrib
        ]
    except StopIteration as error:
        raise FormatError("adme: the sheet has no table with a date column") from error
    except (KeyError, IndexError, ValueError, ET.ParseError, zipfile.BadZipFile) as error:
        raise FormatError(f"adme: {error!r}") from error


ADME = Adapter(fetch, parse)
