from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from collector.config import Country, load, load_countries, load_yearly
from collector.export import coverage, is_live, iso, status, world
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


def visit(source: str, started_at: datetime) -> Row:
    return {
        "source": source,
        "started_at": started_at,
        "seconds": 1.0,
        "ok": True,
        "error": None,
        "new_readings": 1,
        "latest": started_at,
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


def test_a_grid_was_live_only_while_a_fresh_reading_had_arrived(tmp_path: Path) -> None:
    store = Store(tmp_path)
    slot = timedelta(minutes=30)
    late = reading("us-pjm", NOW - 6 * slot, 90000) | {"received_at": NOW - 2 * slot - timedelta(minutes=1)}
    store.runs.merge(
        [
            visit("eia", NOW - 5 * slot - timedelta(minutes=10)),
            visit("energy_charts", NOW - 2 * slot - timedelta(minutes=10)),
            visit("eia", NOW + slot),
        ],
        NOW,
    )
    store.readings.merge([late], NOW)
    found = world(store, SOURCES, {"us-pjm": GRIDS["us-pjm"], "it": GRIDS["it"]}, NOW + 4 * slot)
    assert found["watched_from"] == iso(NOW - 5 * slot)
    assert [grid["live_then"] for grid in found["grids"]] == ["---45678--", "...-------"]
    assert found["silences"] == [
        {
            "from": iso(NOW - 5 * slot - timedelta(minutes=10)),
            "until": iso(NOW - 2 * slot - timedelta(minutes=10)),
        },
        {"from": iso(NOW - 2 * slot - timedelta(minutes=10)), "until": iso(NOW + slot)},
    ]


def test_coverage_counts_what_a_grid_metered_in_a_whole_year_or_else_its_mean(tmp_path: Path) -> None:
    store = Store(tmp_path)
    recent, old = NOW - timedelta(minutes=30), NOW - timedelta(days=2)
    store.readings.merge(
        [
            reading("it", recent, 30000),
            reading("dk-west", recent, 2500),
            reading("dk-east", old, 1500),
            reading("uy", old, 1400),
            reading("co", recent, 90000),
        ],
        NOW,
    )
    metered = {"it": (280.0, 2025), "dk-west": (24.0, 2025), "dk-east": (15.0, 2024)}
    report = coverage(store, SOURCES, GRIDS, COUNTRIES, metered, NOW)
    found = {record["code"]: record for record in report["countries"]}
    twh = {code: country(code).yearly_twh or 0 for code in ("ITA", "DNK", "URY", "COL")}
    italy, uruguay = 280 / twh["ITA"], 1400 * 8766 / 1e6 / twh["URY"]
    assert found["ITA"]["live_share"] == found["ITA"]["collected_share"] == round(italy, 3) < 1
    assert [found[code]["read_year"] for code in ("ITA", "DNK", "URY")] == [2025, 2024, None]
    assert found["DNK"]["live_share"] == round(24 / twh["DNK"], 3)
    assert found["DNK"]["collected_share"] == round(39 / twh["DNK"], 3)
    assert (found["URY"]["live_share"], found["URY"]["collected_share"]) == (0, round(uruguay, 3))
    assert found["COL"]["collected_share"] == 1
    assert found["JPN"]["collected_share"] == 0
    collected = 280 + 39 + uruguay * twh["URY"] + twh["COL"]
    assert report["collected_share"] == pytest.approx(collected / report["world_twh"], abs=1e-4)


def test_yearly_sums_belong_to_known_grids_and_fit_their_country() -> None:
    yearly = load_yearly()
    assert set(yearly) <= set(GRIDS)
    assert len(yearly) > 90
    for one in COUNTRIES:
        metered = sum(yearly[grid][0] for grid in one.grids if grid in yearly)
        assert metered <= 1.1 * (one.yearly_twh or 0), one.name


def test_the_status_tells_since_when_and_how_long_nobody_looked(tmp_path: Path) -> None:
    store = Store(tmp_path)
    unseen = status(store, ["eia"], NOW)
    assert (unseen["longest_silence"], unseen["silences"], unseen["silent_hours"]) == (None, 0, 0)
    visits = [NOW - timedelta(minutes=minutes) for minutes in (400, 385, 50, 35)]
    store.runs.merge([visit("eia", at) for at in visits] + [visit("smard", visits[2])], NOW)
    report = status(store, ["eia", "smard"], NOW)
    assert report["first_visit"] == report["sources"]["eia"]["first_visit"] == iso(visits[0])
    assert report["sources"]["smard"]["first_visit"] == iso(visits[2])
    assert report["longest_silence"] == {"from": iso(visits[1]), "until": iso(visits[2])}
    assert (report["silences"], report["silent_hours"]) == (1, 5.6)


def test_every_place_without_a_public_feed_says_why(tmp_path: Path) -> None:
    public = {key: grid for key, grid in GRIDS.items() if SOURCES[grid.source].republish}
    report = coverage(Store(tmp_path), SOURCES, public, COUNTRIES, load_yearly(), NOW)
    found = {record["code"]: record for record in report["countries"]}
    assert all(bool(record["missing"]) != bool(record["grids"]) for record in report["countries"])
    private = {code for code, record in found.items() if "only privately" in (record["missing"] or "")}
    assert private == {"IND", "PAN", "GTM", "PRI", "FRO"}
    assert found["IND"]["grids"] == []
    assert found["CHN"]["missing"].startswith("We found no live feed of its demand.")
    assert "not read it yet" in found["ECU"]["missing"]
