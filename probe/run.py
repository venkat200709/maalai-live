import re, sys, httpx, html
from concurrent.futures import ThreadPoolExecutor
A="maalai-collector/0.1 (+https://github.com/venkat200709/maalai-live)"
KEY=re.compile(r"licen[cs]|copyright|reproduc|republish|permission|re-?use|commercial|attribution|redistribut|reutiliz|derechos|autoriz|引用|転載|複製|無断|二次利用|著作権",re.I)
def one(line):
    mode,name,url=line.split(" ",2)
    body=None
    if " POST " in url: url,body=url.split(" POST ")
    try:
        with httpx.stream("POST" if body else "GET",url,content=body,follow_redirects=True,timeout=30,headers={"User-Agent":A}|({"Content-Type":"application/json"} if body else {})) as r:
            b=b""
            for c in r.iter_bytes():
                b+=c
                if len(b)>3000000: break
            t=b.decode(r.charset_encoding or "utf-8","replace")
            if mode.startswith("sj"): t=b.decode("cp932","replace")
            h=f"### {name} {r.status_code} {len(b)} {r.headers.get('content-type')} {r.url}\n"
            if r.status_code!=200: return h+t[:150].replace("\n"," ")
            if mode=="terms":
                t=html.unescape(re.sub(r"<[^>]+>"," ",re.sub(r"(?s)<(script|style).*?</\1>"," ",t))); t=re.sub(r"\s+"," ",t)
                out=[];last=-1
                for m in KEY.finditer(t):
                    if m.start()<last: continue
                    out.append(t[max(0,m.start()-160):m.start()+260]); last=m.start()+260
                return h+" || ".join(out)[:2600]
            if mode.startswith(("g=","tg=","l=")):
                k,pat=mode.split("=",1); pat=pat.replace("_"," ") if k!="g" else pat
                if k=="l":
                    a=re.findall(r"""(?s)<a[^>]+href=["']([^"']+)["'][^>]*>(.*?)</a>""",t)
                    a=[(u,re.sub(r"\s+"," ",re.sub(r"<[^>]+>","",x)).strip()) for u,x in a]
                    return h+"\n".join(f"{x} -> {u}" for u,x in dict.fromkeys(a) if re.search(pat,u+" "+x,re.I))[:3500]
                if k=="tg": t=html.unescape(re.sub(r"<[^>]+>"," ",re.sub(r"(?s)<(script|style).*?</\1>"," ",t)))
                t=re.sub(r"\s+"," ",t); out=[];last=-1
                for m in re.finditer(pat,t,re.I):
                    if m.start()<last: continue
                    out.append(t[max(0,m.start()-200):m.start()+450]); last=m.start()+450
                return h+" || ".join(out)[:5000]
            if mode=="js":
                u=sorted(set(re.findall(r"""["'(]([^"'()\s<>]*(?:api|json|csv|ajax|svc|ashx|\.js|demand|load|carga|demanda|xlsx)[^"'()\s<>]*)["')]""",t,re.I)))
                u=[x for x in u if not re.search(r"google|jquery|bootstrap|fontawesome|wp-includes|polyfill|cookie",x)]
                return h+" ".join(u)[:2600]
            if mode=="text":
                t=html.unescape(re.sub(r"<[^>]+>"," ",re.sub(r"(?s)<(script|style).*?</\1>"," ",t)))
            t=re.sub(r"\s+"," ",t)
            return h+t[:1500]+(" ...... "+t[-1500:] if len(t)>3000 else t[1500:])
    except Exception as e: return f"### {name} ERR {type(e).__name__} {str(e)[:100]}"
with ThreadPoolExecutor(12) as p:
    for o in p.map(one,[l.strip() for l in open(sys.argv[1]) if l.strip()]): print(o)
