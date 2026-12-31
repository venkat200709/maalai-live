import json
from datetime import UTC, datetime

import pytest

from collector.adapters import ADAPTERS, amm, cnd, genera, sev
from collector.adapters.base import FormatError
from collector.config import load
from collector.web import Answer

SEEN = datetime(2026, 12, 31, 8, 30, tzinfo=UTC)
PRIVATE = {"npp", "amm", "cnd", "genera", "sev"}


def made_up(body: str, url: str = "https://example.org/x") -> Answer:
    return Answer(url, body.encode(), SEEN)


def test_sources_without_clear_terms_are_never_published() -> None:
    sources, _ = load()
    assert {key for key, source in sources.items() if not source.republish} == PRIVATE


def test_guatemala_numbers_an_hour_by_its_end() -> None:
    rows = [{"hora": str(hour), "potencia": 100.0 + hour, "tipo": "DEM SNI"} for hour in range(1, 25)]
    other = [{"hora": "1", "potencia": 5.0, "tipo": "AGUA"}]
    past = amm.parse(made_up(json.dumps(rows + other), f"{amm.URL}?dt=30%2F12%2F2026"))
    assert len(past) == 24
    assert past[0].measured_at == datetime(2026, 12, 30, 6, tzinfo=UTC)
    assert past[0].megawatts == 101
    today = amm.parse(made_up(json.dumps(rows), f"{amm.URL}?dt=31%2F12%2F2026"))
    assert [value.measured_at.hour for value in today] == [6, 7]


def test_panama_counts_months_from_zero() -> None:
    def point(minute: str) -> dict[str, object]:
        return {
            "value": ["11", "12", "13"],
            "time": {"y": "2026", "m": "11", "d": "31", "h": "2", "mi": minute},
        }

    trend = {
        "names": ["Generación", "Demanda Real", "Demanda Pronosticada"],
        "series": [point("34"), point("35")],
    }
    [value] = cnd.parse(made_up(json.dumps({"trend": trend})))
    assert value.measured_at == datetime(2026, 12, 31, 7, 35, tzinfo=UTC)
    assert value.megawatts == 12


def test_puerto_rico_gives_one_total_with_its_time() -> None:
    page = (
        "const dataFechaAcualizado = '12/31/2026 3:06:51 AM';\n"
        "const dataMetrics = [\n\t{Index: '0', Desc: 'Total de Generación', value: 1234},\n];"
    )
    [value] = genera.parse(made_up(page))
    assert value.measured_at == datetime(2026, 12, 31, 7, 6, 51, tzinfo=UTC)
    assert value.megawatts == 1234


@pytest.mark.parametrize("total", ["12.34", "12,34"])
def test_the_faroe_islands_write_decimals_in_two_ways(total: str) -> None:
    [value] = sev.parse(made_up(json.dumps({"tiden": "2026-07-01 07:34", "SumSev_E": total})))
    assert value.measured_at == datetime(2026, 7, 1, 6, 34, tzinfo=UTC)
    assert value.megawatts == 12.34


@pytest.mark.parametrize("source", sorted(PRIVATE - {"npp"}))
def test_an_empty_page_is_reported(source: str) -> None:
    with pytest.raises(FormatError):
        ADAPTERS[source].parse(made_up("{}"))
