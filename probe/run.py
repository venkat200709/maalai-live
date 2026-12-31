import base64
import gzip
import json
import subprocess
import sys
from pathlib import Path

import httpx

sys.path.insert(0, ".")
from collector.config import load
from collector.store import Store

out = Path("/tmp/x")
out.mkdir(exist_ok=True)
sources, grids = load()
new = [
    "eia",
    "energy_charts",
    "smard",
    "energinet",
    "hydroquebec",
    "aeso",
    "ieso",
    "aemo_wa",
    "edf",
    "adme",
    "emi",
]
print("### S run 200")
for days in (["--days", "14"], []):
    r = subprocess.run(
        [sys.executable, "-m", "collector.run", "--data", str(out), "--sources", *new, *days],
        capture_output=True,
        text=True,
    )
    print(r.stdout[-6000:], r.stderr[-3000:])
rows = {}
from datetime import UTC, datetime, timedelta

for x in Store(out).readings.since(datetime.now(UTC) - timedelta(days=20)):
    rows.setdefault(x["grid"], []).append(x)
for key, grid in grids.items():
    if grid.source in new:
        v = rows.get(key, [])
        ok = [x for x in v if x["flag"] == "ok"]
        bad = [x for x in v if x["flag"] != "ok"]
        print(
            key,
            len(ok),
            len(bad),
            ok and (ok[-1]["measured_at"].strftime("%d %H:%M"), round(ok[-1]["megawatts"])),
            ok and (round(min(x["megawatts"] for x in ok)), round(max(x["megawatts"] for x in ok))),
            [(x["measured_at"].strftime("%d %H:%M"), round(x["megawatts"]), x["flag"]) for x in bad[:2]],
        )
print(subprocess.run(["du", "-ab", str(out)], capture_output=True, text=True).stdout)
C = httpx.Client(timeout=40, follow_redirects=True, headers={"User-Agent": "maalai-collector/0.1"})
for n, u in {
    "p_eia": "https://www.eia.gov/electricity/gridmonitor/about",
    "p_ec": "https://www.energy-charts.info/sources.html",
    "p_ecf": "https://www.energy-charts.info/faqs.html",
    "p_sm": "https://www.smard.de/page/en/wiki-article/5884/205528",
    "p_ie": "https://www.ieso.ca/en/Power-Data/Demand-Overview/Real-time-Demand-Reports",
    "p_en": "https://www.energidataservice.dk/tso-electricity/ElectricityProdex5MinRealtime",
    "p_edf": "https://opendata-reunion.edf.fr/datasets/prod-electricite-temps-reel-974",
    "p_enm": "https://api.energidataservice.dk/meta/dataset/ElectricityProdex5MinRealtime",
    "p_wa": "https://data.wa.aemo.com.au/",
    "p_eiac": "https://www.eia.gov/about/copyrights_reuse.php",
}.items():
    try:
        r = C.get(u)
        print(f"### S {n} {r.status_code} {r.url}\n" + base64.b64encode(gzip.compress(r.content[:400000])).decode())
    except Exception as e:
        print(f"### S {n} 0 {e!r}\n-")
