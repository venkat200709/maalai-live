exec(open("probe/run5.py").read().split('def owid')[0])
from collections import defaultdict
def eia(half):
    s,b,h,x=get(f"https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_2026_{half}.csv")
    d=defaultdict(list)
    for r in csv.DictReader(io.StringIO(b.decode("utf-8-sig"))):
        v=(r.get("Demand (MW) (Adjusted)") or r["Demand (MW)"]).replace(",","")
        if v: d[r["Balancing Authority"]].append(float(v))
    return {k:(len(v),sorted(v)[len(v)//500],sorted(v)[-1-len(v)//500],sum(v)/len(v)) for k,v in d.items()}
CC="al at ba be bg ch cy cz de_uc dk ee es fi fr ge gr hr hu ie it lt lu lv md me mk nl no pl pt ro rs se si sk xk uk tr ua mt am az by ru".split()
def ec(c,w):
    s,b,h,x=get(f"https://www.energy-charts.info/charts/power/data/{c}/week_{w}.json")
    if s!=200: return c,w,s
    d=json.loads(b); xa=next((i["xAxisValues"] for i in d if "xAxisValues" in i),[]); L=[i["data"] for i in d if i.get("id")=="load"]
    if not L: return c,w,"noload",[str(i.get("name"))[:40] for i in d][:12]
    p=[(a,v) for a,v in zip(xa,L[0]) if v is not None]; g=sorted((q[0]-r[0])//60000 for r,q in zip(p,p[1:]))
    return c,w,len(xa),len(L[0]),len(p),min(v for _,v in p),max(v for _,v in p),g and (g[0],g[len(g)//2],g[-1]),datetime.fromtimestamp(p[-1][0]/1000,UTC).strftime("%d %H:%M")
with ThreadPoolExecutor(12) as e:
    E=[e.submit(eia,h) for h in("Jan_Jun","Jul_Dec")]
    R=list(e.map(lambda a:ec(*a),[(c,w) for c in CC for w in("2026_03","2026_29","2026_52","2026_53")]))
    print("### S rng 200\n"+z(json.dumps([[f.result() for f in E],R]).encode()))
def wr(n,u,p=None,k=30000):
    s,b,h,x=get(u,p); print(f"### S {n} {s} {len(b)} {h.get('last-modified')} {h.get('content-type')} {x}\n{z(b[:k])}")
wr("rte_r","https://www.rte-france.com/robots.txt");wr("rte_e","https://www.rte-france.com/eco2mix");wr("rte_d","https://eco2mix.rte-france.com/curves/eco2mixWeb?type=conso&dateDeb=30/12/2026&dateFin=31/12/2026&mode=NORM");wr("rte_r2","https://eco2mix.rte-france.com/robots.txt")
wr("edfsel","https://opendata-reunion.edf.fr/data-fair/api/v1/datasets/prod-electricite-temps-reel-974/lines",{"size":"3","sort":"-date","select":"date,total"})
