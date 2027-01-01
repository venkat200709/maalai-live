import csv
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

SOLAR = ("low", "moderate", "high")
GRIDS_FILE = Path(__file__).resolve().parent.parent / "sources" / "grids.yaml"
COUNTRIES_FILE = GRIDS_FILE.with_name("countries.csv")
MISSING_FILE = GRIDS_FILE.with_name("missing.yaml")
YEARLY_FILE = GRIDS_FILE.with_name("yearly.csv")
NOT_FOUND = "none"


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    address: str
    interval_minutes: int
    unit: str
    licence: str
    licence_url: str
    credit: str
    republish: bool
    terms_note: str
    proven: str
    averaged_minutes: int = 0
    ask_minutes: int = 0
    late_hours: int = 0
    as_published: bool = False
    remark: str = ""


@dataclass(frozen=True)
class Grid:
    id: str
    name: str
    source: str
    key: str
    lat: float
    lon: float
    time_zone: str
    holidays: str
    plausible_mw: tuple[float, float]
    includes: str
    rooftop_solar: str
    contains: tuple[str, ...]
    includes_url: str = ""
    averaged_minutes: int | None = None
    subdivision: str | None = None
    rest_days: tuple[int, ...] = (5, 6)


def load(path: Path = GRIDS_FILE) -> tuple[dict[str, Source], dict[str, Grid]]:
    raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    sources = {
        key: Source(id=key, **{**value, "proven": str(value["proven"])})
        for key, value in raw["sources"].items()
    }
    grids = {}
    for record in raw["grids"]:
        lists = {
            name: tuple(record[name]) for name in ("plausible_mw", "contains", "rest_days") if name in record
        }
        grid = Grid(**{**record, **lists})
        if grid.source not in sources:
            raise ValueError(f"{grid.id} names an unknown source: {grid.source}")
        if not isinstance(grid.id, str) or not isinstance(grid.key, str):
            raise ValueError(f"{grid.name} needs quotes around its id or key")
        if grid.id in grids:
            raise ValueError(f"{grid.id} appears twice")
        if grid.rooftop_solar not in SOLAR:
            raise ValueError(f"{grid.id} has an unknown rooftop solar level: {grid.rooftop_solar}")
        ZoneInfo(grid.time_zone)
        grids[grid.id] = grid
    for grid in grids.values():
        missing = set(grid.contains) - set(grids)
        if missing:
            raise ValueError(f"{grid.id} contains unknown grids: {sorted(missing)}")
    return sources, grids


@dataclass(frozen=True)
class Country:
    code: str
    name: str
    lat: float
    lon: float
    yearly_twh: float | None
    year: int | None
    grids: tuple[str, ...]
    missing: str


def load_yearly(path: Path = YEARLY_FILE) -> dict[str, tuple[float, int]]:
    with path.open(encoding="utf-8", newline="") as file:
        return {row["grid"]: (float(row["twh"]), int(row["year"])) for row in csv.DictReader(file)}


def load_missing(path: Path = MISSING_FILE) -> tuple[dict[str, str], str]:
    reasons = yaml.safe_load(path.read_text(encoding="utf-8"))
    places = [(code, reason["text"]) for reason in reasons.values() for code in reason["places"]]
    found = dict(places)
    if len(found) < len(places):
        raise ValueError("A place has two reasons for having no live feed")
    return found, reasons[NOT_FOUND]["text"]


def load_countries(grids: Collection[str], path: Path = COUNTRIES_FILE) -> list[Country]:
    countries = []
    reasons, not_found = load_missing()
    with path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            country = Country(
                code=row["code"],
                name=row["name"],
                lat=float(row["lat"]),
                lon=float(row["lon"]),
                yearly_twh=float(row["yearly_twh"]) if row["yearly_twh"] else None,
                year=int(row["year"]) if row["year"] else None,
                grids=tuple(row["grids"].split()),
                missing=reasons.pop(row["code"], not_found),
            )
            missing = set(country.grids) - set(grids)
            if missing:
                raise ValueError(f"{country.name} names unknown grids: {sorted(missing)}")
            countries.append(country)
    if reasons:
        raise ValueError(f"Unknown places in {MISSING_FILE.name}: {sorted(reasons)}")
    return countries
