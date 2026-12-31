from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

STAMP = pa.timestamp("us", tz="UTC")
KEEP_CURRENT = timedelta(days=2)

READINGS = pa.schema(
    [
        ("grid", pa.string()),
        ("measured_at", STAMP),
        ("received_at", STAMP),
        ("megawatts", pa.float64()),
        ("flag", pa.string()),
    ]
)
RAW = pa.schema(
    [
        ("source", pa.string()),
        ("url", pa.string()),
        ("received_at", STAMP),
        ("last_modified", STAMP),
        ("sha256", pa.string()),
        ("body", pa.binary()),
    ]
)
RUNS = pa.schema(
    [
        ("source", pa.string()),
        ("started_at", STAMP),
        ("seconds", pa.float64()),
        ("ok", pa.bool_()),
        ("error", pa.string()),
        ("new_readings", pa.int64()),
        ("latest", STAMP),
    ]
)

Row = dict[str, Any]


class ShrinkError(Exception):
    pass


class Table:
    def __init__(self, folder: Path, schema: pa.Schema, key: tuple[str, ...], when: str) -> None:
        self.folder, self.schema, self.key, self.when = folder, schema, key, when

    @property
    def current(self) -> Path:
        return self.folder / "current.parquet"

    def month(self, moment: datetime) -> Path:
        return self.folder / f"{moment:%Y-%m}.parquet"

    def read(self, path: Path) -> list[Row]:
        return pq.read_table(path, schema=self.schema).to_pylist() if path.exists() else []

    def since(self, moment: datetime) -> list[Row]:
        rows: dict[tuple[Any, ...], Row] = {}
        for path in sorted(self.folder.glob("????-??.parquet")):
            if path.stem >= f"{moment:%Y-%m}":
                rows.update(self.index(self.read(path)))
        rows.update(self.index(self.read(self.current)))
        return sorted((row for row in rows.values() if row[self.when] >= moment), key=self.order)

    def index(self, rows: list[Row]) -> dict[tuple[Any, ...], Row]:
        return {tuple(row[name] for name in self.key): row for row in rows}

    def latest(self, by: str) -> dict[str, datetime]:
        found: dict[str, datetime] = {}
        for path in [*sorted(self.folder.glob("????-??.parquet"))[-2:], self.current]:
            if not path.exists():
                continue
            table = pq.read_table(path, columns=[by, self.when], filters=[("flag", "=", "ok")])
            for row in table.group_by(by).aggregate([(self.when, "max")]).to_pylist():
                moment = row[f"{self.when}_max"]
                found[row[by]] = max(moment, found.get(row[by], moment))
        return found

    def order(self, row: Row) -> tuple[Any, ...]:
        return tuple(row[name] for name in self.key)

    def write(self, path: Path, rows: list[Row], held: int) -> None:
        if len(rows) < held:
            raise ShrinkError(f"{path} would shrink from {held} to {len(rows)} rows")
        path.parent.mkdir(parents=True, exist_ok=True)
        fresh = path.with_suffix(".tmp")
        table = pa.Table.from_pylist(sorted(rows, key=self.order), schema=self.schema)
        pq.write_table(table, fresh, compression="zstd", compression_level=15)
        fresh.replace(path)

    def forget(self, by: str, values: set[Any]) -> None:
        held = self.read(self.current)
        kept = [row for row in held if row[by] not in values]
        if len(kept) < len(held):
            self.write(self.current, kept, 0)

    def merge(self, rows: list[Row], now: datetime, keep_first: bool = False) -> None:
        held = self.index(self.read(self.current))
        merged = self.index(rows) | held if keep_first else held | self.index(rows)
        border = now - KEEP_CURRENT
        by_month: dict[Path, list[Row]] = {}
        recent = []
        for row in merged.values():
            if row[self.when] >= border:
                recent.append(row)
            else:
                by_month.setdefault(self.month(row[self.when]), []).append(row)
        for path, older in by_month.items():
            stored = self.index(self.read(path))
            combined = self.index(older) | stored if keep_first else stored | self.index(older)
            if combined != stored:
                self.write(path, list(combined.values()), len(stored))
        self.write(self.current, recent, 0)


class Store:
    def __init__(self, folder: Path) -> None:
        self.readings = Table(folder / "readings", READINGS, ("grid", "measured_at"), "measured_at")
        self.raw = Table(folder / "raw", RAW, ("source", "url", "sha256"), "received_at")
        self.runs = Table(folder / "runs", RUNS, ("source", "started_at"), "started_at")
