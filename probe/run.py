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


S = "https://api.statcan.gc.ca/hfed-dehf/sdmx/rest/"
print("### start")
for p in ["BC", "SK", "MB", "NB", "NS", "PE", "NL", "YK", "NT", "NU"]:
    get("sc_" + p, S + f"data/CCEI,DF_HFED_{p},1.0/N...?lastNObservations=3&dimensionAtObservation=AllDimensions&format=csv", 40000)
get("cc_page", "https://energy-information.canada.ca/en/resources/high-frequency-electricity-data", 200000)
get("cc_terms", "https://www.canada.ca/en/transparency/terms.html", 200000)
get("ice_open", "https://www.grupoice.com/wps/portal/ICE/Transparencia/datos-abiertos", 300000)
get("lk_page", "https://gendata.pucsl.gov.lk/generation-profile", 60000)
get("ember", "https://files.ember-energy.org/public-downloads/generation/outputs/release_generation_monthly_global.csv", 500)
allowed("https://occtonet3.occto.or.jp/")
