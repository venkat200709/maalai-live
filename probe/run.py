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
get("cr15", "https://apps.grupoice.com/CenceWeb/data/sen/json/DemandaMW?intervalo=15&inicio=20261230&fin=20270101", 60000)
get("cr_csv", "https://apps.grupoice.com/CenceWeb/data/sen/csv/DemandaMW?intervalo=15&inicio=20261230&fin=20270101", 60000)
get("cr_long", "https://apps.grupoice.com/CenceWeb/data/sen/csv/DemandaMW?intervalo=15&inicio=20261125&fin=20270101", 20000)
get("co", "https://www.simem.co/backend-files/api/PublicData?startDate=2026-12-20&endDate=2026-12-30&datasetId=14fabb", 60000)
get("mx_terms", "https://www.gob.mx/terminos", 200000)
get("mx_open", "https://www.cenace.gob.mx/Paginas/Publicas/TerminosCondiciones.aspx", 100000)
get("hepco_u", "https://www.hepco.co.jp/network/using/index.html", 60000)
get("tohoku_i", "https://nw.tohoku-epco.co.jp/sitepolicy/index.html", 60000)
get("tohoku_g", "https://setsuden.nw.tohoku-epco.co.jp/graph.html", 60000)
get("hepco_g", "https://denkiyoho.hepco.co.jp/area_forecast.html", 60000)
