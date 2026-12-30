import httpx, json, re, datetime as d, html
A={"User-Agent":"maalai-collector/0.1 (+https://github.com/venkat200709/maalai-live)"}
c=httpx.Client(headers=A,timeout=30,follow_redirects=True)
B="https://www.energy-charts.info/charts/power/"
m=c.get(B+"manifest.json").json()
p=[x for x in m["patterns"] if x["template"].startswith("data/{dir}/week_{n1}")][0]
print("### ecdirs",p["dir_values"],p.get("number_ranges"))
from concurrent.futures import ThreadPoolExecutor
def one(k):
    out=[]
    for w in ("2026_53","2026_52"):
        try:
            r=c.get(f"{B}data/{k}/week_{w}.json")
            if r.status_code!=200: out.append((w,r.status_code)); continue
            j=r.json(); names=[]
            for s in j:
                n=s.get("name"); n=n[0].get("en") if isinstance(n,list) else n
                if n and "oad" in str(n):
                    da=s.get("data"); ts=s.get("xAxisValues") or (j[0].get("xAxisValues"))
                    last=[i for i,v in enumerate(da) if (v[1] if isinstance(v,list) else v) is not None]
                    i=last[-1] if last else None
                    names.append((n,len(da),i, da[i] if i is not None else None, ts[i] if ts and i is not None else None))
            out.append((w,len(r.content),r.headers.get("last-modified"),names, sorted(j[0].keys()) if k=="fr" else ""))
        except Exception as e: out.append((w,repr(e)[:80]))
    return k,out
with ThreadPoolExecutor(6) as ex:
    for k,o in ex.map(one,p["dir_values"]): print("ec",k,o)
r=c.get("https://www.eia.gov/electricity/930-api/respondents/data?type[0]=BA").json()
L=r[0]["data"]; 
q=[("type[0]","D"),("start","12292026 00:00:00"),("end","12302026 23:59:59"),("frequency","hourly"),("timezone","UTC"),("limit","10000"),("offset","0")]+[(f"respondent[{i}]",x["id"]) for i,x in enumerate(L)]
s=c.get("https://www.eia.gov/electricity/930-api/region_data/series_data",params=q)
print("### eia",s.status_code,len(s.content))
v={x["RESPONDENT_ID"]:x["VALUES"] for x in s.json()[0]["data"]}
for x in sorted(L,key=lambda x:x["id"]):
    y=v.get(x["id"]); g=[(a,b) for a,b in zip(y["DATES"],y["DATA"]) if b is not None] if y else []
    print("eia",x["id"],"|",x["name"],"|",x["lat"],x["lon"],x["time_zone"],x["flag"],x["retirement_date"],"|",len(g),g[-1:] , (min(b for a,b in g),max(b for a,b in g)) if g else "")
def tx(u,pat,n=900,w=250):
    try:
        r=c.get(u); t=re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",re.sub(r"(?s)<(script|style).*?</\1>"," ",r.text)))); o=[];last=-1
        for q in re.finditer(pat,t,re.I):
            if q.start()<last: continue
            o.append(t[max(0,q.start()-w):q.start()+w]); last=q.start()+w
        print("### t",r.status_code,u,"||".join(o)[:n])
    except Exception as e: print("### t",u,repr(e)[:90])
tx("https://www.ieso.ca/en/Terms-of-Use","copyright law",1500,900)
tx("https://www.yonden.co.jp/nw/terms/","複製|転載",900)
tx("https://www.energia.co.jp/nw/guide/","複製|転載",900)
tx("https://www.hepco.co.jp/network/using/index.html","複製|転載",900)
tx("https://cammesaweb.cammesa.com/politicas-de-acceso/","autoriz|reproduc|prohib|uso de la inform",1500)
tx("https://www.ea.govt.nz/copyright-disclaimer-transparency/","Creative|licen",1200)
tx("https://opendata.elia.be/terms/terms-and-conditions/","licen|reproduc",1500)
tx("https://www.aeso.ca/legal/","non-commercial",600)
