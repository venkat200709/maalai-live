import argparse
import sys
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from collector import export
from collector.adapters import ADAPTERS
from collector.adapters.base import FormatError
from collector.checks import check
from collector.config import Grid, Source, load
from collector.store import Row, Store
from collector.web import Answer, FetchError, Web

LOOK_BACK = timedelta(hours=48)
OVERLAP = timedelta(hours=2)
RECHECK = timedelta(hours=6)


def due(source: Source, latest: datetime | None, now: datetime) -> bool:
    if latest is None:
        return True
    return now - latest >= timedelta(minutes=source.interval_minutes)


def rows_from(
    answers: list[Answer], source: Source, grids: dict[str, Grid]
) -> dict[tuple[str, datetime], Row]:
    known = {grid.key: grid.id for grid in grids.values() if grid.source == source.id}
    found: dict[tuple[str, datetime], Row] = {}
    unknown = set()
    for answer in answers:
        for value in ADAPTERS[source.id].parse(answer):
            grid = known.get(value.key)
            if grid is None:
                unknown.add(value.key)
                continue
            found[grid, value.measured_at] = {
                "grid": grid,
                "measured_at": value.measured_at,
                "received_at": answer.received_at,
                "megawatts": value.megawatts,
            }
    if unknown:
        raise FormatError(f"{source.id}: unknown grids {sorted(unknown)}")
    if not found:
        raise FormatError(f"{source.id}: no readings in the answer")
    return found


def settle(
    store: Store, source: Source, grids: dict[str, Grid], found: dict[tuple[str, datetime], Row]
) -> tuple[list[Row], int]:
    earliest = min(moment for _, moment in found) - RECHECK
    held = {(row["grid"], row["measured_at"]): row for row in store.readings.since(earliest)}
    changed = {
        key: row
        for key, row in found.items()
        if key not in held or held[key]["megawatts"] != row["megawatts"]
    }
    by_grid: dict[str, list[Row]] = defaultdict(list)
    for (grid, _), row in (held | changed).items():
        if grids.get(grid) and grids[grid].source == source.id:
            by_grid[grid].append(row)
    settled = []
    for grid, rows in by_grid.items():
        received = {row["measured_at"]: row["received_at"] for row in rows}
        checked = check(
            grids[grid],
            [(row["measured_at"], row["megawatts"], row["received_at"]) for row in rows],
            timedelta(minutes=source.interval_minutes),
        )
        for item in checked:
            row = {
                "grid": grid,
                "measured_at": item.measured_at,
                "received_at": received[item.measured_at],
                "megawatts": item.megawatts,
                "flag": item.flag,
            }
            if held.get((grid, item.measured_at)) != row:
                settled.append(row)
    return settled, len(changed)


def collect(
    store: Store, web: Web, source: Source, grids: dict[str, Grid], now: datetime, reach: timedelta | None
) -> Row | None:
    mine = {grid.id for grid in grids.values() if grid.source == source.id}
    recent = [r["measured_at"] for r in store.readings.since(now - LOOK_BACK) if r["grid"] in mine]
    ]
    latest = max(recent, default=None)
    if reach is None and not due(source, latest, now):
        return None
    since = now - reach if reach else (latest - OVERLAP if latest else now - LOOK_BACK)
    started = time.monotonic()
    run: Row = {
        "source": source.id,
        "started_at": now,
        "ok": False,
        "error": None,
        "new_readings": 0,
        "latest": latest,
    }
    answers: list[Answer] = []
    try:
        for answer in ADAPTERS[source.id].fetch(web, since, now):
            answers.append(answer)
    except (FetchError, FormatError) as error:
        run["error"] = str(error)[:300]
    try:
        if answers:
            found = rows_from(answers, source, grids)
            settled, run["new_readings"] = settle(store, source, grids, found)
            store.readings.merge(settled, now)
            run["latest"] = max(moment for _, moment in found)
            run["ok"] = run["error"] is None
    except FormatError as error:
        run["error"] = str(error)[:300]
    store.raw.merge(
        [
            {
                "source": source.id,
                "url": answer.url,
                "received_at": answer.received_at,
                "last_modified": answer.last_modified,
                "sha256": answer.sha256,
                "body": answer.body,
            }
            for answer in answers
        ],
        now,
    )
    run["seconds"] = round(time.monotonic() - started, 3)
    return run


def main() -> int:
    parser = argparse.ArgumentParser(prog="collector")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--sources", nargs="*", help="defaults to every source that may be republished")
    parser.add_argument("--days", type=float, help="fill this many past days instead of the recent gap")
    options = parser.parse_args()
    sources, grids = load()
    wanted = options.sources or [key for key, source in sources.items() if source.republish]
    chosen = {key: grid for key, grid in grids.items() if grid.source in wanted}
    store, web, now = Store(options.data), Web(), datetime.now(UTC)
    reach = timedelta(days=options.days) if options.days else None
    runs = []
    for key in wanted:
        run = collect(store, web, sources[key], chosen, now, reach)
        if run is None:
            print(f"{key}: nothing new is due")
            continue
        runs.append(run)
        outcome = "ok" if run["ok"] else f"FAILED {run['error']}"
        print(f"{key}: {outcome}, {run['new_readings']} new, latest {run['latest']}, {run['seconds']} s")
    store.runs.merge(runs, now)
    export.write(options.data / "world.json", export.world(store, sources, chosen, now))
    export.write(options.data / "status.json", export.status(store, wanted, now))
    return 1 if runs and not any(run["ok"] for run in runs) else 0


if __name__ == "__main__":
    sys.exit(main())
