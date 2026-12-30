import base64, gzip, io, json, re, sys, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import httpx
A="maalai-collector/0.1 (+https://github.com/venkat200709/maalai-live)"
C=httpx.Client(timeout=40,follow_redirects=True,headers={"User-Agent":A,"Accept-Encoding":"gzip"})
now=datetime.now(UTC)
def f(d,s): return d.strftime(s)
def get(u,p=None):
    try:
        r=C.get(u,params=p); return r.status_code,r.content,r.headers,str(r.url)
    except Exception as e: return 0,repr(e).encode(),{},u
def sample(n,u,p=None):
    s,b,h,x=get(u,p); return f"### S {n} {s} {len(b)} {h.get('last-modified')} {h.get('content-type')} {x}\n{base64.b64encode(gzip.compress(b)).decode() if s==200 and len(b)<1500000 else b[:300]!r}"
def text(n,u,pat=None,k=2500,p=None):
    s,b,h,x=get(u,p); t=b.decode('utf-8','replace')
    if pat=="html": t=re.sub(r'(?s)<(script|style).*?</\1>|<[^>]+>',' ',t); t=re.sub(r'\s+',' ',t)
    elif pat: t="\n".join(sorted({m if isinstance(m,str) else str(m) for m in re.findall(pat,t)}))
    return f"### T {n} {s} {len(b)} {x}\n{t[:k]}"
eia="https://www.eia.gov/electricity/930-api/region_data/series_data"
w=now-timedelta(days=now.weekday()); 
jobs=[]
def S(*a,**k): jobs.append((sample,a,k))
def T(*a,**k): jobs.append((text,a,k))
S("eia",eia,[("type[0]","D")]+[(f"respondent[{i}]",r) for i,r in enumerate(["PJM","ERCO","HST"])]+[("start",f(now-timedelta(hours=8),"%m%d%Y %H:00:00")),("end",f(now,"%m%d%Y %H:00:00")),("frequency","hourly"),("timezone","UTC"),("limit","10000"),("offset","0")])
S("eiaops","https://www.eia.gov/electricity/930-api/respondents/data",{"type[0]":"BA"})
S("ec_xk","https://www.energy-charts.info/charts/power/data/xk/week_2026_53.json")
S("ec_ee","https://www.energy-charts.info/charts/power/data/ee/week_2026_53.json")
S("smard_index","https://www.smard.de/app/chart_data/410/LU/index_quarterhour.json")
S("energinet","https://api.energidataservice.dk/dataset/ElectricityProdex5MinRealtime",{"limit":"12","sort":"Minutes5UTC DESC"})
S("hq","https://donnees.hydroquebec.com/api/explore/v2.1/catalog/datasets/demande-electricite-quebec/records",{"limit":"100","order_by":"date"})
S("wa_day",f"https://data.wa.aemo.com.au/public/market-data/wemde/operationalDemandWithdrawal/dailyFiles/OperationalDemandAndWithdrawal_{f(now-timedelta(days=3),'%Y-%m-%d')}.json")
S("wa_now","https://data.wa.aemo.com.au/public/market-data/wemde/operationalDemandWithdrawal/realTime/OperationalDemandAndWithdrawalEstimate.json")
T("wa_dir","https://data.wa.aemo.com.au/public/market-data/wemde/operationalDemandWithdrawal/dailyFiles/",r'OperationalDemandAndWithdrawal_[\d-]+\.json')
S("aeso","http://ets.aeso.ca/ets_web/ip/Market/Reports/CSDReportServlet")
for n,h,d in [("re","reunion","prod-electricite-temps-reel-974"),("gp","guadeloupe","mix-temps-reel-guadeloupe"),("mq","martinique","production-delectricite-par-filiere-en-temps-reel-martinique"),("gf","guyane","production-d-electricite-par-filiere-en-temps-reel-guyane"),("co","corse","production-delectricite-par-filiere-en-temps-reel")]:
    b=f"https://opendata-{h}.edf.fr/data-fair/api/v1/datasets/{d}"
    S("edf_"+n,b+"/lines",{"size":"4","sort":"-date"})
    T("edfmeta_"+n,b,r'"license":\{[^}]*\}|"key":"[^"]*"|"timeZone":"[^"]*"|"dataUpdatedAt":"[^"]*"')
s,b,h,x=get("https://www.smard.de/app/chart_data/410/LU/index_quarterhour.json")
try:
    ts=json.loads(b)["timestamps"][-1]
    for r in ("DE","AT","LU"): S("smard_"+r,f"https://www.smard.de/app/chart_data/410/{r}/410_{r}_quarterhour_{ts}.json")
except Exception as e: print(e)
T("ieso_terms","https://www.ieso.ca/en/Terms-of-Use","html",9000)
T("occto","https://web-kohyo.occto.or.jp/kks-web-public/",r'(?:href|src|action|url)[=:]\s*"[^"]+"')
T("occto_policy","https://www.occto.or.jp/",r'<a[^>]*href="([^"]*(?:policy|site|terms|kiyaku)[^"]*)"')
T("occto_sitepolicy","https://www.occto.or.jp/sitepolicy.html","html",4000)
T("ema","https://www.ema.gov.sg/resources/statistics/half-hourly-system-demand-data",r'https?://[^"\s]+(?:xls|xlsx|csv|zip)[^"\s]*')
T("ema_terms","https://www.ema.gov.sg/terms-of-use","html",5000)
T("nz_emi","https://www.emi.ea.govt.nz/Wholesale/Datasets",r'href="([^"]+)"',4000)
T("nz_emi2","https://www.emi.ea.govt.nz/Wholesale/Datasets/DispatchAndPricing",r'href="([^"]+)"',4000)
T("nz_emi3","https://www.emi.ea.govt.nz/Wholesale/Datasets/MappingsAndGeospatial",r'href="([^"]+)"',500)
T("uy","https://pronos.adme.com.uy/gpf.php",r'href="?([^">\s]+)',3000)
T("simem","https://www.simem.co/backend-files/api/PublicData",None,800,{"startDate":f(now-timedelta(days=8),"%Y-%m-%d"),"endDate":f(now,"%Y-%m-%d"),"datasetId":"e007fb"})
T("simem_terms","https://www.simem.co/",r'(?:href|src)="[^"]+"',2000)
T("manifest","https://www.eia.gov/opendata/bulk/manifest.txt",r'https?[^"]*INTL[^"]*|"INTL[^}]*',800)
S("owid","https://raw.githubusercontent.com/owid/energy-data/master/README.md")
with ThreadPoolExecutor(12) as e:
    for r in e.map(lambda j:j[0](*j[1],**j[2]),jobs): print(r,flush=True)
