import argparse
import sys
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from collector import export
from collector.adapters import ADAPTERS
from collector.adapters.base import FormatError
from collector.checks import NEAR, check
from collector.config import Grid, Source, load, load_countries, load_yearly
from collector.store import Row, Store
from collector.web import Answer, FetchError, Web

FIRST_RUN = timedelta(hours=48)
LONGEST_GAP = timedelta(days=30)
OVERLAP = timedelta(hours=2)
RECHECK = timedelta(hours=6)


def reached(latest: dict[str, datetime | None], together: bool, last_run_ok: bool, now: datetime) -> datetime:
    first = now - FIRST_RUN
    moments = [moment or first for moment in latest.values()]
    if together:
        return max(moments)
    lively = [moment for moment in moments if moment > first]
    return min(lively if last_run_ok and lively else moments)


def told(error: Exception) -> str:
    expected = isinstance(error, FetchError | FormatError)
    return (str(error) if expected else repr(error))[:300]


def rows_from(
    answers: list[Answer], source: Source, grids: dict[str, Grid]
) -> tuple[dict[tuple[str, datetime], Row], list[str]]:
    known = {grid.key: grid.id for grid in grids.values() if grid.source == source.id}
    found: dict[tuple[str, datetime], Row] = {}
    faults: list[str] = []
    unknown = set()
    for answer in answers:
        try:
            values = ADAPTERS[source.id].parse(answer)
        except Exception as error:
            faults.append(told(error))
            continue
        for value in values:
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
        faults.append(f"{source.id}: unknown grids {sorted(unknown)}")
    if answers and not found and not faults:
        faults.append(f"{source.id}: no readings in the answer")
    return found, faults


def settle(
    store: Store, source: Source, grids: dict[str, Grid], found: dict[tuple[str, datetime], Row]
) -> tuple[list[Row], int]:
    earliest = min(moment for _, moment in found) - RECHECK
    held = {(row["grid"], row["measured_at"]): row for row in store.readings.since(earliest)}
    arrived = {key: row["received_at"] for key, row in held.items() if row["flag"] == "ok"}
    changed = {
        key: row | {"received_at": arrived.get(key, row["received_at"])}
        for key, row in found.items()
        if key not in held or held[key]["megawatts"] != row["megawatts"]
    }
    by_grid: dict[str, list[Row]] = defaultdict(list)
    for (grid, _), row in (held | changed).items():
        if grids.get(grid) and grids[grid].source == source.id:
            by_grid[grid].append(row)
    settled = []
    edge = earliest + RECHECK - timedelta(minutes=source.interval_minutes) * NEAR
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
            if item.measured_at >= edge and held.get((grid, item.measured_at)) != row:
                settled.append(row)
    return settled, len(changed)


def collect(
    store: Store, web: Web, source: Source, grids: dict[str, Grid], now: datetime, reach: timedelta | None
) -> Row | None:
    mine = {grid.id for grid in grids.values() if grid.source == source.id}
    stored = store.readings.latest("grid")
    latest = {grid: stored.get(grid) for grid in mine}
    runs = [run for run in store.runs.since(now - LONGEST_GAP) if run["source"] == source.id]
    if reach is None and runs and now - runs[-1]["started_at"] < timedelta(minutes=source.ask_minutes):
        return None
    adapter = ADAPTERS[source.id]
    until = reached(latest, adapter.together, bool(runs) and runs[-1]["ok"], now)
    if reach is None and now - until < timedelta(minutes=source.interval_minutes):
        return None
    since = now - reach if reach else max(until - OVERLAP, now - LONGEST_GAP)
    started = time.monotonic()
    run: Row = {
        "source": source.id,
        "started_at": now,
        "ok": False,
        "error": None,
        "new_readings": 0,
        "latest": max((moment for moment in latest.values() if moment), default=None),
    }
    answers: list[Answer] = []
    faults: list[str] = []
    try:
        for answer in adapter.fetch(web, since, now):
            answers.append(answer)
    except Exception as error:
        faults.append(told(error))
    found, unread = rows_from(answers, source, grids)
    faults += unread
    if found:
        settled, run["new_readings"] = settle(store, source, grids, found)
        store.readings.merge(settled, now)
        run["latest"] = max(moment for _, moment in found)
    run["ok"] = not faults
    run["error"] = "; ".join(faults)[:300] or None
    if adapter.raw == "newest":
        store.raw.forget("url", {answer.url for answer in answers})
    store.raw.merge(
        [
            {
                "source": source.id,
                "url": answer.url,
                "received_at": answer.received_at,
                "last_modified": answer.last_modified,
                "sha256": answer.sha256,
                "body": b"" if adapter.raw == "none" else answer.body,
            }
            for answer in answers
        ],
        now,
        keep_first=True,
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
    covered = export.coverage(store, sources, chosen, load_countries(grids), load_yearly(), now)
    export.write(options.data / "countries.json", covered)
    print(
        f"{covered['live_share']:.1%} of world demand is live, {covered['collected_share']:.1%} is collected"
    )
    export.write(options.data / "status.json", export.status(store, wanted, now))
    return 1 if runs and not any(run["ok"] for run in runs) else 0


if __name__ == "__main__":
    sys.exit(main())
