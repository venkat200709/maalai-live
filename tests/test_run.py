import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from collector import export
from collector.config import load
from collector.run import FIRST_RUN, collect, reached
from collector.store import ShrinkError, Store
from collector.web import FetchError, Web
from tools.arrivals import first_arrivals

SOURCES, GRIDS = load()
NOW = datetime(2026, 12, 30, 16, 40, tzinfo=UTC)
FOUR_O_CLOCK = {"startTime": "2026-12-30T16:00:00Z", "initialDemandOutturn": 34656}


def answering(handler: object) -> Web:
    return Web(httpx.Client(transport=httpx.MockTransport(handler)))  # type: ignore[arg-type]


def britain(values: dict[str, float]) -> Web:
    body = {"data": [{"startTime": key, "initialDemandOutturn": value} for key, value in values.items()]}
    return answering(lambda request: httpx.Response(200, json=body))


def test_running_twice_changes_nothing(tmp_path: Path) -> None:
    store = Store(tmp_path)
    web = britain({"2026-12-30T15:30:00Z": 32955, "2026-12-30T16:00:00Z": 34656})
    first = collect(store, web, SOURCES["elexon"], GRIDS, NOW, timedelta(days=1))
    held = store.readings.since(NOW - timedelta(days=3))
    second = collect(store, web, SOURCES["elexon"], GRIDS, NOW + timedelta(minutes=1), timedelta(days=1))
    assert first
    assert first["ok"]
    assert first["new_readings"] == 2
    assert second
    assert second["ok"]
    assert second["new_readings"] == 0
    assert store.readings.since(NOW - timedelta(days=3)) == held


def test_corrected_value_replaces_the_old_one(tmp_path: Path) -> None:
    store = Store(tmp_path)
    collect(store, britain({"2026-12-30T16:00:00Z": 34656}), SOURCES["elexon"], GRIDS, NOW, timedelta(days=1))
    collect(store, britain({"2026-12-30T16:00:00Z": 34700}), SOURCES["elexon"], GRIDS, NOW, timedelta(days=1))
    assert [row["megawatts"] for row in store.readings.since(NOW - timedelta(days=1))] == [34700]


def test_a_correction_keeps_the_time_at_which_the_reading_first_arrived(tmp_path: Path) -> None:
    store = Store(tmp_path)
    collect(store, britain({"2026-12-30T16:00:00Z": 34656}), SOURCES["elexon"], GRIDS, NOW, timedelta(days=1))
    [first] = store.readings.since(NOW - timedelta(days=1))
    collect(store, britain({"2026-12-30T16:00:00Z": 34700}), SOURCES["elexon"], GRIDS, NOW, timedelta(days=1))
    assert store.readings.since(NOW - timedelta(days=1)) == [first | {"megawatts": 34700}]


def test_an_arrival_that_was_refused_does_not_count_as_the_first(tmp_path: Path) -> None:
    store = Store(tmp_path)
    collect(store, britain({"2026-12-30T16:00:00Z": 1}), SOURCES["elexon"], GRIDS, NOW, timedelta(days=1))
    [refused] = store.readings.since(NOW - timedelta(days=1))
    collect(store, britain({"2026-12-30T16:00:00Z": 34700}), SOURCES["elexon"], GRIDS, NOW, timedelta(days=1))
    [kept] = store.readings.since(NOW - timedelta(days=1))
    assert refused["flag"] != "ok"
    assert kept["received_at"] > refused["received_at"]


def test_older_snapshots_give_a_reading_its_first_arrival_back() -> None:
    late = {"grid": "gb", "measured_at": NOW, "received_at": NOW + timedelta(hours=9), "flag": "ok"}
    early = late | {"received_at": NOW + timedelta(hours=1)}
    refused = late | {"received_at": NOW, "flag": "from the future"}
    other = late | {"grid": "fr"}
    assert first_arrivals([late, other], [[early], [refused], [late]]) == [early]


def test_a_source_is_not_asked_before_it_can_have_news(tmp_path: Path) -> None:
    store = Store(tmp_path)
    web = britain({"2026-12-30T16:30:00Z": 34656})
    run = collect(store, web, SOURCES["elexon"], GRIDS, NOW, None)
    assert run
    store.runs.merge([run], NOW)
    assert collect(store, web, SOURCES["elexon"], GRIDS, NOW + timedelta(minutes=5), None) is None
    assert collect(store, web, SOURCES["elexon"], GRIDS, NOW + timedelta(minutes=25), None)


def test_a_broken_source_is_recorded_and_does_not_raise(tmp_path: Path) -> None:
    web = answering(lambda request: httpx.Response(200, text="<html>moved</html>"))
    run = collect(Store(tmp_path), web, SOURCES["elexon"], GRIDS, NOW, None)
    assert run
    assert not run["ok"]
    assert "elexon" in run["error"]


def test_an_outage_of_five_days_is_filled(tmp_path: Path) -> None:
    store = Store(tmp_path)
    collect(store, britain({"2026-12-25T16:00:00Z": 30000}), SOURCES["elexon"], GRIDS, NOW, timedelta(days=6))
    asked = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params["settlementDateFrom"])
        return httpx.Response(
            200, json={"data": [{"startTime": "2026-12-30T16:00:00Z", "initialDemandOutturn": 1e4}]}
        )

    collect(store, answering(handler), SOURCES["elexon"], GRIDS, NOW, None)
    assert asked == ["2026-12-25"]


def test_a_grid_that_lags_is_filled_and_a_silent_one_is_left_alone() -> None:
    lagging = {"a": NOW, "b": NOW - timedelta(hours=9)}
    silent = {"a": NOW, "b": NOW - timedelta(days=9), "c": None}
    assert reached(lagging, False, True, NOW) == NOW - timedelta(hours=9)
    assert reached(silent, False, True, NOW) == NOW
    assert reached(silent, False, False, NOW) == NOW - timedelta(days=9)
    assert reached(silent, True, False, NOW) == NOW
    assert reached({"a": None}, False, True, NOW) == NOW - FIRST_RUN


def test_a_fault_nobody_expected_stays_inside_its_source(tmp_path: Path) -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        raise RuntimeError("surprise")

    run = collect(Store(tmp_path), answering(broken), SOURCES["elexon"], GRIDS, NOW, None)
    assert run
    assert not run["ok"]
    assert "surprise" in run["error"]


def test_one_unreadable_answer_does_not_cost_the_others(tmp_path: Path) -> None:
    store = Store(tmp_path)
    bodies = iter([b"<html>busy</html>", json.dumps({"data": [FOUR_O_CLOCK]}).encode()])
    web = answering(lambda request: httpx.Response(200, content=next(bodies)))
    run = collect(store, web, SOURCES["elexon"], GRIDS, NOW, timedelta(days=30))
    assert run
    assert not run["ok"]
    assert run["new_readings"] == 1


def test_a_new_area_is_reported_and_the_known_ones_are_kept(tmp_path: Path) -> None:
    rows = [
        {
            "cod_areacarga": area,
            "din_atualizacao": "2026-12-30T16:31:00Z",
            "din_referenciautc": "2026-12-30T16:30:00Z",
            "val_cargaglobal": 20000,
        }
        for area in ("S", "NEW")
    ]
    web = answering(lambda request: httpx.Response(200, json=rows))
    run = collect(Store(tmp_path), web, SOURCES["ons"], GRIDS, NOW, None)
    assert run
    assert run["error"] == "ons: unknown grids ['NEW']"
    assert run["new_readings"] == 1


def test_a_wrong_date_in_the_future_does_not_silence_a_source(tmp_path: Path) -> None:
    store = Store(tmp_path)
    collect(store, britain({"2027-06-01T00:00:00Z": 30000}), SOURCES["elexon"], GRIDS, NOW, None)
    assert [row["flag"] for row in store.readings.since(NOW)] == ["from the future"]
    assert collect(store, britain({"2026-12-30T16:00:00Z": 30000}), SOURCES["elexon"], GRIDS, NOW, None)


def test_a_rejected_spike_stays_rejected_when_later_runs_no_longer_see_its_past(tmp_path: Path) -> None:
    store = Store(tmp_path)
    start = datetime(2026, 12, 30, 0, 0, tzinfo=UTC)
    stamps = [(start + timedelta(minutes=30 * step)).strftime("%Y-%m-%dT%H:%M:%SZ") for step in range(32)]
    values = dict.fromkeys(stamps, 30000.0) | {stamps[2]: 48000.0}
    collect(store, britain(values), SOURCES["elexon"], GRIDS, NOW, timedelta(days=1))
    for step in range(2, 32):
        collect(
            store,
            britain({stamps[step]: 31000.0 if step != 2 else 48000.0}),
            SOURCES["elexon"],
            GRIDS,
            NOW,
            None,
        )
    flags = {row["measured_at"]: row["flag"] for row in store.readings.since(start)}
    assert flags[start + timedelta(hours=1)] == "jumps away and back"


def test_the_raw_answer_keeps_the_time_it_first_arrived(tmp_path: Path) -> None:
    store = Store(tmp_path)
    web = britain({"2026-12-30T16:00:00Z": 34656})
    collect(store, web, SOURCES["elexon"], GRIDS, NOW, timedelta(days=1))
    first = store.raw.since(NOW - timedelta(days=9))
    collect(store, web, SOURCES["elexon"], GRIDS, NOW, timedelta(days=1))
    assert store.raw.since(NOW - timedelta(days=9)) == first


def test_a_damaged_body_is_a_fetch_error() -> None:
    web = answering(lambda request: httpx.Response(200, headers={"content-encoding": "gzip"}, content=b"no"))
    web.attempts = 1
    with pytest.raises(FetchError):
        web.get("https://example.org")


def test_long_retry_after_is_obeyed_by_stopping() -> None:
    calls = []

    def busy(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(503, headers={"retry-after": "3600"})

    with pytest.raises(FetchError):
        answering(busy).get("https://example.org")
    assert len(calls) == 1


def test_old_rows_move_to_their_month(tmp_path: Path) -> None:
    store = Store(tmp_path)
    old = {
        "grid": "gb",
        "measured_at": NOW - timedelta(days=40),
        "received_at": NOW,
        "megawatts": 1.0,
        "flag": "ok",
    }
    new = old | {"measured_at": NOW}
    store.readings.merge([old, new], NOW)
    assert sorted(path.name for path in (tmp_path / "readings").iterdir()) == [
        "2026-11.parquet",
        "current.parquet",
    ]
    assert len(store.readings.since(NOW - timedelta(days=50))) == 2


def test_a_month_may_not_shrink(tmp_path: Path) -> None:
    table = Store(tmp_path).readings
    with pytest.raises(ShrinkError):
        table.write(tmp_path / "2026-11.parquet", [], 1)


def test_five_minute_values_become_half_hour_means() -> None:
    start = datetime(2026, 12, 30, 0, 0, tzinfo=UTC)
    rows = [
        {"measured_at": start + timedelta(minutes=m), "megawatts": v} for m, v in [(0, 10), (25, 20), (60, 7)]
    ]
    assert export.series(rows, start, start + timedelta(minutes=70)) == [15, None, 7]


def test_values_that_may_not_be_changed_are_shown_as_published() -> None:
    start = datetime(2026, 12, 30, 0, 0, tzinfo=UTC)
    rows = [{"measured_at": start + timedelta(minutes=m), "megawatts": v} for m, v in [(25, 20.4), (0, 10)]]
    assert export.series(rows, start, start + timedelta(minutes=40), as_published=True) == [20.4, None]


def test_holidays_count_as_rest() -> None:
    days = export.rest_dates(GRIDS["gb"], date(2026, 12, 21), date(2026, 12, 28))
    assert days == ["2026-12-25", "2026-12-26", "2026-12-27", "2026-12-28"]


def test_exports_are_plain_json(tmp_path: Path) -> None:
    store = Store(tmp_path)
    collect(store, britain({"2026-12-30T16:00:00Z": 34656}), SOURCES["elexon"], GRIDS, NOW, None)
    chosen = {"gb": GRIDS["gb"]}
    world = json.loads(json.dumps(export.world(store, SOURCES, chosen, NOW)))
    assert world["grids"][0]["latest"] == {"measured_at": "2026-12-30T16:00:00Z", "megawatts": 34656.0}
    assert world["grids"][0]["series"][-2] == 34656
    assert list(world["sources"]) == ["elexon"]


def test_the_american_credit_line_carries_its_month(tmp_path: Path) -> None:
    chosen = {"us-pjm": GRIDS["us-pjm"], "gb": GRIDS["gb"]}
    sources = export.world(Store(tmp_path), SOURCES, chosen, NOW)["sources"]
    assert sources["eia"]["credit"] == "Source: U.S. Energy Information Administration (Dec 2026)"
    assert sources["elexon"]["credit"] == SOURCES["elexon"].credit
