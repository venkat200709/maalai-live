# Changelog

## 2027-01-01

Fixed

- The workflow `pages` always publishes the pages of the newest `main`. A collection that had started before a merge published the older pages again a few seconds after the new ones. The journeys now wait until the published page is the newest one.
- A corrected reading keeps the time of its first arrival. Before, the correction overwrote it, and a grid whose source corrects its numbers looked as if it had been out of date. `tools/arrivals.py` mends what was stored before from older snapshots of the `data` branch: start `collect` by hand with `arrivals`.
- A yearly figure of zero, as Ember gives for Niue, is no longer taken for a missing one.

Added

- `world.json` lists the `silences` of the collector, and `live_then` has a point for each half hour before a source was first read.
- `countries.json` gives with `read_year` the year on which the share of a country rests.
- The records of Alberta and Ontario say that showing them is our reading of terms that do not speak of passing data on.
- `world.json` and `now.json` carry `watched_from` and, for each grid, `live_then`: for each half hour since then one sign that says how many half hours old the newest reading was that had arrived (0 to 9, then a to z), or a dash when the grid was out of date. `now.json` also gives the share of half hours in which a grid was live.
- `now.json` counts in `kept` how often the highest demand of the day fell in the evening over 28 days, and how many evenings climbed and did not come down again.
- A year of a grid counts from nine tenths of its hours, before 97%. This adds Cyprus to `sources/yearly.csv`.
- `status.json` counts the silences of more than an hour and their hours.
- A source can carry `as_published`: each half hour then holds its last published value instead of a mean. Set for Alberta, Ontario and the Canadian centre, whose terms speak of copies. `remark` tells visitors what else we do to its numbers, or what its licence page leaves open.
- `now.json` holds `kept`: how often a live peak came too early in the last weeks, and what share still held half an hour to three hours later.
- `sources/yearly.csv` and `tools/yearly.py`: what each grid metered in its newest whole year, from the release `grid-history`. The share of a country now rests on it. Before, a country whose grids cover its whole area counted as 100%.
- `status.json` tells since when each source is visited, and when the collector was silent for longest.
- `sources/missing.yaml` keeps places apart whose operators stand in a public list and were not read yet.
- The public site: the World screen with its garland and the replay of the last 24 hours, "Clock or sun?", the Spark lab and Sources. The workflow `pages` publishes it after every collection, with the readings as files of the same address, and browser journeys try the published pages.
- `sources/missing.yaml`: for every country and territory without a public live feed here, why. `countries.json` carries the reason as `missing`, and lists under `grids` only what the run collected.

Changed

- Grids named after a city stand in that city on the map.
- The credit line of the U.S. Energy Information Administration carries the month, as the agency asks, and the licence link of Hydro-Québec opens the licence itself.
- Names of grids put the wider area in brackets: "Seattle (Washington)" instead of "Seattle, Washington".
- The credit line of Elexon is the one its licence asks for, and the record says where that licence is tied to the interface.

## 2026-12-31

Added

- Adapters for Panama, Guatemala, Puerto Rico and the Faroe Islands, 124 grids in all. Their terms of use are not clear, so like India's they are collected in a private repository and never published here.
- Three more sources and seven grids: Costa Rica live, Colombia five to six days late, and New Brunswick, Nova Scotia, Prince Edward Island, Newfoundland and Yukon through Canada's official energy data service.
- Eleven sources and 99 grids: 51 operators in the United States, 34 countries in Europe besides France and Great Britain, Denmark by zone, Ontario, Quebec, Alberta, Uruguay, New Zealand by island, Western Australia, Corsica and four French overseas territories.
- `sources/countries.csv`: 238 countries and territories. 214 carry Ember's newest yearly demand with its year, the others say that no figure was found.
- `countries.json` on the data branch: for each country, its yearly demand, its newest reading and how much of its demand is collected and live. The totals give the share of world demand.
- India's past demand from January 2024 to June 2025, CC BY 4.0. Its file was downloaded by hand, because Mendeley Data refuses programs.
- The workflow `history` can add one source to the release and leave the others as they are.
- `sources/history.yaml` and `tools/history.py`: past years of demand by hour or half hour, from 15 sources, each with its licence, credit line and years. The workflow `history` keeps them as the release file `grid-history`. The nine areas of Japan are stored as shares of their yearly mean, without megawatts.
- `ask_minutes`, the least time between two visits to a source, and `late_hours`, how late a source publishes by nature.

Changed

- The credit lines of the past demand of Taiwan and Thailand name their creators, as CC BY asks.
- The licence of Energinet is named as its own free one of 23 May 2017. It was wrongly listed as CC BY 4.0. Its credit line stays as it was.
- A mean over a whole hour now fills both half hours of the common step.
- One address that fails no longer stops the other addresses of the same source.
- Files that grow are kept once as raw data. Very large files that stay online leave only their fingerprint.

## 2026-12-30

Added

- Collector for seven sources on four continents, with recorded answers for every adapter.
- Daily health check that names each silent source, and a runbook for it.
- Each run asks for the next one, because GitHub started only 2 of about 50 scheduled runs in the first 13 hours.
- For each grid, the page that says what its number includes.

Fixed

- A failed look at the `data` branch can no longer be mistaken for a missing one, which would have replaced the history with an empty tree. The run now stops.
- Outages longer than two days are filled afterwards, up to 30 days back. Before, the hole stayed.
- One late grid no longer hides behind a prompt one of the same source.
- One unreadable answer, or an area nobody has seen before, no longer costs the readings around it.
- California's file is given the right day around midnight.
- A rejected spike stays rejected when later runs no longer see the readings before it.
- Raw answers keep the time at which they first arrived.
- An answer that trickles in is given up after 90 seconds in total.
