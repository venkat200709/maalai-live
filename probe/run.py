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
S = "https://api.statcan.gc.ca/hfed-dehf/sdmx/rest/data/CCEI,DF_HFED_"
for p, k in [("NB", "DEMAND"), ("NS", "LOAD"), ("PE", "ON_ISL_LOAD"), ("NL", "DEMAND"), ("YK", "TOTAL")]:
    get("c_" + p, S + f"{p},1.0/N...{k}?startPeriod=2026-12-29&dimensionAtObservation=AllDimensions&format=csv", 400000)
get("ice_stat", "https://www.grupoice.com/wps/portal/ICE/Transparencia/datos-abiertos/da-estadisticas", 400000)
get("cr", "https://apps.grupoice.com/CenceWeb/data/sen/json/DemandaMW?inicio=20261229&fin=20261231", 60000)
get("cr_home", "https://apps.grupoice.com/CenceWeb/", 60000)
get("lk", "https://gendata.pucsl.gov.lk/api/actual-system-dispatch", 20000)
get("ph", "https://www.ngcp.ph/operations", 200000)
get("kz", "https://korem.kz/en/news/planovye-i-fakticheskie-znacheniya-generacii-i-potrebleniya-subektov-bre", 200000)
get("simem", "https://www.simem.co/", 200000)
get("gt", "https://wl12.amm.org.gt/GraficaPW/graficaCombustible?dt=30/12/2026", 30000)
get("pr", "https://operationdata.prepa.pr.gov/dataSource.js", 30000)
get("fo", "https://www.sev.fo/api/realtimemap/now", 30000)
get("pa", "https://sitr.cnd.com.pa/m/pub/data/sin.json", 400000)
get("mx", "https://www.cenace.gob.mx/GraficaDemanda.aspx", 100000)
get("hepco", "https://www.hepco.co.jp/network/index.html", 100000)
get("tohoku", "https://nw.tohoku-epco.co.jp/", 200000)
get("okiden", "https://www.okiden.co.jp/", 200000)
