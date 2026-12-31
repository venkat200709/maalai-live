import collections
import glob

import pyarrow.parquet as pq

rows = [r for f in glob.glob("scratch/readings/*.parquet") for r in pq.read_table(f).to_pylist()]
kept = collections.defaultdict(list)
for r in rows:
    kept[r["grid"]].append((r["measured_at"], r["megawatts"], r["flag"]))
for grid, found in sorted(kept.items()):
    found.sort()
    ok = [m for _, m, f in found if f == "ok"]
    print(
        grid,
        len(found),
        found[0][0],
        found[-1][0],
        min(ok),
        max(ok),
        collections.Counter(f for *_, f in found),
    )
    bad = [(str(t), m) for t, m, f in found if f != "ok"][:6]
    print("   ", bad)
    print("   last", [(f"{t:%d %H:%M}", m) for t, m, _ in found[-5:]])
