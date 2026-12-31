import urllib.request
from playwright.sync_api import sync_playwright
print("### start")
for host in ("https://kayit.epias.com.tr", "https://seffaflik.epias.com.tr", "https://api.ember-energy.org"):
    try:
        with urllib.request.urlopen(host + "/robots.txt", timeout=30) as r:
            print(host, r.status, r.headers.get("content-type"), r.read(500))
    except Exception as e:
        print(host, repr(e))
pages = (
    "https://kayit.epias.com.tr/epias-transparency-platform-registration-form",
    "https://api.ember-energy.org/signup",
    "https://seffaflik.epias.com.tr/about/about",
    "https://api.ember-energy.org/v1/docs",
)
with sync_playwright() as p:
    b = p.chromium.launch()
    for u in pages:
        page = b.new_page(locale="en-GB")
        print("=====", u)
        try:
            page.goto(u, timeout=60000)
            page.wait_for_timeout(8000)
            print(page.url)
            print(page.inner_text("body")[:7000])
            for f in page.query_selector_all("input,select,button,textarea,a[href]"):
                print("  *", f.evaluate("e=>[e.tagName,e.type||'',e.name||'',e.placeholder||'',e.required?'required':'',e.getAttribute('aria-label')||'',(e.innerText||'').slice(0,60),e.getAttribute('href')||''].join('|')"))
        except Exception as e:
            print(repr(e)[:300])
