import base64, gzip, io, json, re, zipfile, csv
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import httpx
A="maalai-collector/0.1 (+https://github.com/venkat200709/maalai-live)"
C=httpx.Client(timeout=60,follow_redirects=True,headers={"User-Agent":A,"Accept-Encoding":"gzip"})
now=datetime.now(UTC)
def get(u,p=None):
    try:
        r=C.get(u,params=p); return r.status_code,r.content,r.headers,str(r.url)
    except Exception as e: return 0,repr(e).encode(),{},u
def z(b): return base64.b64encode(gzip.compress(b)).decode()
def sample(n,u,p=None):
    s,b,h,x=get(u,p); return f"### S {n} {s} {len(b)} {h.get('last-modified')} {h.get('content-type')} {x}\n{z(b) if s==200 and len(b)<400000 else b[:300]!r}"
def owid():
    s,b,h,x=get("https://catalog.ourworldindata.org/energy/owid_energy/owid_energy.csv")
    if s!=200: s,b,h,x=get("https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv")
    rows=list(csv.DictReader(io.StringIO(b.decode()))); out=[]
    for r in rows:
        if int(r["year"])>=2015: out.append({k:r.get(k) for k in("country","iso_code","year","electricity_demand","electricity_demand_twh","electricity_generation","electricity_generation_twh","net_elec_imports","population")})
    return f"### S owid {s} {len(b)} {h.get('last-modified')} x {x}\n{z(json.dumps([list(rows[0]),out]).encode())}"
def intl():
    s,b,h,x=get("https://www.eia.gov/opendata/bulk/INTL.zip"); out=[]
    if s==200:
        a=zipfile.ZipFile(io.BytesIO(b))
        for l in a.open(a.namelist()[0]):
            if b'"INTL.2-2-' in l and b'-BKWH.A"' in l:
                d=json.loads(l); out.append([d["series_id"],d["name"],d.get("iso3166"),d.get("geography"),d["data"][:4]])
    return f"### S intl {s} {len(b)} {h.get('last-modified')} x {x}\n{z(json.dumps(out).encode())}"
B="https://www.emi.ea.govt.nz/Wholesale/Datasets/"
yr=now-timedelta(days=now.weekday())
D=[("nz1",B+"Metered_data"),("nz2",B+"DispatchAndPricing/DispatchEnergyPrices"),("nz3",B+"Metered_data/Grid_export"),("nz4",B+"Volumes"),("nz5",B+"DispatchAndPricing/NodalPricesAndVolumes"),("nz6",B+"DispatchAndPricing/CaseFiles"),
("occ_js","https://web-kohyo.occto.or.jp/kks-web-public/assets/js/KKSAS002.js"),("occ_home","https://web-kohyo.occto.or.jp/kks-web-public/"),("occ_dl","https://web-kohyo.occto.or.jp/kks-web-public/download"),("occ_notice","https://web-kohyo.occto.or.jp/kks-web-public/notice"),("occ_map","https://www.occto.or.jp/sitemap/index.html"),("occ_robots","https://web-kohyo.occto.or.jp/robots.txt"),
("ema","https://www.ema.gov.sg/resources/statistics/half-hourly-system-demand-data"),("ema_t","https://www.ema.gov.sg/terms-of-use"),
("uyh","https://pronos.adme.com.uy/gpf.php"),("adme_terms","https://www.adme.com.uy/"),
("simem","https://www.simem.co/backend-files/api/PublicData?startDate=2026-12-01&endDate=2026-12-31&datasetId=e007fb"),
("ieso","https://www.ieso.ca/en/Terms-of-Use"),("ieso_dir","https://reports-public.ieso.ca/public/RealtimeTotals/"),
("ec_dk","https://www.energy-charts.info/charts/power/data/dk/week_2026_53.json")]
P=[("enet","https://api.energidataservice.dk/dataset/ElectricityProdex5MinRealtime",{"start":"2026-12-30T12:00","end":"2026-12-30T18:00","timezone":"utc","sort":"Minutes5UTC"}),
("eia_ciso","https://www.eia.gov/electricity/930-api/region_data/series_data",[("type[0]","D"),("respondent[0]","CISO"),("start","12292026 00:00:00"),("end","12302026 18:00:00"),("frequency","hourly"),("timezone","UTC"),("limit","10000"),("offset","0")])]
def uy():
    s,b,h,x=get("https://pronos.adme.com.uy/gpf.php"); out=[]
    for m in re.findall(r"/cache/[^'\"]+\.ods",b.decode("utf-8","replace"))[:2]:
        out.append(sample("uy"+m[-9:-4],"https://pronos.adme.com.uy"+m))
    return "\n".join(out) or "### S uy none 0"
with ThreadPoolExecutor(14) as e:
    fs=[e.submit(sample,n,u) for n,u in D]+[e.submit(sample,*p) for p in P]+[e.submit(owid),e.submit(intl),e.submit(uy)]
    for f in fs:
        try: print(f.result(),flush=True)
        except Exception as x: print("### S err 0",repr(x))
