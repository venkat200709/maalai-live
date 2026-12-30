import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from collector import export
from collector.config import load
from collector.run import collect
from collector.store import ShrinkError, Store
from collector.web import FetchError, Web

SOURCES, GRIDS = load()
NOW = datetime(2026, 12, 30, 16, 40, tzinfo=UTC)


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
