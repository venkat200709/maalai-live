exec(open("probe/run5.py").read().split('def owid')[0])
def nz():
    u="https://www.emi.ea.govt.nz/Wholesale/Datasets/DispatchAndPricing/NodalPricesAndVolumes/2026/20261230_DispatchNodalPricesAndVolumes.csv"
    s,b,h,x=get(u); L=b.splitlines(); return f"### S nzf {s} {len(b)} {h.get('last-modified')} {len(L)} {x}\n{z(b''.join(l+b'\n' for l in L[:1500]+L[-300:]))}"
def wr(n,u,p=None,k=60000):
    s,b,h,x=get(u,p); return f"### S {n} {s} {len(b)} {h.get('last-modified')} {h.get('content-type')} {x}\n{z(b[:k])}"
t0=int(datetime(2026,12,29,17,tzinfo=UTC).timestamp())
O="https://occtonet3.occto.or.jp"
D=[("hqj","https://www.hydroquebec.com/data/documents-donnees/donnees-ouvertes/json/demande.json"),("hqr","https://www.hydroquebec.com/robots.txt"),("odre_r","https://odre.opendatasoft.com/robots.txt"),
("occ1",O+"/public/dfw/RP11/OCCTO/SD/LOGIN_login"),("occ2",O+"/public/dfw/RP11/OCCTO/SD/CA01S070C"),("occ3","https://www.occto.or.jp/keitoujouhou/index.html"),("occ4","https://www.occto.or.jp/keito_joho_service/index.html"),("occ5",O+"/robots.txt"),
("ieso_h","https://reports-public.ieso.ca/public/RealtimeTotals/PUB_RealtimeTotals_2026123101.xml"),
("th3",f"https://www.sothailand.com/sysgen/api/hist/actual?timestamp={t0*1000}"),("th4",f"https://www.sothailand.com/sysgen/api/hist/actual?timestamp={t0}"),("th5","https://www.sothailand.com/sysgen/egat/"),("th6","https://www.sothailand.com/sysgen/api/hist/actual?timestamp="+str((t0-86400)*1000)),
("il1","https://www.noga-iso.co.il/systemoperationunit/systemdemand/"),("il2","https://www.noga-iso.co.il/en/"),
("pe","https://www.coes.org.pe/Portal/portalinformacion/demanda"),("pe_t","https://www.coes.org.pe/Portal/home/terminos"),
("tr","https://ytbsbilgi.teias.gov.tr/ytbsbilgi/frm_istatistikler.jsf"),
("ec_ukm","https://www.energy-charts.info/charts/power/manifest.json"),("ec_llm","https://www.energy-charts.info/llms.txt"),
("ec_xk52","https://www.energy-charts.info/charts/power/data/xk/week_2026_52.json"),("ec_ch","https://www.energy-charts.info/charts/power/data/ch/week_2026_53.json"),
("sm_terms","https://www.smard.de/home/datennutzung"),("aeso_hist","http://ets.aeso.ca/ets_web/ip/Market/Reports/ActualForecastWMRQHReportServlet?contentType=csv")]
with ThreadPoolExecutor(16) as e:
    fs=[e.submit(wr,n,u) for n,u in D]+[e.submit(nz)]
    for f in fs:
        try: print(f.result(),flush=True)
        except Exception as x: print("### S err 0",repr(x))
