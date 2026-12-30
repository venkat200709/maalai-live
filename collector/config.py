from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

GRIDS_FILE = Path(__file__).resolve().parent.parent / "sources" / "grids.yaml"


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
        if grid.id in grids:
            raise ValueError(f"{grid.id} appears twice")
        grids[grid.id] = grid
    return sources, grids
