# maalai-live

Collects electricity demand from public grid data around the world, about every 15 minutes, and keeps its history. It is the public half of Maalai, a student project on what drives the evening electricity peak.

- `sources/grids.yaml` records every grid: where its number comes from, what "demand" includes there, and its licence.
- `collector/` holds one adapter per source. One broken source never stops the others.
- `samples/` holds one recorded answer per source, which the tests read.
- `docs/runbooks/source-broken.md` says what to do when a source stops. A daily workflow checks every source and fails, with a reason, when one has gone silent.
- The [`data` branch](../../tree/data) holds the readings in monthly Parquet files, the raw answers beside them, `world.json` with the last 36 days on a 30-minute step, and `status.json`.

These numbers are the demand of whole grids, industry included. They are not household demand.

What each grid includes is quoted or summarised from the page named beside it in `includes_url`. Where the source does not say, the record says so. The `rooftop_solar` level (low, moderate, high) is this project's own rough grading, not a figure from any source.

## Run it

```
pip install -e '.[dev]'
pytest
python -m collector.run --data data
python -m collector.run --data data --days 35
```

## Credits

Each source keeps its own licence and credit line, listed in `sources/grids.yaml`. The code is under the Apache License 2.0.

- Contains BSC information that is available from Elexon at no charge under the Elexon Public Data Licence
- Data from the California ISO
- Source AEMO
- Taiwan Power Company, Open Government Data License 1.0
- RTE, éCO2mix, Licence Ouverte 2.0
- ONS, Dados Abertos, CC BY 4.0
