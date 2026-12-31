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


import collections
import json
import re

print("### start")
U = "https://www.simem.co/backend-files/api/PublicData"
for a, b in [("2026-11-25", "2026-12-04"), ("2026-12-24", "2026-12-31")]:
    r = client.get(U, params={"startDate": a, "endDate": b, "datasetId": "14fabb"})
    recs = r.json()["result"]["records"]
    print(a, r.status_code, len(r.content), len(recs), r.elapsed)
    print(collections.Counter((x["FechaHora"][:10], x["Version"]) for x in recs))
    print(collections.Counter((x["TipoMercado"], x["UnidadMedida"], x["CodigoVariable"], x["CodigoDuracion"]) for x in recs))
    h = collections.defaultdict(float)
    for x in recs:
        h[x["FechaHora"], x["Version"]] += x["Valor"]
    last = max(k[0][:10] for k in h)
    print([(k[0][11:13], round(v / 1000)) for k, v in sorted(h.items()) if k[0][:10] == last])
    keys = collections.Counter((x["CodigoSICAgente"], x["TipoMercado"], x["FechaHora"], x["Version"]) for x in recs)
    print("doubles", sum(v > 1 for v in keys.values()), "missing values", sum(x["Valor"] is None for x in recs))
get("hepco_l", "https://www.hepco.co.jp/using/index.html", 60000)
get("hepco_s", "https://www.hepco.co.jp/", 200000)
get("tohoku", "https://nw.tohoku-epco.co.jp/", 200000)
get("cr_curve", "https://apps.grupoice.com/CenceWeb/paginas/CurvaDemanda.html", 100000)
get("ice_stat", "https://www.grupoice.com/wps/portal/ICE/Transparencia/datos-abiertos/da-estadisticas", 400000)
