import sys
from pathlib import Path

import duckdb

ROWS = 167_811_461
KWH = 35539823.307009
ROUNDING = 0.001
SET_ASIDE = 5_560
COLUMNS = "{'home': 'VARCHAR', 'tariff': 'VARCHAR', 'read_at': 'VARCHAR', 'kwh': 'VARCHAR'}"


def main(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    database = duckdb.connect(str(target / "work.duckdb"))
    database.execute("SET preserve_insertion_order = false")
    database.execute(f"""
        CREATE TABLE readings AS
        SELECT trim(home) AS home, trim(tariff) AS tariff,
               strptime(left(read_at, 19), '%Y-%m-%d %H:%M:%S') AS read_at,
               try_cast(trim(kwh) AS DOUBLE) AS kwh,
               strftime(strptime(left(read_at, 19), '%Y-%m-%d %H:%M:%S') - INTERVAL 30 MINUTES,
                        '%Y-%m') AS month
        FROM read_csv('{source}/*.csv', header = true, auto_detect = false, columns = {COLUMNS})
    """)
    missing = database.execute("SELECT count(*) FROM readings WHERE kwh IS NULL").fetchone()
    months = [
        row[0]
        for row in database.execute("SELECT DISTINCT month FROM readings WHERE kwh IS NOT NULL").fetchall()
    ]
    for month in sorted(months):
        database.execute(f"""
            COPY (SELECT DISTINCT home, tariff, read_at AT TIME ZONE 'UTC' AS read_at, kwh FROM readings
                  WHERE month = '{month}' AND kwh IS NOT NULL ORDER BY home, read_at)
            TO '{target}/london-readings-{month}.parquet' (FORMAT parquet, COMPRESSION zstd)
        """)
    found = database.execute(f"""
        SELECT count(*), sum(kwh::DECIMAL(18, 6))::DOUBLE FROM read_parquet('{target}/*.parquet')
    """).fetchone()
    repeated = database.execute(f"""
        SELECT count(*) FROM (SELECT 1 FROM read_parquet('{target}/*.parquet', filename = true)
        GROUP BY filename, home, read_at HAVING count(*) > 1)
    """).fetchone()
    print("rows and kWh", found, "| without a reading", missing, "| repeated", repeated)
    if (
        found is None
        or found[0] != ROWS
        or abs(found[1] - KWH) > ROUNDING
        or missing != (SET_ASIDE,)
        or repeated != (0,)
    ):
        raise SystemExit("this is not the table that Spark built")
    database.close()
    (target / "work.duckdb").unlink()


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
