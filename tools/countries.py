import argparse
import csv
import json
from pathlib import Path

COLUMNS = ["code", "name", "lat", "lon", "yearly_twh", "year", "whole", "grids"]
RENAMED = {"CHN": "China"}
CODES = {"KOS": "XKX"}
UNINHABITED = {"ATA", "ATF", "HMD", "IOT", "SGS"}
PLACES = {
    "GIB": ("Gibraltar", 36.1, -5.3),
    "GLP": ("Guadeloupe", 16.2, -61.5),
    "GUF": ("French Guiana", 4.0, -53.0),
    "MTQ": ("Martinique", 14.6, -61.0),
    "REU": ("Reunion", -21.1, 55.5),
    "TKL": ("Tokelau", -9.2, -171.8),
}
KOSOVO = "Kosovo"


def yearly(path: Path) -> dict[str, tuple[float, int]]:
    newest = {}
    with path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            code = "XKX" if row["country"] == KOSOVO else row["iso_code"]
            if code and float(row["electricity_demand"] or 0) > 0:
                newest[code] = (float(row["electricity_demand"]), int(row["year"]))
    return newest


def places(path: Path) -> dict[str, tuple[str, float, float]]:
    found = dict(PLACES)
    features = json.loads(path.read_text(encoding="utf-8"))["features"]
    for about in sorted((feature["properties"] for feature in features), key=lambda about: about["POP_EST"]):
        code = about["ISO_A3_EH"] if about["ISO_A3_EH"] != "-99" else CODES.get(about["ADM0_A3"], "")
        if code and code not in UNINHABITED:
            name = RENAMED.get(code, about["NAME_EN"])
            found[code] = (name, round(about["LABEL_Y"], 1), round(about["LABEL_X"], 1))
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild sources/countries.csv, keeping whole and grids")
    parser.add_argument("--energy", type=Path, required=True, help="owid-energy-data.csv")
    parser.add_argument("--places", type=Path, required=True, help="ne_50m_admin_0_countries.geojson")
    parser.add_argument("--out", type=Path, default=Path("sources/countries.csv"))
    options = parser.parse_args()
    held = {}
    if options.out.exists():
        with options.out.open(encoding="utf-8", newline="") as file:
            held = {row["code"]: row for row in csv.DictReader(file)}
    demand = yearly(options.energy)
    with options.out.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(COLUMNS)
        for code, (name, lat, lon) in sorted(places(options.places).items(), key=lambda item: item[1][0]):
            twh, year = demand.get(code, ("", ""))
            old = held.get(code, {})
            writer.writerow([code, name, lat, lon, twh, year, old.get("whole", ""), old.get("grids", "")])


if __name__ == "__main__":
    main()
