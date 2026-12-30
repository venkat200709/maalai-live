import json
from collections.abc import Iterator
from datetime import datetime, timedelta

from collector.adapters.base import Adapter, FormatError, Value
from collector.web import Answer, Web

URL = "https://apicarga.ons.org.br/prd/cargaverificada"
AREAS = ("SECO", "S", "NE", "N")
LONGEST = timedelta(days=29)


def fetch(web: Web, since: datetime, now: datetime) -> Iterator[Answer]:
    for area in AREAS:
        start = since.date()
        while start <= now.date():
            stop = min(start + LONGEST, now.date())
            yield web.get(
                URL, {"dat_inicio": start.isoformat(), "dat_fim": stop.isoformat(), "cod_areacarga": area}
            )
            start = stop + timedelta(days=1)


def parse(answer: Answer) -> list[Value]:
    try:
        return [
            Value(
                row["cod_areacarga"],
                datetime.fromisoformat(row["din_referenciautc"]) - timedelta(minutes=30),
                float(row["val_cargaglobal"]),
            )
            for row in json.loads(answer.body)
            if row["val_cargaglobal"] and row["din_referenciautc"] <= row["din_atualizacao"]
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise FormatError(f"ons: {error!r}") from error


ONS = Adapter(fetch, parse)
