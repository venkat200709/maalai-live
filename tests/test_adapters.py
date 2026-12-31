import contextlib
import io
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

from collector.adapters import ADAPTERS, aemo, caiso
from collector.adapters.base import FormatError
from collector.config import load
from collector.web import Answer

SAMPLES = Path(__file__).parent.parent / "samples"
SEEN = datetime(2026, 12, 31, 7, 10, tzinfo=UTC)
SEEN_LATER = datetime(2026, 12, 31, 8, tzinfo=UTC)


def at(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=UTC)


def answer(
    name: str,
    url: str = "https://example.org/x",
    modified: datetime | None = None,
    seen: datetime = SEEN,
) -> Answer:
    return Answer(url, (SAMPLES / name).read_bytes(), seen, modified)


CASES = {
    "elexon": (answer("elexon_outturn.json"), "GB", at(2026, 12, 30, 16), 34656, 81),
    "caiso": (answer("caiso_demand.csv", modified=at(2026, 12, 30, 16, 23, 43)), "CAISO", None, None, None),
    "aemo": (answer("aemo_operational_demand.zip"), "NSW1", at(2026, 12, 30, 15, 30), 6981, 5),
    "taipower": (answer("taipower_load.json"), "TW", at(2026, 12, 30, 16, 20), 26049, 1),
    "eco2mix": (answer("eco2mix.json"), "FR", at(2026, 12, 30, 16, 15), 59325, None),
    "ons": (answer("ons_seco.json"), "SECO", at(2026, 12, 30, 16), 61029.055, 75),
    "adme": (answer("adme_hourly.ods"), "UY", at(2026, 12, 31, 5), 1177.581, 51),
    "aemo_wa": (answer("aemo_wa_day.json"), "WEM", at(2026, 12, 27, 0), 1494.72034, 288),
    "aeso": (answer("aeso_current.html"), "AB", at(2026, 12, 30, 18, 31), 11833, 1),
    "ccei": (answer("ccei_newfoundland.csv", seen=SEEN_LATER), "NL", at(2026, 12, 31, 7, 4), 761, 10),
    "ccei_hourly": (answer("ccei_yukon.csv"), "YK", at(2026, 12, 31, 5), 66, 9),
    "cence": (answer("cence_live.json", seen=SEEN_LATER), "CR", at(2026, 12, 31, 6), 1368.185, 8),
    "edf": (
        answer("edf_reunion.json", "https://opendata-reunion.edf.fr/data-fair/x"),
        "reunion",
        at(2026, 12, 30, 18, 25),
        430.824,
        4,
    ),
    "eia": (answer("eia_demand.json"), "HST", at(2026, 12, 30, 16), 50, 24),
    "emi": (answer("emi_nodal.csv"), "North Island", at(2026, 12, 29, 11), 2160.373, 2),
    "energinet": (answer("energinet_exchange.json"), "DK2", at(2026, 12, 30, 18, 25), 2112.75, 12),
    "energy_charts": (
        answer(
            "energy_charts_xk.json", "https://www.energy-charts.info/charts/power/data/xk/week_2026_53.json"
        ),
        "xk",
        at(2026, 12, 30, 12),
        1091.7,
        62,
    ),
    "hydroquebec": (answer("hydroquebec_demand.json"), "QC", at(2026, 12, 30, 5), 24056, 105),
    "ieso": (answer("ieso_totals.xml"), "ON", at(2026, 12, 31, 5), 15882, 12),
    "simem": (answer("simem_demand.json"), "CO", at(2026, 12, 26, 0), 32.852, 24),
    "smard": (
        answer("smard_lu.json", "https://www.smard.de/app/chart_data/410/LU/410_LU_quarterhour_1.json"),
        "LU",
        at(2026, 12, 30, 16, 45),
        660.84,
        264,
    ),
}


@pytest.mark.parametrize("source", CASES)
def test_recorded_sample_keeps_its_meaning(source: str) -> None:
    sample, key, moment, megawatts, count = CASES[source]
    values = ADAPTERS[source].parse(sample)
    assert values
    assert all(value.measured_at.utcoffset() is not None for value in values)
    assert all(value.measured_at <= sample.received_at for value in values)
    assert count is None or len(values) == count
    if moment:
        assert [v.megawatts for v in values if v.key == key and v.measured_at == moment] == [megawatts]


@pytest.mark.parametrize("source", ADAPTERS)
@pytest.mark.parametrize("body", [b"<html>Service moved</html>", b"{}", b'[{"a": 1}]', b"\xff\xfe"])
def test_changed_format_is_reported(source: str, body: bytes) -> None:
    broken = Answer("https://example.org/x", body, SEEN, SEEN)
    with contextlib.suppress(FormatError):
        assert ADAPTERS[source].parse(broken) == []


def test_california_day_starts_at_local_midnight() -> None:
    values = ADAPTERS["caiso"].parse(answer("caiso_demand.csv", modified=at(2026, 12, 30, 16, 23, 43)))
    assert values[0].measured_at == at(2026, 12, 30, 8)
    assert values[0].megawatts == 22941


@pytest.mark.parametrize(
    ("filled", "written", "day"),
    [
        (["00:00", "23:50", "23:55"], at(2026, 12, 31, 8, 4), "2026-12-30"),
        (["00:00"], at(2026, 12, 31, 8, 3), "2026-12-31"),
        (["00:00", "23:50"], at(2026, 12, 31, 7, 58), "2026-12-30"),
    ],
)
def test_california_file_near_midnight_gets_the_right_day(
    filled: list[str], written: datetime, day: str
) -> None:
    lines = ["Time,Day ahead forecast,Hour ahead forecast,Current demand,Demand response"]
    body = "\n".join([*lines, *(f"{clock},1,1,20000," for clock in filled)]).encode()
    assert caiso.day_of(Answer("https://example.org/x", body, SEEN, written)).isoformat() == day


def test_every_grid_can_be_reached_by_its_adapter() -> None:
    sources, grids = load()
    assert set(sources) == set(ADAPTERS)
    assert {grid.source for grid in grids.values()} == set(sources)


def test_an_archive_inside_an_archive_shares_one_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    inner, outer = io.BytesIO(), io.BytesIO()
    with zipfile.ZipFile(inner, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("a.csv", "0" * 6000)
    with zipfile.ZipFile(outer, "w") as archive:
        for name in ("1.zip", "2.zip"):
            archive.writestr(name, inner.getvalue())
    monkeypatch.setattr(aemo, "MAX_BYTES", 10_000)
    with pytest.raises(FormatError, match="too much"):
        ADAPTERS["aemo"].parse(Answer("https://example.org/x", outer.getvalue(), SEEN))


def test_california_repeated_hour_is_left_out() -> None:
    autumn = datetime(2026, 11, 1).date()
    assert caiso.on_clock(autumn, "01:30") is None
    assert caiso.on_clock(autumn, "02:00") == at(2026, 11, 1, 10)


def test_australian_folder_is_read_in_order() -> None:
    found = aemo.links((SAMPLES / "aemo_listing.html").read_bytes())
    assert len(found) == 60
    assert found[-1][0] == at(2026, 12, 30, 16)
    assert found == sorted(found)


def test_australian_backfill_has_no_hole_between_archive_and_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(aemo, "PAUSE", 0)
    folder = "/Reports/{}/Operational_Demand/ACTUAL_HH/PUBLIC_ACTUAL_OPERATIONAL_DEMAND_HH_{}.zip"
    pages = {
        aemo.ARCHIVE: [folder.format("ARCHIVE", "20261213")],
        aemo.CURRENT: [folder.format("CURRENT", f"{stamp}_1") for stamp in ("202612192330", "202612200000")],
    }

    class Pages:
        def get(self, url: str) -> Answer:
            return Answer(url, "".join(f'HREF="{path}"' for path in pages.get(url, [])).encode(), SEEN)

    asked = [reply.url for reply in aemo.fetch(Pages(), at(2026, 12, 14), SEEN)]  # type: ignore[arg-type]
    assert [url[-18:] for url in asked] == ["DEMAND_HH_20261213.zip"[-18:], "_202612200000_1.zip"[-18:]]
