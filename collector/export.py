import json
from collections import defaultdict, deque
from collections.abc import Iterable, Mapping
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import fmean
from string import ascii_lowercase, digits
from typing import Any
from zoneinfo import ZoneInfo

import holidays

from collector.config import Country, Grid, Source
from collector.store import Row, Store

STEP = timedelta(minutes=30)
HISTORY = timedelta(days=36)
USUAL = timedelta(days=30)
COLLECTED_EVERY = 15
LATE = 3
LATE_MARK, UNREAD_MARK = "-", "."
AGES = digits + ascii_lowercase
SILENT = timedelta(hours=1)
HOURS_A_YEAR = 8766


def binned(moment: datetime) -> datetime:
    return moment.replace(minute=moment.minute // 30 * 30, second=0, microsecond=0)


def rest_dates(grid: Grid, first: date, last: date) -> list[str]:
    calendar = holidays.country_holidays(
        grid.holidays, subdiv=grid.subdivision, years=range(first.year, last.year + 1)
    )
    spanned = (first + timedelta(days=offset) for offset in range((last - first).days + 1))
    return [day.isoformat() for day in spanned if day.weekday() in grid.rest_days or day in calendar]


def series(
    rows: Iterable[Row],
    start: datetime,
    now: datetime,
    averaged_minutes: int = 0,
    as_published: bool = False,
) -> list[float | None]:
    bins: dict[datetime, list[float]] = defaultdict(list)
    covered = max(1, timedelta(minutes=averaged_minutes) // STEP)
    for row in sorted(rows, key=lambda row: row["measured_at"]):
        for step in range(covered):
            bins[binned(row["measured_at"]) + STEP * step].append(row["megawatts"])
    slots = int((binned(now) - start) / STEP) + 1
    half_hours = (bins.get(start + STEP * slot) for slot in range(slots))
    return [(held[-1] if as_published else round(fmean(held))) if held else None for held in half_hours]


def iso(moment: datetime | None) -> str | None:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if moment else None


def write(path: Path, content: Any) -> None:
    path.write_text(json.dumps(content, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def averaged_over(grid: Grid, source: Source) -> int:
    return source.averaged_minutes if grid.averaged_minutes is None else grid.averaged_minutes


def is_live(grid: Grid, source: Source, latest: datetime | None, now: datetime) -> bool:
    if latest is None:
        return False
    ended = latest + timedelta(minutes=averaged_over(grid, source))
    return now - ended <= LATE * timedelta(minutes=max(source.interval_minutes, COLLECTED_EVERY))


def silences(runs: Iterable[Row]) -> list[tuple[datetime, datetime]]:
    starts = sorted({run["started_at"] for run in runs})
    return [
        (since, until) for since, until in zip(starts, starts[1:], strict=False) if until - since > SILENT
    ]


def live_then(
    rows: Iterable[Row], moments: Iterable[datetime], grid: Grid, source: Source, first_read: datetime
) -> str:
    waiting = deque(sorted(rows, key=lambda row: row["received_at"]))
    newest: datetime | None = None
    told = []
    for moment in moments:
        while waiting and waiting[0]["received_at"] <= moment:
            measured_at: datetime = waiting.popleft()["measured_at"]
            newest = measured_at if newest is None else max(newest, measured_at)
        fresh = newest if is_live(grid, source, newest, moment) else None
        missing = UNREAD_MARK if moment < first_read else LATE_MARK
        told.append(AGES[(moment - binned(fresh)) // STEP] if fresh else missing)
    return "".join(told)


def world(store: Store, sources: dict[str, Source], grids: dict[str, Grid], now: datetime) -> dict[str, Any]:
    start = binned(now - HISTORY)
    by_grid: dict[str, list[Row]] = defaultdict(list)
    for row in store.readings.since(start):
        if row["flag"] == "ok":
            by_grid[row["grid"]].append(row)
    runs = store.runs.since(start)
    first_visit = min((run["started_at"] for run in runs), default=now)
    first_read: dict[str, datetime] = {}
    for run in runs:
        if run["ok"]:
            first_read.setdefault(run["source"], run["started_at"])
    half_hours = (start + STEP * slot for slot in range(int((now - start) / STEP) + 1))
    watched = [moment for moment in half_hours if moment >= first_visit]
    records = []
    for grid in grids.values():
        rows = by_grid[grid.id]
        latest = max(rows, key=lambda row: row["measured_at"]) if rows else None
        zone = ZoneInfo(grid.time_zone)
        source = sources[grid.source]
        averaged = averaged_over(grid, source)
        records.append(
            asdict(grid)
            | {
                "averaged_minutes": averaged,
                "latest": latest
                and {"measured_at": iso(latest["measured_at"]), "megawatts": latest["megawatts"]},
                "rest": rest_dates(grid, start.astimezone(zone).date(), now.astimezone(zone).date()),
                "series": series(rows, start, now, averaged, source.as_published),
                "live_then": live_then(rows, watched, grid, source, first_read.get(grid.source, now)),
            }
        )
    used = {grid.source for grid in grids.values()}
    return {
        "generated_at": iso(now),
        "start": iso(start),
        "step_minutes": 30,
        "watched_from": iso(watched[0]) if watched else None,
        "silences": [{"from": iso(since), "until": iso(until)} for since, until in silences(runs)],
        "sources": {
            key: asdict(source) | {"credit": source.credit.replace("{month}", f"{now:%b %Y}")}
            for key, source in sources.items()
            if key in used
        },
        "grids": records,
    }


def status(store: Store, sources: Iterable[str], now: datetime) -> dict[str, Any]:
    runs = store.runs.since(now - timedelta(days=30))
    starts = sorted({run["started_at"] for run in runs})
    gaps = zip(starts, starts[1:], strict=False)
    silence = max(gaps, key=lambda pair: pair[1] - pair[0], default=None)
    long = [until - since for since, until in silences(runs)]
    report = {}
    for source in sources:
        mine = [run for run in runs if run["source"] == source]
        good = [run for run in mine if run["ok"]]
        latest = [run["latest"] for run in good if run["latest"]]
        failed = next((run for run in reversed(mine) if not run["ok"]), None)
        report[source] = {
            "runs_30_days": len(mine),
            "succeeded_30_days": len(good),
            "first_visit": iso(min((run["started_at"] for run in mine), default=None)),
            "last_success": iso(max((run["started_at"] for run in good), default=None)),
            "latest_reading": iso(max(latest, default=None)),
            "last_error": failed["error"] if failed else None,
            "last_error_at": iso(failed["started_at"]) if failed else None,
        }
    return {
        "generated_at": iso(now),
        "first_visit": iso(starts[0]) if starts else None,
        "longest_silence": silence and {"from": iso(silence[0]), "until": iso(silence[1])},
        "silences": len(long),
        "silent_hours": round(sum(long, timedelta()) / timedelta(hours=1), 1),
        "sources": report,
    }


def share(country: Country, yearly: Mapping[str, float], grids: set[str]) -> float:
    if not country.yearly_twh:
        return 0.0
    return min(1.0, sum(yearly[grid] for grid in grids & set(country.grids)) / country.yearly_twh)


def coverage(
    store: Store,
    sources: dict[str, Source],
    grids: dict[str, Grid],
    countries: list[Country],
    metered: Mapping[str, tuple[float, int]],
    now: datetime,
) -> dict[str, Any]:
    latest: dict[str, datetime] = {}
    values: dict[str, list[float]] = defaultdict(list)
    for row in store.readings.since(now - USUAL):
        if row["flag"] == "ok" and row["grid"] in grids:
            values[row["grid"]].append(row["megawatts"])
            measured_at: datetime = row["measured_at"]
            latest[row["grid"]] = max(measured_at, latest.get(row["grid"], measured_at))
    yearly = {
        grid: metered[grid][0] if grid in metered else fmean(megawatts) * HOURS_A_YEAR / 1e6
        for grid, megawatts in values.items()
    }
    live = {key for key in yearly if is_live(grids[key], sources[grids[key].source], latest[key], now)}
    whole_world = sum(country.yearly_twh or 0 for country in countries)
    records, live_twh, collected_twh = [], 0.0, 0.0
    for country in countries:
        collected_share, live_share = share(country, yearly, set(yearly)), share(country, yearly, live)
        collected_twh += collected_share * (country.yearly_twh or 0)
        live_twh += live_share * (country.yearly_twh or 0)
        newest = max((latest[grid] for grid in country.grids if grid in latest), default=None)
        shown = [grid for grid in country.grids if grid in grids]
        records.append(
            asdict(country)
            | {
                "grids": shown,
                "missing": None if shown else country.missing,
                "read_year": min((metered[grid][1] for grid in shown if grid in metered), default=None),
                "collected_share": round(collected_share, 3),
                "live_share": round(live_share, 3),
                "newest_reading": iso(newest),
            }
        )
    return {
        "generated_at": iso(now),
        "credit": "Yearly demand: Ember, CC BY 4.0, through Our World in Data. Places: Natural Earth.",
        "world_twh": round(whole_world, 1),
        "collected_share": round(collected_twh / whole_world, 4),
        "live_share": round(live_twh / whole_world, 4),
        "countries": records,
    }
