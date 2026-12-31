import io
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import history

HOUR = pd.Timedelta(hours=1)


def answered(monkeypatch: pytest.MonkeyPatch, body: bytes) -> None:
    monkeypatch.setattr(history.Web, "get", lambda *_, **__: body)


def test_every_source_has_a_reader_and_a_licence() -> None:
    sources, grids = history.known()
    assert sources.keys() == history.READERS.keys()
    assert all(source["licence"] and source["credit"] and source["years"] for source in sources.values())
    assert all(grid.time_zone and grid.rooftop_solar for grid in grids.values())


def test_five_minute_values_become_half_hours() -> None:
    began = pd.date_range("2024-01-01", periods=12, freq="5min", tz="UTC")
    rows = history.tidy("xx", began, range(12), 5)
    assert rows["minutes"].unique().tolist() == [30]
    assert rows["megawatts"].tolist() == [2.5, 8.5]


def test_the_hour_skipped_by_a_clock_is_dropped_later() -> None:
    clock = pd.Series(["2024-03-31 01:00", "2024-03-31 02:00", "2024-03-31 03:00"])
    assert history.on_clock(clock, "Europe/Paris").isna().tolist() == [False, True, False]


def test_only_the_years_of_the_source_by_local_time_and_shares_without_megawatts() -> None:
    grids = history.known()[1]
    began = pd.date_range("2023-12-31 13:00", periods=4, freq=HOUR, tz="UTC")
    rows = history.tidy("jp-tokyo", began, [1.0, 9.0, 1.0, 3.0], 60)
    kept = history.clean([rows, rows], {"years": [2024], "share_only": True}, grids)
    assert kept["began"].dt.strftime("%d %H").tolist() == ["31 15", "31 16"]
    assert kept["megawatts"].tolist() == [0.5, 1.5]


def test_pakistan_reads_thousands_separators(monkeypatch: pytest.MonkeyPatch) -> None:
    answered(monkeypatch, b'DATE,HOUR,SYSLOAD\n01/01/2020,1,"12,345"\n01/01/2020,2, \n')
    (rows,) = history.pakistan({"address": ""}, {})
    assert rows["megawatts"].iloc[0] == 12345
    assert str(rows["began"].iloc[0]) == "2019-12-31 19:00:00+00:00"


def test_japan_keeps_only_the_areas_we_name(monkeypatch: pytest.MonkeyPatch) -> None:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as zipped:
        for area in ("TEPCO", "Elsewhere"):
            zipped.writestr(
                f"a/generation_mix_MWh_2024_{area}_x.csv",
                "timestamp,area_demand_MWh\n2024-01-01 00:00:00+09:00,10\n2024-01-01 00:30:00+09:00,11\n",
            )
    answered(monkeypatch, packed.getvalue())
    grids = {name: grid for name, grid in history.known()[1].items() if grid.source == "japan"}
    named: list[Any] = list(history.japan({"address": ""}, grids))
    assert [rows["grid"].iloc[0] for rows in named] == ["jp-tokyo"]
    assert named[0]["minutes"].tolist() == [30, 30]


def test_rest_days_follow_the_place() -> None:
    grid = history.known()[1]["jp-tokyo"]
    days = history.rest_days(grid, pd.Timestamp("2024-01-05"), pd.Timestamp("2024-01-09"))
    assert days["rest_day"].tolist() == [False, True, True, True, False]


def test_a_dropped_connection_is_tried_again(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def get(url: str, **_: Any) -> httpx.Response:
        calls.append(url)
        if len(calls) < 3:
            raise httpx.RemoteProtocolError("Server disconnected")
        return httpx.Response(200, content=b"held", request=httpx.Request("GET", url))

    web = history.Web(0)
    monkeypatch.setattr(web.client, "get", get)
    assert web.get("https://example.org") == b"held"
    assert len(calls) == 3


def test_only_south_australia_may_fall_below_zero() -> None:
    grids = history.known()[1]
    began = pd.date_range("2024-06-01", periods=2, freq=HOUR, tz="UTC")
    parts = [history.tidy(grid, began, [-5.0, 5.0], 60) for grid in ("au-sa", "gb")]
    kept = history.clean(parts, {"years": [2024]}, grids)
    assert kept.groupby("grid").size().to_dict() == {"au-sa": 2, "gb": 1}


def test_india_leaves_out_hours_that_stand_still_and_the_totals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hours = [f"01-01-2024 0{hour}:00:00" for hour in range(4)]
    names = ["Timestamp", "Demand (MW)", "Wind (MW)", "Solar (MW)", "Total Generation (MW)"]
    values = [[150e3, 1, 0, 9], [150e3, 1, 0, 9], [150e3, 2, 0, 9], [160e3, 2, 0, 9]]
    rows = [[hour, *value] for hour, value in zip(hours, values, strict=True)]
    rows += [["Maximum", *values[-1]], ["Timestamp", *[hours[-1]] * 4]]
    pd.DataFrame(rows, columns=names).to_excel(tmp_path / "in.xlsx", sheet_name="Report", index=False)
    monkeypatch.setattr(history, "FOLDER", tmp_path)
    (found,) = history.india({"file": "in.xlsx"}, {})
    assert found["began"].iloc[0] == pd.Timestamp("2023-12-31 18:30", tz="UTC")
    assert found["megawatts"].isna().tolist() == [False, True, False, False]


def result(folder: Path, sources: dict[str, str]) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    began = pd.date_range("2024-01-01", periods=2, freq=HOUR, tz="UTC")
    rows = pd.concat([history.tidy(grid, began, [1.0, 2.0], 60) for grid in sources])
    days, about = history.described(rows, sources)
    record = {"sources": {source: {} for source in sources.values()}, "grids": about}
    folder.mkdir()
    rows.to_parquet(folder / "readings.parquet", index=False)
    days.to_parquet(folder / "days.parquet", index=False)
    (folder / "grids.json").write_text(json.dumps(record), encoding="utf-8")
    return rows, days, record


def test_one_source_joins_an_earlier_result_and_the_others_stay(tmp_path: Path) -> None:
    result(tmp_path / "held", {"gb": "elexon", "th": "thailand"})
    new = result(tmp_path / "new", {"in": "india", "th": "thailand"})
    rows, days, record = history.added(*new, tmp_path / "held")
    assert rows.groupby("grid").size().to_dict() == {"gb": 2, "in": 2, "th": 2}
    assert days["grid"].unique().tolist() == ["gb", "in", "th"]
    assert [grid["grid"] for grid in record["grids"]] == ["gb", "in", "th"]
    assert record["sources"].keys() == {"elexon", "thailand", "india"}


def test_two_sources_never_hold_the_same_grid(tmp_path: Path) -> None:
    result(tmp_path / "held", {"gb": "elexon"})
    with pytest.raises(SystemExit):
        history.added(*result(tmp_path / "new", {"gb": "energy_charts"}), tmp_path / "held")
