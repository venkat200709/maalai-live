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
get("cr_js", "https://apps.grupoice.com/CenceWeb/files/file-js/util.common.Utils.js", 60000)
import re
from datetime import datetime, timedelta
now = datetime(2026, 12, 31, 23, 59, 59)
B = "https://apps.grupoice.com/CenceWeb/data/sen/json/OperacionTiempoReal?fecha="
for i, f in enumerate(["%Y-%m-%d %H:%M:%S", "%Y%m%d%H%M%S.000", "%Y-%m-%dT%H:%M:%S", "%Y%m%d %H%M", "%d/%m/%Y %H:%M"]):
    r = client.get("https://apps.grupoice.com/CenceWeb/data/sen/json/OperacionTiempoReal", params={"fecha": now.strftime(f)})
    print(f, r.status_code, len(r.content), r.text[:300].replace("\n", " "))
    if r.status_code == 200:
        print(r.text[-900:].replace("\n", " "))
        break
t = client.get("https://www.hepco.co.jp/using/using.html").text
print(re.findall(r'<a[^>]+href="([^"]+)"[^>]*>([^<]{2,40})', t)[-25:])
