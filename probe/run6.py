import re
exec(open("probe/run5.py").read().split('B="https://www.emi')[0])
import csv
def six():
    u="https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_2026_Jul_Dec.csv"
    s,b,h,x=get(u); s2,b2,_,_=get("https://www.eia.gov/electricity/930-api/region_data/series_data",[("type[0]","D"),("respondent[0]","PJM"),("start","12152026 00:00:00"),("end","12152026 12:00:00"),("frequency","hourly"),("timezone","UTC"),("limit","10000"),("offset","0")])
    out=[]
    for r in csv.DictReader(io.StringIO(b.decode("utf-8-sig"))):
        if r["Balancing Authority"]=="PJM" and r["UTC Time at End of Hour"].startswith("12/15/2026"): out.append([r["UTC Time at End of Hour"],r["Demand (MW)"]])
    return f"### S six {s} {len(b)} x x x\n{z(json.dumps([out[:14],json.loads(b2)]).encode())}"
def intl():
    s,b,h,x=get("https://www.eia.gov/opendata/bulk/INTL.zip"); out=[]; names={}
    a=zipfile.ZipFile(io.BytesIO(b))
    for l in a.open(a.namelist()[0]):
        if b'BKWH.A"' in l and b'"INTL.2-' in l:
            d=json.loads(l); i=d.get("series_id") or ""
            if i.split("-")[0:2]==["INTL.2","2"] or i.split("-")[0:2]==["INTL.2","12"]: out.append([i,d.get("name"),d.get("iso3166"),d.get("geography"),d["data"][:3]])
    return f"### S intl {s} {len(b)} {h.get('last-modified')} x {x}\n{z(json.dumps(out).encode())}"
D=[("occ_c","https://www.occto.or.jp/chosakuken.html"),("adme_open","https://www.adme.com.uy/datosabiertos.html"),
("nz_np","https://www.emi.ea.govt.nz/Wholesale/Datasets/DispatchAndPricing/NodalPricesAndVolumes/2026"),
("nz_rtd","https://www.emi.ea.govt.nz/Wholesale/Datasets/DispatchAndPricing/CaseFiles/RTD"),
("nz_dep","https://www.emi.ea.govt.nz/Wholesale/Datasets/DispatchAndPricing/DispatchEnergyPrices/2026"),
("ieso_rt","https://reports-public.ieso.ca/public/RealtimeTotals/PUB_RealtimeTotals.xml"),("ieso_dem","https://reports-public.ieso.ca/public/Demand/PUB_Demand.csv"),("ieso_robots","https://reports-public.ieso.ca/robots.txt"),("ieso_demdir","https://reports-public.ieso.ca/public/Demand/"),
("hq_f","https://donnees.hydroquebec.com/api/explore/v2.1/catalog/datasets/demande-electricite-quebec"),
("simem_cat","https://www.simem.co/backend-files/api/PublicData?startDate=2023-01-01&endDate=2026-12-31&datasetId=e007fb"),
("simem_t","https://www.simem.co/backend-cms/api/terminos"),("simem_gh","https://raw.githubusercontent.com/XM-SA-ESP/GEDeN-SIMEM-Tools/main/README.md"),
("icelic","https://apps.grupoice.com/CenceWeb/data/sen/json/DemandaMW?inicio=20261229&fin=20261231"),
("pa","https://sitr.cnd.com.pa/m/pub/data/sin.json"),("gt","https://wl12.amm.org.gt/GraficaPW/graficaCombustible?dt=30/12/2026"),("pr","https://operationdata.prepa.pr.gov/dataSource.js"),("fo","https://www.sev.fo/api/realtimemap/now"),
("th","https://www.sothailand.com/sysgen/api/hist/actual?timestamp="+str(int(datetime(2026,12,30,17,tzinfo=UTC).timestamp()*1000))),("th2","https://www.sothailand.com/sysgen/api/hist/actual?timestamp="+str(int(datetime(2026,12,30,17,tzinfo=UTC).timestamp()))),
("ee_rob","https://www.energy-charts.info/robots.txt"),("eia_rob","https://www.eia.gov/robots.txt"),("sm_rob","https://www.smard.de/robots.txt"),("aeso_rob","http://ets.aeso.ca/robots.txt"),("wa_rob","https://data.wa.aemo.com.au/robots.txt"),("hq_rob","https://donnees.hydroquebec.com/robots.txt"),("en_rob","https://api.energidataservice.dk/robots.txt"),("edf_rob","https://opendata-reunion.edf.fr/robots.txt"),("uy_rob","https://pronos.adme.com.uy/robots.txt"),("emi_rob","https://www.emi.ea.govt.nz/robots.txt")]
with ThreadPoolExecutor(16) as e:
    fs=[e.submit(sample,n,u) for n,u in D]+[e.submit(six),e.submit(intl)]
    for f in fs:
        try: print(f.result(),flush=True)
        except Exception as x: print("### S err 0",repr(x))
