import argparse
import csv
from pathlib import Path

import pandas as pd

from collector.config import load

WHOLE = 0.97
HOURS = 8766


def newest_years(readings: pd.DataFrame) -> pd.DataFrame:
    hours = readings["minutes"] / 60
    parts = pd.DataFrame(
        {
            "grid": readings["grid"],
            "year": readings["began"].dt.tz_convert("UTC").dt.year,
            "hours": hours,
            "mwh": readings["megawatts"] * hours,
        }
    )
    years = parts.groupby(["grid", "year"], as_index=False).sum()
    whole = years[years["hours"] >= WHOLE * HOURS].sort_values("year").groupby("grid").tail(1)
    return whole.assign(twh=(whole["mwh"] / whole["hours"] * HOURS / 1e6).round(3)).sort_values("grid")


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild sources/yearly.csv from the release grid-history")
    parser.add_argument("--readings", type=Path, required=True, help="readings.parquet of the release")
    parser.add_argument("--out", type=Path, default=Path("sources/yearly.csv"))
    options = parser.parse_args()
    found = newest_years(pd.read_parquet(options.readings))
    found = found[found["grid"].isin(load()[1])]
    with options.out.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["grid", "year", "twh"])
        writer.writerows(found[["grid", "year", "twh"]].itertuples(index=False))


if __name__ == "__main__":
    main()
