# A source has stopped

The daily `health` workflow fails and names each source that has been silent for more than six hours, or for more than twelve of its own intervals if that is longer. The other sources keep collecting meanwhile.

## Find out which case it is

Read the message in the failed run, then `last_error` for that source in `status.json` on the `data` branch.

| Message | Likely cause | What to do |
| --- | --- | --- |
| `HTTP 403` or `HTTP 429` | Too many requests | Wait a day. If it stays, ask for less at a time in the adapter (`MOST` and `PAUSE` for AEMO). Never route around a block. |
| `HTTP 404` or `HTTP 5xx` for days | The address moved | Find the new address on the source's own site and change `sources/grids.yaml` and the adapter. |
| The answer has another shape | The format changed | Save the new answer in `samples/`, change `parse` until the test on it passes. |
| `unknown grids` | The source added or renamed an area | Add the area to `sources/grids.yaml`, or map its new name. |
| Answers, but the newest reading is old | The source itself stands still | Nothing. The site already shows the grid as out of date. |
| The collector itself has not finished a run | The chain of runs broke and GitHub's schedule did not restart it | Open Actions, `collect`, and press Enable workflow or Run workflow. |

## How the collector keeps its rhythm

GitHub drops most starts of a 15-minute schedule. In its first 13 hours it made 2 of about 50. So each run waits 12 minutes and then asks for the next one, unless one is already waiting. The schedule only restarts a broken chain. The concurrency group allows one run and one waiting run, so the chain cannot multiply.

The wait holds a small machine, which costs nothing while this repository is public. If the repository ever becomes private, remove the job `next` first. To stop collecting, open Actions, `collect`, and press Disable workflow.

## After the repair

Run `collect` by hand. It starts when the present run has finished its wait. The next good run fills the gap by itself, up to 30 days back, where the source keeps its past. Taiwan offers only the current value, so its gap stays a gap. For a longer hole, run `collect` with `days` set to its length.

## If the `data` branch is ever lost

The workflow stops instead of starting an empty history. Restore the branch from the last green run's commit, which the run's log names, or create an empty `data` branch by hand and run `collect` with `days` set to 35.
