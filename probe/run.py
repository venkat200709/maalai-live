import base64
import gzip
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

AGENT = "maalai-collector"
client = httpx.Client(
    headers={"User-Agent": f"{AGENT} (+https://github.com/venkat200709/maalai-live)"},
    timeout=60,
    follow_redirects=True,
)
rules = {}


def allowed(url):
    host = urlsplit(url).netloc
    if host not in rules:
        try:
            r = client.get(f"https://{host}/robots.txt")
            print(f"ROBOTS {host} {r.status_code} {r.headers.get('content-type')} {r.text[:300]!r}")
            p = RobotFileParser()
            p.parse(r.text.splitlines() if r.status_code == 200 else [])
            rules[host] = p if r.status_code < 500 else None
        except Exception as e:
            print(f"ROBOTS {host} {type(e).__name__} {str(e)[:100]}")
            rules[host] = None
    return rules[host] is not None and rules[host].can_fetch(AGENT, url)


def get(name, url, keep=60000):
    if not allowed(url):
        print(f"### S {name} NOT-ALLOWED {url}\n")
        return
    try:
        r = client.get(url)
    except Exception as e:
        print(f"### S {name} ERR {type(e).__name__} {str(e)[:120]} {url}\n")
        return
    print(f"### S {name} {r.status_code} {len(r.content)} {r.headers.get('content-type')} {r.url}")
    print(base64.b64encode(gzip.compress(r.content[:keep])).decode())


print("### start")
B = "https://apps.grupoice.com/CenceWeb/data/sen/json/OperacionTiempoReal?fecha="
for i, f in enumerate(["202612312359", "20261231235959", "20261231"]):
    get(f"crt{i}", B + f, 60000)
get("cr_du", "https://apps.grupoice.com/CenceWeb/js/DateUtils.js", 20000)
get("hepco_u", "https://www.hepco.co.jp/using/using.html", 60000)
S = "https://api.statcan.gc.ca/hfed-dehf/sdmx/rest/data/CCEI,DF_HFED_"
get("ccei_nl", S + "NL,1.0/N...DEMAND?startPeriod=2026-12-31T06:00:00&dimensionAtObservation=AllDimensions&format=csv")
get("ccei_yk", S + "YK,1.0/N...TOTAL?startPeriod=2026-12-30T18:00:00&dimensionAtObservation=AllDimensions&format=csv")
