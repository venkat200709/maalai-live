from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from collector.config import Country, load, load_countries
from collector.export import coverage, is_live
from collector.store import Row, Store

SOURCES, GRIDS = load()
COUNTRIES = load_countries(GRIDS)
NOW = datetime(2026, 12, 31, 12, tzinfo=UTC)


def reading(grid: str, measured_at: datetime, megawatts: float) -> Row:
    return {
        "grid": grid,
        "measured_at": measured_at,
        "received_at": measured_at,
        "megawatts": megawatts,
        "flag": "ok",
    }


def country(code: str) -> Country:
    return next(country for country in COUNTRIES if country.code == code)


def test_every_country_is_listed_once_and_every_grid_belongs_to_one() -> None:
    codes = [country.code for country in COUNTRIES]
    assert len(codes) == len(set(codes)) > 230
    placed = [grid for country in COUNTRIES for grid in country.grids]
    assert sorted(placed) == sorted(GRIDS)
    assert all((country.yearly_twh is None) == (country.year is None) for country in COUNTRIES)


def test_a_grid_is_live_for_three_intervals_after_its_average_ends() -> None:
    norway, pjm = GRIDS["no"], GRIDS["us-pjm"]
    assert norway.averaged_minutes == 15
    source = SOURCES["energy_charts"]
    assert is_live(norway, source, NOW - timedelta(hours=3, minutes=15), NOW)
    assert not is_live(norway, source, NOW - timedelta(hours=3, minutes=16), NOW)
    assert is_live(pjm, SOURCES["eia"], NOW - timedelta(hours=4), NOW)
    assert not is_live(pjm, SOURCES["eia"], None, NOW)


def test_coverage_counts_whole_countries_fully_and_others_by_their_mean(tmp_path: Path) -> None:
    store = Store(tmp_path)
    recent, old = NOW - timedelta(minutes=30), NOW - timedelta(days=2)
    store.readings.merge(
        [
            reading("it", recent, 30000),
            reading("nz-ni", old, 2000),
            reading("nz-si", old, 1500),
            reading("in", recent, 100000),
        ],
        NOW,
    )
    report = coverage(store, SOURCES, GRIDS, COUNTRIES, NOW)
    found = {record["code"]: record for record in report["countries"]}
    assert (found["ITA"]["live_share"], found["ITA"]["collected_share"]) == (1, 1)
    assert (found["NZL"]["live_share"], found["NZL"]["collected_share"]) == (0, 1)
    india = 100000 * 8766 / 1e6 / (country("IND").yearly_twh or 0)
    assert found["IND"]["live_share"] == round(india, 3)
    assert found["JPN"] | {"live_share": 0.0, "collected_share": 0.0, "newest_reading": None} == found["JPN"]
    twh = {code: country(code).yearly_twh or 0 for code in ("ITA", "NZL", "IND")}
    live = (twh["ITA"] + india * twh["IND"]) / report["world_twh"]
    assert report["live_share"] == pytest.approx(live, abs=1e-4)
    assert report["collected_share"] == pytest.approx(live + twh["NZL"] / report["world_twh"], abs=1e-4)


def test_every_place_without_a_public_feed_says_why(tmp_path: Path) -> None:
    public = {key: grid for key, grid in GRIDS.items() if SOURCES[grid.source].republish}
    report = coverage(Store(tmp_path), SOURCES, public, COUNTRIES, NOW)
    found = {record["code"]: record for record in report["countries"]}
    assert all(bool(record["missing"]) != bool(record["grids"]) for record in report["countries"])
    private = {code for code, record in found.items() if "only privately" in (record["missing"] or "")}
    assert private == {"IND", "PAN", "GTM", "PRI", "FRO"}
    assert found["IND"]["grids"] == []
    assert found["CHN"]["missing"] == "We found no live feed of its demand."
