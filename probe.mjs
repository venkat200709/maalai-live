import { createRequire } from "node:module";
import { writeFileSync } from "node:fs";
import { createServer } from "node:http";
const { webkit } = createRequire(import.meta.url)("playwright-core");
const server = createServer((q, r) => { r.writeHead(200, { "content-type": "text/html" }); r.end(`<input type=file><script>
const w = new Worker(URL.createObjectURL(new Blob(["onmessage=async({data})=>{const o=[];for(const [n,f] of Object.entries({slice:()=>data.slice(0,2).arrayBuffer(),stream:async()=>{const r=data.stream().getReader();let n=0;for(;;){const{done,value}=await r.read();if(done)return n;n+=value.length}},text:()=>data.text(),sync:()=>new FileReaderSync().readAsText(data)})){try{const v=await f();o.push(n+' ok '+(v.length??v.byteLength??v))}catch(e){o.push(n+' '+e.name+': '+e.message)}}postMessage(o)}"])));
const ask = (f) => new Promise((d) => { w.onmessage = ({data}) => d(data); w.postMessage(f); setTimeout(() => d(["no answer"]), 4000); });
document.querySelector("input").onchange = async (e) => { const f = e.target.files[0]; let page; try { page = "page ok " + (await f.text()).length } catch (x) { page = "page " + x.name + ": " + x.message } window.told = [page, ...(await ask(f))]; };
</script>`); });
await new Promise((d) => server.listen(0, d));
const at = `http://localhost:${server.address().port}/`;
writeFileSync("/tmp/meter.csv", "a,b\n1,2\n");
const b = await webkit.launch();
const files = { buffer: { name: "a.csv", mimeType: "text/csv", buffer: Buffer.from("a,b\n1,2\n") }, disk: "/tmp/meter.csv" };
const cuts = { none: async () => {}, offline: (c) => c.setOffline(true), all: (c) => c.route("**", (r) => r.abort()), http: (c) => c.route(/^https?:/, (r) => r.abort()) };
for (const [cut, act] of Object.entries(cuts)) for (const [kind, file] of Object.entries(files)) {
  const c = await b.newContext(); const p = await c.newPage(); await p.goto(at); await p.waitForTimeout(300); await act(c);
  await p.locator("input").setInputFiles(file); await p.waitForTimeout(1500);
  console.log(cut, kind, JSON.stringify(await p.evaluate(() => window.told)));
  await c.close();
}
await b.close(); server.close();
