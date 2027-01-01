import json
import re
import subprocess
import sys
from io import BytesIO
from pathlib import Path

import pyarrow.parquet as pq

from collector.store import READINGS, Row, Store

REPOSITORY = "repos/venkat200709/maalai-live"
CURRENT = "readings/current.parquet"
SNAPSHOT = re.compile(r"(?:BASE: |saved as )([0-9a-f]{40})")


def ask(path: str, *options: str) -> bytes:
    return subprocess.run(
        ["gh", "api", *options, f"{REPOSITORY}/{path}"], check=True, capture_output=True
    ).stdout


def log(job: int) -> str:
    try:
        return ask(f"actions/jobs/{job}/logs").decode()
    except subprocess.CalledProcessError as error:
        print(f"no log of job {job}: {error.stderr.decode().strip()}")
        return ""


def snapshots() -> set[str]:
    found: set[str] = set()
    for page in range(1, 11):
        runs = json.loads(ask(f"actions/workflows/collect.yml/runs?per_page=100&page={page}"))
        for run in runs["workflow_runs"]:
            if run["status"] != "completed":
                continue
            for job in json.loads(ask(f"actions/runs/{run['id']}/jobs"))["jobs"]:
                if job["name"] == "collect":
                    found.update(SNAPSHOT.findall(log(job["id"])))
    return found


def first_arrivals(rows: list[Row], older: list[list[Row]]) -> list[Row]:
    first = {(row["grid"], row["measured_at"]): row["received_at"] for row in rows if row["flag"] == "ok"}
    for held in older:
        for row in held:
            key = row["grid"], row["measured_at"]
            if row["flag"] == "ok" and key in first:
                first[key] = min(first[key], row["received_at"])
    return [
        row | {"received_at": first[key]}
        for row in rows
        if (key := (row["grid"], row["measured_at"])) in first and first[key] < row["received_at"]
    ]


def main() -> None:
    readings = Store(Path(sys.argv[1])).readings
    older = [
        pq.read_table(
            BytesIO(ask(f"contents/{CURRENT}?ref={snapshot}", "-H", "Accept: application/vnd.github.raw")),
            schema=READINGS,
        ).to_pylist()
        for snapshot in sorted(snapshots())
    ]
    start = min(row["measured_at"] for held in older for row in held)
    mended = first_arrivals(readings.since(start), older)
    newest = max(row["measured_at"] for row in readings.read(readings.current))
    readings.merge(mended, newest)
    print(f"{len(mended)} readings have the time of their first arrival again, from {len(older)} snapshots")


if __name__ == "__main__":
    main()
