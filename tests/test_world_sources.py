from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from collector.adapters import aemo_wa, eia, emi, energy_charts, ieso, smard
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
