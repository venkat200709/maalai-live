import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from collector.config import Source, load

SILENT = timedelta(hours=6)
BEHIND = 12
RUNBOOK = "https://github.com/venkat200709/maalai-live/blob/main/docs/runbooks/source-broken.md"


def age(stamp: str | None, now: datetime) -> timedelta | None:
    return now - datetime.fromisoformat(stamp) if stamp else None


def problems(report: dict[str, Any], sources: dict[str, Source], now: datetime) -> list[str]:
    found = []
    written = age(report["generated_at"], now)
    if written is None or written > SILENT:
        found.append(f"the collector itself has not finished a run since {report['generated_at']}")
    for key, source in sources.items():
        state = report["sources"].get(key)
        if state is None:
            if source.republish:
                found.append(f"{key} has never been collected")
            continue
        success = age(state["last_success"], now)
        reading = age(state["latest_reading"], now)
        allowed = max(SILENT, timedelta(minutes=source.interval_minutes) * BEHIND)
        if success is None or success > allowed:
            found.append(f"{key} last answered well at {state['last_success']}: {state['last_error']}")
        elif reading is None or reading > allowed + timedelta(hours=source.late_hours):
            found.append(f"{key} answers, but its newest reading is from {state['latest_reading']}")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(prog="health")
    parser.add_argument("--status", type=Path, required=True)
    options = parser.parse_args()
    sources, _ = load()
    found = problems(json.loads(options.status.read_text(encoding="utf-8")), sources, datetime.now(UTC))
    for problem in found:
        print(f"::error::{problem}")
    print(f"What to do: {RUNBOOK}" if found else "Every source is healthy.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
