import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import fmean
from typing import Any
from zoneinfo import ZoneInfo

import holidays

from collector.config import Grid, Source
from collector.store import Row, Store

STEP = timedelta(minutes=30)
HISTORY = timedelta(days=36)


def binned(moment: datetime) -> datetime:
    return moment.replace(minute=moment.minute // 30 * 30, second=0, microsecond=0)


def rest_dates(grid: Grid, first: date, last: date) -> list[str]:
    calendar = holidays.country_holidays(
        grid.holidays, subdiv=grid.subdivision, years=range(first.year, last.year + 1)
    )
    spanned = (first + timedelta(days=offset) for offset in range((last - first).days + 1))
    return [day.isoformat() for day in spanned if day.weekday() in grid.rest_days or day in calendar]


def series(
    rows: Iterable[Row], start: datetime, now: datetime, averaged_minutes: int = 0
) -> list[int | None]:
    bins: dict[datetime, list[float]] = defaultdict(list)
    covered = max(1, timedelta(minutes=averaged_minutes) // STEP)
    for row in rows:
        for step in range(covered):
            bins[binned(row["measured_at"]) + STEP * step].append(row["megawatts"])
    slots = int((binned(now) - start) / STEP) + 1
    return [round(fmean(bins[at])) if (at := start + STEP * slot) in bins else None for slot in range(slots)]


def iso(moment: datetime | None) -> str | None:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if moment else None


def write(path: Path, content: Any) -> None:
    path.write_text(json.dumps(content, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def world(store: Store, sources: dict[str, Source], grids: dict[str, Grid], now: datetime) -> dict[str, Any]:
    start = binned(now - HISTORY)
    by_grid: dict[str, list[Row]] = defaultdict(list)
    for row in store.readings.since(start):
        if row["flag"] == "ok":
            by_grid[row["grid"]].append(row)
    records = []
    for grid in grids.values():
        rows = by_grid[grid.id]
        latest = max(rows, key=lambda row: row["measured_at"]) if rows else None
        zone = ZoneInfo(grid.time_zone)
        averaged = (
            sources[grid.source].averaged_minutes if grid.averaged_minutes is None else grid.averaged_minutes
        )
        records.append(
            asdict(grid)
            | {
                "averaged_minutes": averaged,
                "latest": latest
                and {"measured_at": iso(latest["measured_at"]), "megawatts": latest["megawatts"]},
                "rest": rest_dates(grid, start.astimezone(zone).date(), now.astimezone(zone).date()),
                "series": series(rows, start, now, averaged),
            }
        )
    used = {grid.source for grid in grids.values()}
    return {
        "generated_at": iso(now),
        "start": iso(start),
        "step_minutes": 30,
        "sources": {key: asdict(source) for key, source in sources.items() if key in used},
        "grids": records,
    }


def status(store: Store, sources: Iterable[str], now: datetime) -> dict[str, Any]:
    runs = store.runs.since(now - timedelta(days=30))
    report = {}
    for source in sources:
        mine = [run for run in runs if run["source"] == source]
        good = [run for run in mine if run["ok"]]
        latest = [run["latest"] for run in good if run["latest"]]
        failed = next((run for run in reversed(mine) if not run["ok"]), None)
        report[source] = {
            "runs_30_days": len(mine),
            "succeeded_30_days": len(good),
            "last_success": iso(max((run["started_at"] for run in good), default=None)),
            "latest_reading": iso(max(latest, default=None)),
            "last_error": failed["error"] if failed else None,
            "last_error_at": iso(failed["started_at"]) if failed else None,
        }
    return {"generated_at": iso(now), "sources": report}
