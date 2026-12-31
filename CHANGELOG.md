# Changelog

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
