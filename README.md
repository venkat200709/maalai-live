# maalai-live

**See it: [venkat200709.github.io/maalai-live](https://venkat200709.github.io/maalai-live/).** Every flower is one electricity grid. It opens as demand nears that grid's own evening peak, and "Watch the last 24 hours" shows the evening walking around the world.

This repository collects electricity demand from public grid data around the world, about every 15 minutes, and keeps its history. It is the public half of Maalai, a student project on what drives the evening electricity peak.

- `sources/grids.yaml` records every grid: where its number comes from, what "demand" includes there, and its licence.
- `sources/countries.csv` lists every country and inhabited territory with its newest yearly demand and the grids collected there. `tools/countries.py` rebuilds it. `sources/yearly.csv` holds what each grid metered in the newest year of which at least nine tenths are held, which gives the share of a country that is read here. `tools/yearly.py` rebuilds that one.
- `collector/` holds one adapter per source. One broken source never stops the others.
- `samples/` holds one recorded answer per source, which the tests read.
- `sources/missing.yaml` says for every other country why it has no live feed here.
- `site/` holds the pages of the public site as they were built, without readings. The workflow `pages` puts the newest readings beside them, publishes both, and then uses the published site as a visitor does. It also runs after every collection, so the page reads files of its own address that are never older than the last run. The newest headline is written into the page at the same moment, so it stands there before any script runs. The pages and the programs in `tools/*.mjs` are built in the product's own repository.
- `tools/journeys.mjs` uses the site as a visitor does, in Chrome, Firefox and WebKit. `tools/access.mjs` checks the rules of WCAG 2.2 that a machine can check, and `tools/listen.mjs` uses the site with the screen reader NVDA on Windows (workflow `listen`).
- `docs/runbooks/source-broken.md` says what to do when a source stops. A daily workflow checks every source and fails, with a reason, when one has gone silent.
- The [`data` branch](../../tree/data) holds the readings in monthly Parquet files, the raw answers beside them, `world.json` with the last 36 days on a 30-minute step, `countries.json` and `status.json`.
- `sources/history.yaml` lists 16 sources of past years, and `tools/history.py` fetches them. A file that a site gives only to people is downloaded by hand and lies in `sources/by-hand`. The workflow `history` puts the result into the release [`grid-history`](../../releases/tag/grid-history).
- [Releases](../../releases) keep the source files of the household data, each with its checksum, and a clean copy of the London table. `tools/clean_london.py` builds that copy and refuses to publish it unless its rows and kWh equal the totals of the Spark lakehouse.

The collected numbers are the demand of whole grids, industry included. They are not household demand.

What each grid includes is quoted or summarised from the page named beside it in `includes_url`. Where the source does not say, the record says so. The `rooftop_solar` level (low, moderate, high) is this project's own rough grading, not a figure from any source.

## Run it

```
pip install -e '.[dev]'
pytest
python -m collector.run --data data
python -m collector.run --data data --days 35
```

The site, with the newest readings: `tools/site.sh`, then `npm install --no-save playwright-core` and `node tools/journeys.mjs site`, which opens the pages and tries them out.

## Credits

Each source keeps its own licence and credit line, listed in `sources/grids.yaml` and, for past years, in `sources/history.yaml`. The code is under the Apache License 2.0.

- Contains BSC information that is available from Elexon at no charge and which is licensed under the Elexon Public Data Licence
- Data from the California ISO
- Source AEMO
- Taiwan Power Company, Open Government Data License 1.0
- RTE, éCO2mix, Licence Ouverte 2.0
- ONS, Dados Abertos, CC BY 4.0
- Source: U.S. Energy Information Administration
- Energy-Charts / Fraunhofer ISE, original data ENTSO-E
- Bundesnetzagentur | SMARD.de
- Source: Energinet (www.energidataservice.dk)
- Hydro-Québec, CC BY-NC 4.0
- Copyright Alberta Electric System Operator, used for a non-commercial student project
- Copyright © 2004-2026 Independent Electricity System Operator, all rights reserved. This information is subject to the Terms of Use set out in the IESO's website (www.ieso.ca)
- EDF SEI, Open Data, Licence Ouverte 2.0
- ADME, Datos Abiertos
- Electricity Authority of New Zealand, CC BY 4.0
- Canadian Centre for Energy Information, High-Frequency Electricity Data. This is a copy of the version available at https://energy-information.canada.ca
- Grupo ICE, DOCSE, curva de demanda del SEN, CC BY-SA 4.0. Readings of Costa Rica taken from this repository must be shared under the same licence
- XM, SiMEM, demanda real nacional
- The homes behind the thread, the findings and "Your home": UK Power Networks, Low Carbon London, CC BY 4.0
- The sample home and the sizes of its loads: G. Hébrail and A. Bérard, Individual Household Electric Power Consumption, UCI Machine Learning Repository, CC BY 4.0
- Weather behind the findings: Open-Meteo, CC BY 4.0
- Yearly demand by country: Ember, CC BY 4.0, through Our World in Data
- Places of countries: Natural Earth, public domain
