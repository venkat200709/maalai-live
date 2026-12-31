import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from collector.adapters import aemo_wa, ccei, cence, eia, emi, energy_charts, ieso, simem, smard
from collector.adapters.base import Adapter, FormatError, gather, on_clock
from collector.config import load
from collector.export import series
from collector.run import collect
from collector.store import Store
from collector.web import Answer, FetchError, Web

SAMPLES = Path(__file__).parent.parent / "samples"
SOURCES, GRIDS = load()
THURSDAY = datetime(2026, 12, 31, 7, 10, tzinfo=UTC)


def asked(adapter: Adapter, since: datetime, now: datetime, missing: str = "") -> list[str]:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(404 if missing and missing in str(request.url) else 200)

    list(adapter.fetch(Web(httpx.Client(transport=httpx.MockTransport(handler))), since, now))
    return seen


def answering(name: str) -> Web:
    body = (SAMPLES / name).read_bytes()
    return Web(httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=body))))


def test_one_silent_address_does_not_cost_the_others() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403 if "b" in request.url.path else 200)

    web = Web(httpx.Client(transport=httpx.MockTransport(handler)))
    answers = gather(web, [(f"https://example.org/{name}", None) for name in "abc"])
    assert [next(answers).url[-1], next(answers).url[-1]] == ["a", "c"]
    with pytest.raises(FetchError, match="HTTP 403"):
        next(answers)


def test_clock_times_that_happen_twice_or_never_are_left_out() -> None:
    zone = ZoneInfo("America/Toronto")
    assert on_clock(datetime(2026, 11, 1, 1, 30), zone) is None
    assert on_clock(datetime(2026, 3, 8, 2, 30), zone) is None
    assert on_clock(datetime(2026, 12, 31, 2), zone) == datetime(2026, 12, 31, 7, tzinfo=UTC)


def test_american_hours_start_where_the_source_says_they_end() -> None:
    values = eia.parse(Answer("https://example.org/x", (SAMPLES / "eia_demand.json").read_bytes(), THURSDAY))
    assert max(value.measured_at for value in values) == datetime(2026, 12, 30, 16, tzinfo=UTC)


def test_american_backfill_stays_under_the_row_limit() -> None:
    pages = asked(eia.EIA, THURSDAY - timedelta(days=35), THURSDAY)
    assert len(pages) == 7
    assert len(eia.operators()) * 24 * eia.LONGEST.days <= 10000


def test_european_weeks_reach_back_for_late_countries() -> None:
    weeks = {url[-12:-5] for url in asked(energy_charts.ENERGY_CHARTS, THURSDAY, THURSDAY)}
    assert weeks == {"2026_53"}
    tuesday = datetime(2026, 12, 29, 7, tzinfo=UTC)
    weeks = {url[-12:-5] for url in asked(energy_charts.ENERGY_CHARTS, tuesday, tuesday)}
    assert weeks == {"2026_52", "2026_53"}
    new_year = datetime(2027, 1, 5, 7, tzinfo=UTC)
    weeks = {url[-12:-5] for url in asked(energy_charts.ENERGY_CHARTS, new_year, new_year)}
    assert weeks == {"2026_53", "2027_01"}


def test_a_week_that_has_just_begun_may_have_no_file() -> None:
    monday = datetime(2027, 1, 4, 1, tzinfo=UTC)
    assert asked(energy_charts.ENERGY_CHARTS, monday, monday, missing="2027_01")
    with pytest.raises(FetchError, match="404"):
        asked(energy_charts.ENERGY_CHARTS, THURSDAY, THURSDAY, missing="/al/")


def test_german_week_starts_on_local_monday() -> None:
    assert asked(smard.SMARD, THURSDAY, THURSDAY)[0].endswith("/410/AT/410_AT_quarterhour_1798412400000.json")


def test_ontario_asks_for_the_hour_that_ends() -> None:
    pages = asked(ieso.IESO, THURSDAY - timedelta(hours=2), THURSDAY)
    assert [url[-14:-4] for url in pages] == ["2026123101", "2026123102", "2026123103"]


def test_western_australia_rereads_settled_days_once_they_are_out() -> None:
    assert len(asked(aemo_wa.AEMO_WA, THURSDAY - timedelta(hours=1), THURSDAY)) == 1
    morning = datetime(2026, 12, 31, 2, 30, tzinfo=UTC)
    pages = asked(aemo_wa.AEMO_WA, morning - timedelta(hours=1), morning, missing="2026-12-30")
    assert [url[-15:-5] for url in pages[1:]] == ["2026-12-28", "2026-12-29", "2026-12-30"]


def test_western_australian_estimate_falls_on_the_settled_step() -> None:
    body = (SAMPLES / "aemo_wa_now.json").read_bytes()
    value = aemo_wa.parse(Answer("https://example.org/x", body, THURSDAY))[0]
    assert value.measured_at == datetime(2026, 12, 30, 18, 30, tzinfo=UTC)
    assert value.megawatts == 1872.2493


def test_new_zealand_day_is_read_once() -> None:
    end_of_day = datetime(2026, 12, 30, 10, 55, tzinfo=UTC)
    pages = asked(emi.EMI, end_of_day - timedelta(hours=2), THURSDAY, missing="20261231")
    assert [url.rsplit("/", 1)[1][:8] for url in pages] == ["20261231"]


def test_new_zealand_reports_load_on_an_unknown_island() -> None:
    body = b"Island,IntervalDateTime,RunDateTime,LoadMegawatts\nChatham,2026-12-30T00:00:00+13:00,x,3\n"
    with pytest.raises(FormatError, match="Chatham"):
        emi.parse(Answer("https://example.org/x", body, THURSDAY))


def test_a_source_is_left_in_peace_between_two_questions(tmp_path: Path) -> None:
    store, source = Store(tmp_path), SOURCES["adme"]
    page = b"href='/cache/gpf_1_2_horario.ods'"
    sheet = (SAMPLES / "adme_hourly.ods").read_bytes()
    web = Web(
        httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, content=page if "gpf.php" in request.url.path else sheet)
            )
        )
    )
    run = collect(store, web, source, GRIDS, THURSDAY, None)
    assert run
    assert run["ok"]
    store.runs.merge([run], THURSDAY)
    assert collect(store, web, source, GRIDS, THURSDAY + timedelta(minutes=30), None) is None
    assert collect(store, web, source, GRIDS, THURSDAY + timedelta(minutes=61), None)


def test_large_files_leave_only_their_fingerprint(tmp_path: Path) -> None:
    store = Store(tmp_path)
    assert collect(store, answering("emi_nodal.csv"), SOURCES["emi"], GRIDS, THURSDAY, None)
    held = store.raw.since(THURSDAY - timedelta(days=1))
    assert held
    assert all(row["body"] == b"" and len(row["sha256"]) == 64 for row in held)


def test_a_growing_file_is_kept_once(tmp_path: Path) -> None:
    store = Store(tmp_path)
    earlier = (SAMPLES / "ieso_totals.xml").read_bytes()
    bodies = iter([earlier] * 3 + [earlier.replace(b"15882", b"15883")] * 3)
    web = Web(
        httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=next(bodies))))
    )
    reach = timedelta(hours=2)
    for minutes in (0, 15):
        assert collect(store, web, SOURCES["ieso"], GRIDS, THURSDAY + timedelta(minutes=minutes), reach)
    held = store.raw.since(THURSDAY - timedelta(days=1))
    assert len(held) == 3
    assert all(b"15883" in row["body"] for row in held)


def test_an_hourly_mean_fills_both_half_hours() -> None:
    start = datetime(2026, 12, 31, 5, tzinfo=UTC)
    rows = [{"measured_at": start, "megawatts": 100.0}]
    now = start + timedelta(hours=1)
    assert series(rows, start, now, 60) == [100, 100, None]
    assert series(rows, start, now, 5) == [100, None, None]


def test_newfoundland_is_read_on_its_own_clock_and_yukon_in_utc() -> None:
    island = ccei.parse(
        Answer("https://example.org/x", (SAMPLES / "ccei_newfoundland.csv").read_bytes(), THURSDAY)
    )
    north = ccei.parse(Answer("https://example.org/x", (SAMPLES / "ccei_yukon.csv").read_bytes(), THURSDAY))
    assert island[0].measured_at == datetime(2026, 12, 31, 7, 4, tzinfo=UTC)
    assert north[-1].measured_at == datetime(2026, 12, 31, 5, tzinfo=UTC)


@pytest.mark.parametrize("header", ["2026-11-26", "nonsense", "Thu, 31 Dec 2026 07:00:00 GMT"])
def test_an_odd_date_in_the_header_does_not_cost_the_answer(header: str) -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=b"x", headers={"last-modified": header})
        )
    )
    written = Web(client).get("https://example.org/x").last_modified
    assert written == (datetime(2026, 12, 31, 7, tzinfo=UTC) if "GMT" in header else None)


def test_canadian_readings_without_a_value_are_left_out() -> None:
    body = (SAMPLES / "ccei_newfoundland.csv").read_bytes().replace(b",761,", b",,", 1)
    assert len(ccei.parse(Answer("https://example.org/x", body, THURSDAY))) == 9


def test_a_silent_province_does_not_cost_the_others() -> None:
    since = THURSDAY - timedelta(hours=3)
    pages = asked(ccei.CCEI, since, THURSDAY, missing="HFED_PE")
    assert len(pages) == 4
    assert all("startPeriod=2026-12-31T03%3A10%3A00" in page for page in pages)


def test_costa_rica_is_read_live_and_then_reviewed() -> None:
    pages = asked(cence.CENCE, THURSDAY, THURSDAY)
    assert [page.split("/")[-1].split("?")[0] for page in pages] == [
        "OperacionTiempoReal",
        "OperacionTiempoReal",
        "DemandaMW",
    ]
    assert "20261230" in pages[0]
    assert "20261231" in pages[1]
    assert "inicio=20261228&fin=20261231" in pages[2]
    reviewed = cence.parse(
        Answer("https://example.org/x", (SAMPLES / "cence_settled.json").read_bytes(), THURSDAY)
    )
    assert len(reviewed) == 7
    assert reviewed[0].measured_at == datetime(2026, 12, 29, 6, tzinfo=UTC)
    assert reviewed[0].megawatts == 1315.08


def test_colombia_is_asked_in_short_pieces_and_far_enough_back() -> None:
    assert len(asked(simem.SIMEM, THURSDAY - timedelta(days=35), THURSDAY)) == 4
    [page] = asked(simem.SIMEM, THURSDAY, THURSDAY)
    assert "startDate=2026-12-23&endDate=2026-12-31" in page


def test_colombia_uses_the_last_settlement_run() -> None:
    def row(version: str, value: float) -> dict[str, object]:
        return {
            "CodigoVariable": "DdaReal",
            "FechaHora": "2026-11-25 00:00:00",
            "Version": version,
            "Valor": value,
            "UnidadMedida": "kWh",
            "CodigoDuracion": "PT1H",
        }

    rows = [row("TXF", 3000), row("TXF", 4000), row("TX2", 1000), row("TXR", 2000)]
    [value] = simem.parse(
        Answer("https://example.org/x", json.dumps({"result": {"records": rows}}).encode(), THURSDAY)
    )
    assert value.megawatts == 7
    assert value.measured_at == datetime(2026, 11, 25, 5, tzinfo=UTC)
    rows[0]["UnidadMedida"] = "MWh"
    with pytest.raises(FormatError, match="unknown kind"):
        simem.parse(
            Answer("https://example.org/x", json.dumps({"result": {"records": rows}}).encode(), THURSDAY)
        )
