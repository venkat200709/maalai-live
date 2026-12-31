import argparse
import io
import json
import time
import zipfile
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import holidays
import httpx
import pandas as pd
import yaml

from collector import config
from collector.adapters.energy_charts import is_load

FOLDER = Path(__file__).resolve().parent.parent / "sources"
AGENT = "maalai-live history (+https://github.com/venkat200709/maalai-live)"
HALF_HOUR = pd.Timedelta(minutes=30)
HOUR = pd.Timedelta(hours=1)
ATTEMPTS = 4
BELOW_ZERO = ("au-sa",)
COLUMNS = ["grid", "began", "minutes", "megawatts"]
CHARTS = {"de": "de", "at": "at", "lu": "lu", "fr": "fr"}
EIA = {"CISO": "us-caiso"}
STATES = {"NSW1": "au-nsw", "QLD1": "au-qld", "SA1": "au-sa", "TAS1": "au-tas", "VIC1": "au-vic"}
AREAS = {"SE": "br-seco", "S": "br-s", "NE": "br-ne", "N": "br-n"}


class Web:
    def __init__(self, pause: float) -> None:
        self.pause = pause
        self.client = httpx.Client(timeout=120, follow_redirects=True, headers={"User-Agent": AGENT})

    def get(self, url: str, **params: Any) -> bytes:
        for attempt in range(ATTEMPTS):
            time.sleep(self.pause * 4**attempt)
            try:
                answer = self.client.get(url, params=params or None)
            except httpx.TransportError:
                if attempt + 1 == ATTEMPTS:
                    raise
                continue
            if answer.status_code not in (429, 500, 502, 503, 504):
                break
        answer.raise_for_status()
        return answer.content


def tidy(grid: str, began: Any, megawatts: Any, minutes: int) -> pd.DataFrame:
    frame = pd.DataFrame(
        {
            "began": pd.to_datetime(pd.Series(began).reset_index(drop=True), utc=True),
            "megawatts": pd.to_numeric(pd.Series(megawatts).reset_index(drop=True)),
        }
    )
    if minutes < 30:
        frame["began"] = frame["began"].dt.floor(HALF_HOUR)
        frame = frame.groupby("began", as_index=False)["megawatts"].mean()
        minutes = 30
    return frame.assign(grid=grid, minutes=minutes)[COLUMNS]


def step(stamps: pd.Series) -> int:
    return int(stamps.sort_values().diff().median() / pd.Timedelta(minutes=1))


def on_clock(stamps: Any, zone: str) -> pd.Series:
    clock = pd.Series(pd.to_datetime(stamps))
    return clock.dt.tz_localize(zone, ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC")


def eia(source: dict[str, Any], grids: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    keys = {grid.key: grid.id for grid in grids.values() if grid.source == "eia"} | EIA
    web = Web(2)
    names = {
        "Balancing Authority": "key",
        "UTC Time at End of Hour": "ended",
        "Demand (MW) (Adjusted)": "megawatts",
    }
    for year in source["years"]:
        for half in ("Jan_Jun", "Jul_Dec"):
            body = web.get(f"{source['address']}EIA930_BALANCE_{year}_{half}.csv")
            table = pd.read_csv(io.BytesIO(body), usecols=list(names), dtype=str).rename(columns=names)
            table = table[table["key"].isin(keys)].dropna()
            table["megawatts"] = pd.to_numeric(table["megawatts"].str.replace(",", ""))
            table["began"] = pd.to_datetime(table["ended"], format="%m/%d/%Y %I:%M:%S %p", utc=True) - HOUR
            for key, rows in table.groupby("key"):
                yield tidy(keys[str(key)], rows["began"], rows["megawatts"], 60)


def energy_charts(source: dict[str, Any], grids: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    countries = {grid.key: grid.id for grid in grids.values() if grid.source == "energy_charts"} | CHARTS
    web = Web(1)
    for country, grid in sorted(countries.items()):
        for year in source["years"]:
            try:
                series = json.loads(web.get(f"{source['address']}{country}/year_{year}.json"))
            except httpx.HTTPStatusError as error:
                if error.response.status_code != 404:
                    raise
                print(f"no file: {country} {year}")
                continue
            stamps = next(item["xAxisValues"] for item in series if "xAxisValues" in item)
            load = next((item["data"] for item in series if is_load(item)), None)
            if load is None:
                print(f"no load: {country} {year}")
                continue
            count = min(len(stamps), len(load))
            began = pd.Series(pd.to_datetime(stamps[:count], unit="ms", utc=True))
            yield tidy(grid, began, load[:count], step(began))


def elexon(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    web = Web(1)
    for first in pd.date_range(f"{source['years'][0]}-01-01", f"{source['years'][-1]}-12-31", freq="28D"):
        last = min(first + pd.Timedelta(days=27), pd.Timestamp(f"{source['years'][-1]}-12-31"))
        body = web.get(
            source["address"], settlementDateFrom=f"{first:%F}", settlementDateTo=f"{last:%F}", format="json"
        )
        rows = pd.DataFrame(json.loads(body)["data"])
        yield tidy("gb", rows["startTime"], rows["initialDemandOutturn"], 30)


def energinet(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    body = Web(1).get(
        source["address"],
        start=f"{source['years'][0]}-01-01",
        end=f"{source['years'][-1] + 1}-01-01",
        columns="HourUTC,PriceArea,GrossConsumptionMWh",
        limit=0,
    )
    rows = pd.DataFrame(json.loads(body)["records"])
    for area, grid in (("DK1", "dk-west"), ("DK2", "dk-east")):
        mine = rows[rows["PriceArea"] == area]
        yield tidy(grid, mine["HourUTC"], mine["GrossConsumptionMWh"], 60)


def aemo(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    web = Web(0.5)
    for state, grid in STATES.items():
        for year in source["years"]:
            for month in range(1, 13):
                body = web.get(f"{source['address']}PRICE_AND_DEMAND_{year}{month:02}_{state}.csv")
                rows = pd.read_csv(io.BytesIO(body))
                ended = pd.to_datetime(rows["SETTLEMENTDATE"]).dt.tz_localize("Australia/Brisbane")
                minutes = step(ended)
                yield tidy(grid, ended - pd.Timedelta(minutes=minutes), rows["TOTALDEMAND"], minutes)


def aemo_wa(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    web = Web(1)
    for year in source["years"]:
        rows = pd.read_csv(io.BytesIO(web.get(f"{source['address']}load-summary-{year}.csv")))
        yield tidy(
            "au-wa",
            on_clock(rows["Trading Interval"], "Australia/Perth"),
            rows["Operational Load (MWh)"] * 2,
            30,
        )


def emi(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    web = Web(1)
    for year in source["years"]:
        for month in range(1, 13):
            rows = pd.read_csv(io.BytesIO(web.get(f"{source['address']}/{year}{month:02}_Grid_export.csv")))
            periods = [name for name in rows.columns if name.startswith("TP")]
            by_day = rows.groupby("Trading_Date")[periods].sum(min_count=1)
            for day, values in by_day.iterrows():
                midnight = pd.Timestamp(str(day), tz="Pacific/Auckland")
                count = int((midnight + pd.DateOffset(days=1) - midnight) / HALF_HOUR)
                began = pd.date_range(midnight.tz_convert("UTC"), periods=count, freq=HALF_HOUR)
                yield tidy("nz", began, values.to_numpy()[:count] * 2 / 1000, 30)


def ons(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    web = Web(1)
    for year in source["years"]:
        rows = pd.read_csv(io.BytesIO(web.get(f"{source['address']}CURVA_CARGA_{year}.csv")), sep=";")
        for area, mine in rows.groupby("id_subsistema"):
            if area in AREAS:
                began = on_clock(mine["din_instante"], "America/Sao_Paulo")
                yield tidy(AREAS[str(area)], began, mine["val_cargaenergiahomwmed"], 60)


def ieso(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    web = Web(1)
    for year in source["years"]:
        rows = pd.read_csv(io.BytesIO(web.get(f"{source['address']}PUB_Demand_{year}.csv")), skiprows=3)
        began = pd.to_datetime(rows["Date"]).dt.tz_localize("Etc/GMT+5") + (rows["Hour"] - 1) * HOUR
        yield tidy("ca-on", began, rows["Ontario Demand"], 60)


def sheet(body: bytes) -> pd.DataFrame:
    return pd.read_excel(io.BytesIO(body))


def hydroquebec(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    web = Web(1)
    for year in source["years"]:
        rows = sheet(web.get(f"{source['address']}{year}-demande-electricite-quebec.xlsx"))
        first = pd.Timestamp(f"{year}-01-01", tz="America/Toronto").tz_convert("UTC")
        next_year = pd.Timestamp(f"{year + 1}-01-01", tz="America/Toronto")
        if len(rows) != (next_year - first) / HOUR or str(rows.iloc[0, 0]) != f"{year}-01-01 01:00:00":
            raise ValueError(f"hydroquebec {year}: {len(rows)} rows from {rows.iloc[0, 0]}")
        yield tidy("ca-qc", pd.date_range(first, periods=len(rows), freq=HOUR), rows.iloc[:, 1], 60)


def cence(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    web = Web(2)
    for year in source["years"]:
        for month in range(1, 13):
            first = pd.Timestamp(year, month, 1)
            last = first + pd.offsets.MonthEnd(0)
            body = web.get(source["address"], intervalo="15", inicio=f"{first:%Y%m%d}", fin=f"{last:%Y%m%d}")
            rows = pd.DataFrame(json.loads(body)["data"])
            yield tidy("cr", on_clock(rows["fechaHora"], "America/Costa_Rica"), rows["MW"], 15)


def japan(source: dict[str, Any], grids: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    keys = {grid.key: grid.id for grid in grids.values() if grid.source == "japan"}
    with zipfile.ZipFile(io.BytesIO(Web(10).get(source["address"]))) as packed:
        for name in packed.namelist():
            area = name.rsplit("generation_mix_MWh_2024_", 1)[-1].split("_")[0]
            if "generation_mix" in name and area in keys:
                rows = pd.read_csv(io.BytesIO(packed.read(name)))
                began = pd.Series(pd.to_datetime(rows["timestamp"], utc=True))
                yield tidy(keys[area], began, rows["area_demand_MWh"], step(began))


def taiwan(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    rows = pd.read_csv(io.BytesIO(Web(10).get(source["address"])))
    total = rows[["south", "north", "east", "central"]].sum(axis=1, min_count=4)
    yield tidy("tw", on_clock(rows["datetime"], "Asia/Taipei"), total, 10)


def thailand(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    web = Web(10)
    for year in source["years"]:
        rows = pd.read_csv(
            io.BytesIO(web.get(f"{source['address']}system_{year}.csv?download=1")), thousands=","
        )
        total = rows[[name for name in rows.columns if name.endswith("_demand")]]
        clock = pd.to_datetime(rows["datetime"], format="%d/%m/%Y %H:%M").dt.floor(HOUR)
        yield tidy("th", on_clock(clock, "Asia/Bangkok"), total.sum(axis=1, min_count=5), 60)


def pakistan(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    rows = pd.read_csv(io.BytesIO(Web(10).get(source["address"])), dtype=str)
    load = pd.to_numeric(rows["SYSLOAD"].str.replace(",", "").str.strip(), errors="coerce")
    day = pd.to_datetime(rows["DATE"], format="%d/%m/%Y")
    yield tidy("pk", on_clock(day + (rows["HOUR"].astype(int) - 1) * HOUR, "Asia/Karachi"), load, 60)


def india(source: dict[str, Any], _: dict[str, config.Grid]) -> Iterator[pd.DataFrame]:
    rows = pd.read_excel(FOLDER / source["file"], sheet_name="Report")
    clock = pd.to_datetime(rows["Timestamp"], format="%d-%m-%Y %H:%M:%S", errors="coerce")
    totals = clock[clock.isna()].index.min()
    values = rows.drop(columns="Timestamp").iloc[:totals].astype(float)
    stood_still = values.eq(values.shift()).all(axis=1)
    demand = values["Demand (MW)"].mask(stood_still)
    yield tidy("in", on_clock(clock.iloc[:totals], "Asia/Kolkata"), demand, 60)


READERS: dict[str, Callable[[dict[str, Any], dict[str, config.Grid]], Iterator[pd.DataFrame]]] = {
    "eia": eia,
    "energy_charts": energy_charts,
    "elexon": elexon,
    "energinet": energinet,
    "aemo": aemo,
    "aemo_wa": aemo_wa,
    "emi": emi,
    "ons": ons,
    "ieso": ieso,
    "hydroquebec": hydroquebec,
    "cence": cence,
    "japan": japan,
    "taiwan": taiwan,
    "thailand": thailand,
    "pakistan": pakistan,
    "india": india,
}


def known() -> tuple[dict[str, dict[str, Any]], dict[str, config.Grid]]:
    held = yaml.safe_load((FOLDER / "history.yaml").read_text(encoding="utf-8"))
    empty = {"key": "", "plausible_mw": (0, 0), "includes": "", "contains": ()}
    extra = {record["id"]: config.Grid(**{**empty, **record}) for record in held["grids"]}
    return held["sources"], config.load()[1] | extra


def clean(parts: list[pd.DataFrame], source: dict[str, Any], grids: dict[str, config.Grid]) -> pd.DataFrame:
    rows = pd.concat(parts, ignore_index=True).dropna()
    rows = rows[(rows["megawatts"] > 0) | rows["grid"].isin(BELOW_ZERO)].drop_duplicates(
        ["grid", "began"], keep="last"
    )
    zones = {grid: grids[grid].time_zone for grid in rows["grid"].unique()}
    years = pd.concat(
        [mine["began"].dt.tz_convert(zones[str(grid)]).dt.year for grid, mine in rows.groupby("grid")]
    )
    rows = rows[years.reindex(rows.index).isin(source["years"])]
    if source.get("share_only"):
        means = rows.groupby("grid")["megawatts"].transform("mean")
        rows = rows.assign(megawatts=(rows["megawatts"] / means).round(5))
    return rows.assign(megawatts=rows["megawatts"].round(5 if source.get("share_only") else 2))


def rest_days(grid: config.Grid, first: pd.Timestamp, last: pd.Timestamp) -> pd.DataFrame:
    days = pd.date_range(first, last, freq="D")
    off = holidays.country_holidays(
        grid.holidays, subdiv=grid.subdivision, years=range(first.year, last.year + 1)
    )
    rest = [day.weekday() in grid.rest_days or day.date() in off for day in days]
    return pd.DataFrame({"grid": grid.id, "day": days.date, "rest_day": rest})


def collect(name: str) -> pd.DataFrame | None:
    sources, grids = known()
    started = time.perf_counter()
    try:
        rows = clean(list(READERS[name](sources[name], grids)), sources[name], grids)
    except (httpx.HTTPError, ValueError, KeyError, StopIteration) as error:
        print(f"FAILED {name}: {error!r}"[:600], flush=True)
        return None
    print(f"{name}: {len(rows)} rows, {time.perf_counter() - started:.0f} s", flush=True)
    return rows


def described(rows: pd.DataFrame, by_grid: dict[str, str]) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    grids = known()[1]
    days, about = [], []
    for name, began in rows.groupby("grid")["began"]:
        grid = grids[str(name)]
        first, last = (
            at.tz_convert(grid.time_zone).normalize().tz_localize(None) for at in (began.min(), began.max())
        )
        days.append(rest_days(grid, first, last))
        place = {key: getattr(grid, key) for key in ("lat", "lon", "time_zone", "rooftop_solar")}
        about.append({"grid": grid.id, "name": grid.name, "source": by_grid[grid.id]} | place)
    return pd.concat(days, ignore_index=True), about


def added(
    rows: pd.DataFrame, days: pd.DataFrame, record: dict[str, Any], held: Path
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    before = json.loads((held / "grids.json").read_text(encoding="utf-8"))
    kept = [grid for grid in before["grids"] if grid["source"] not in record["sources"]]
    names = {grid["grid"] for grid in kept}
    twice = names & {grid["grid"] for grid in record["grids"]}
    if twice:
        raise SystemExit(f"Another source already holds {', '.join(sorted(twice))}")
    old_rows, old_days = (pd.read_parquet(held / name) for name in ("readings.parquet", "days.parquet"))
    return (
        pd.concat([old_rows[old_rows["grid"].isin(names)], rows]),
        pd.concat([old_days[old_days["grid"].isin(names)], days]).sort_values(["grid", "day"]),
        {
            "sources": before["sources"] | record["sources"],
            "grids": sorted(kept + record["grids"], key=lambda grid: str(grid["grid"])),
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sources", nargs="*")
    parser.add_argument("--onto", type=Path, help="A folder with an earlier result to join")
    options = parser.parse_args()
    options.sources = options.sources or list(READERS)
    options.out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        answers = zip(options.sources, pool.map(collect, options.sources), strict=True)
        found = {name: rows for name, rows in answers if rows is not None}
    missing = [name for name in options.sources if name not in found]
    if missing:
        raise SystemExit(f"No data from {', '.join(missing)}")
    rows = pd.concat(found.values())
    rows["began"] = rows["began"].dt.as_unit("us")
    by_grid = {str(grid): name for name, mine in found.items() for grid in mine["grid"].unique()}
    days, about = described(rows, by_grid)
    record: dict[str, Any] = {"sources": {name: known()[0][name] for name in found}, "grids": about}
    if options.onto:
        rows, days, record = added(rows, days, record, options.onto)
    rows = rows.sort_values(["grid", "began"], ignore_index=True)
    rows.to_parquet(options.out / "readings.parquet", index=False, compression="zstd")
    days.to_parquet(options.out / "days.parquet", index=False, compression="zstd")
    (options.out / "grids.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    pd.set_option("display.width", 200, "display.max_rows", 500)
    print(rows.groupby("grid").agg({"began": ["min", "max", "count"], "minutes": "max", "megawatts": "max"}))


if __name__ == "__main__":
    main()
