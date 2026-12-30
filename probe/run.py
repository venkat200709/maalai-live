import re, sys, httpx
from concurrent.futures import ThreadPoolExecutor
A="maalai-collector/0.1 (+https://github.com/venkat200709/maalai-live)"
N=int(sys.argv[2]) if len(sys.argv)>2 else 500
def one(line):
    name,url=line.split(" ",1)
    try:
        with httpx.stream("GET",url,follow_redirects=True,timeout=25,headers={"User-Agent":A}) as r:
            b=b""
            for c in r.iter_bytes():
                b+=c
                if len(b)>400000: break
            t=b.decode(r.charset_encoding or "utf-8","replace")
            return f"### {name} {r.status_code} {len(b)} {r.headers.get('content-type')} {r.url}\n"+re.sub(r"\s+"," ",t[:N])
    except Exception as e: return f"### {name} ERR {type(e).__name__} {str(e)[:100]}"
with ThreadPoolExecutor(12) as p:
    for o in p.map(one,[l.strip() for l in open(sys.argv[1]) if l.strip()]): print(o)
