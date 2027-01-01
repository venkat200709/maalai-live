import { createRequire } from "node:module";
import { extname, join } from "node:path";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { gzipSync } from "node:zlib";
// scripts/serve.mjs
const TYPES = {
	".html": "text/html; charset=utf-8",
	".js": "text/javascript",
	".css": "text/css",
	".json": "application/json",
	".txt": "text/plain; charset=utf-8",
	".woff2": "font/woff2"
};
async function serve(folder, base = "") {
	const server = createServer(async (request, response) => {
		const { pathname } = new URL(request.url, "http://localhost");
		const path = pathname.startsWith(base) ? pathname.slice(base.length) : "/missing";
		const wanted = path === "" || path === "/" ? "/index.html" : extname(path) ? path : `${path}.html`;
		try {
			const body = await readFile(join(folder, wanted));
			const small = extname(wanted) !== ".woff2" && /gzip/.test(request.headers["accept-encoding"]);
			response.writeHead(200, {
				"content-type": TYPES[extname(wanted)] ?? "application/octet-stream",
				...small && { "content-encoding": "gzip" }
			});
			response.end(small ? gzipSync(body) : body);
		} catch {
			response.writeHead(404).end();
		}
	});
	await new Promise((ready) => server.listen(0, ready));
	return {
		address: `http://localhost:${server.address().port}${base}`,
		close: () => server.close()
	};
}
// scripts/access.mjs
const require = createRequire(import.meta.url);
const { chromium } = (() => {
	try {
		return require("playwright");
	} catch {
		return require("playwright-core");
	}
})();
const axe = require.resolve("axe-core");
const RULES = [
	"wcag2a",
	"wcag2aa",
	"wcag21a",
	"wcag21aa",
	"wcag22aa",
	"best-practice"
];
const SCREENS = {
	laptop: {
		width: 1440,
		height: 1e3
	},
	phone: {
		width: 390,
		height: 844
	}
};
const ready = (page) => page.locator("svg[aria-label^='Map'] .flower").first().waitFor();
const sample = async (page) => {
	await page.getByRole("button", { name: "Look at a sample home" }).click();
	await page.getByText("Close this file").waitFor();
};
const unfolded = (page) => page.evaluate(() => {
	for (const held of document.querySelectorAll("details")) held.open = true;
});
const STATES = {
	world: ["/", ready],
	"world, every table open": ["/", (page) => ready(page).then(() => unfolded(page))],
	"one grid": ["/?place=us-caiso", (page) => page.getByText("Licence:").waitFor()],
	"a country without a feed": ["/?place=NGA", (page) => page.getByText(/No live demand is shown here/).waitFor()],
	findings: ["/findings", unfolded],
	"clock or sun": ["/clock-or-sun", unfolded],
	"your home": ["/your-home", (page) => page.getByText("Or drop the file here.").waitFor()],
	"your home, sample open": ["/your-home", (page) => sample(page).then(() => unfolded(page))],
	"spark lab": ["/lab", unfolded],
	sources: ["/sources", unfolded]
};
const SPACED = `* { line-height: 1.5 !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important }
p { margin-bottom: 2em !important }`;
const given = process.argv[2];
const site = given?.startsWith("http") ? {
	address: given.replace(/\/$/, ""),
	close() {}
} : await serve(given || join(import.meta.dirname, "../out"), given && "/maalai-live");
const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || void 0 });
async function check(colorScheme, size) {
	const context = await browser.newContext({
		colorScheme,
		viewport: SCREENS[size],
		reducedMotion: "reduce"
	});
	const found = [];
	for (const [name, [path, prepare]] of Object.entries(STATES)) {
		const page = await context.newPage();
		await page.goto(`${site.address}${path}`);
		await prepare(page);
		await page.waitForTimeout(400);
		await page.addScriptTag({ path: axe });
		const { violations, incomplete } = await page.evaluate((values) => window.axe.run(document, { runOnly: {
			type: "tag",
			values
		} }), RULES);
		for (const [kind, results] of Object.entries({
			broken: violations,
			unsure: incomplete
		})) for (const { id, nodes } of results) found.push({
			kind,
			id,
			at: `${name}, ${size}, ${colorScheme}`,
			nodes
		});
		await page.close();
	}
	await context.close();
	return found;
}
const hidden = () => {
	const held = document.activeElement;
	if (!held || held === document.body) return null;
	const box = held.getBoundingClientRect();
	const [left, top] = [Math.max(0, box.left), Math.max(0, box.top)];
	const width = Math.min(window.innerWidth, box.right) - left;
	const height = Math.min(window.innerHeight, box.bottom) - top;
	return {
		name: `${held.tagName} ${(held.getAttribute("aria-label") ?? held.textContent ?? "").slice(0, 40)}`,
		seen: [
			.1,
			.3,
			.5,
			.7,
			.9
		].flatMap((x) => [
			.2,
			.5,
			.8
		].map((y) => document.elementFromPoint(left + x * width, top + y * height))).some((part) => part && (held.contains(part) || part.contains(held) || held.matches(".flower") && part.closest("svg") === held.closest("svg")))
	};
};
async function walk(size) {
	const context = await browser.newContext({
		viewport: SCREENS[size],
		reducedMotion: "reduce"
	});
	await Promise.all(Object.entries(STATES).map(async ([name, [path, prepare]]) => {
		const page = await context.newPage();
		await page.goto(`${site.address}${path}`);
		await prepare(page);
		await page.waitForTimeout(400);
		const unseen = /* @__PURE__ */ new Set();
		let stops = 0;
		for (; stops < 90; stops++) {
			await page.keyboard.press("Tab");
			let at = await page.evaluate(hidden);
			if (at && !at.seen) {
				await page.waitForTimeout(250);
				at = await page.evaluate(hidden);
			}
			if (!at) break;
			if (!at.seen) unseen.add(at.name);
		}
		if (stops === 0) faults.push(`no key stop: ${name}, ${size}`);
		for (const one of unseen) faults.push(`focus is covered: ${name}, ${size}, ${one}`);
		await page.close();
	}));
	await context.close();
}
async function squeeze() {
	const context = await browser.newContext({
		viewport: {
			width: 320,
			height: 640
		},
		reducedMotion: "reduce"
	});
	await Promise.all(Object.entries(STATES).map(async ([name, [path, prepare]]) => {
		const page = await context.newPage();
		await page.goto(`${site.address}${path}`);
		await prepare(page);
		await page.waitForTimeout(300);
		const wide = () => page.evaluate(() => document.documentElement.scrollWidth);
		const plain = await wide();
		if (plain > 320) faults.push(`runs off 320 pixels: ${name}, ${plain} wide`);
		await page.addStyleTag({ content: SPACED });
		await page.waitForTimeout(300);
		const spaced = await wide();
		if (spaced > 320) faults.push(`runs off 320 pixels with wide spacing: ${name}, ${spaced} wide`);
		await page.close();
	}));
	await context.close();
}
const faults = [];
await Promise.all([
	walk("laptop"),
	walk("phone"),
	squeeze()
]);
const all = (await Promise.all(["dark", "light"].flatMap((scheme) => Object.keys(SCREENS).map((size) => check(scheme, size))))).flat();
await browser.close();
site.close();
const broken = all.filter(({ kind }) => kind === "broken");
for (const { kind, id, at, nodes } of process.env.UNSURE ? all : broken) console.log(`${kind}  ${id}  ${at}  ${nodes.length}\n    ${nodes.slice(0, 3).map(({ target, failureSummary, any }) => `${target.join(" ")} ${(any[0]?.message ?? failureSummary ?? "").slice(0, 160)}`).join("\n    ")}`);
for (const fault of faults) console.log(fault);
console.log(`${Object.keys(STATES).length * 4} screens checked by axe-core: ${broken.length} rules broken, ${faults.length} other faults`);
process.exitCode = broken.length || faults.length ? 1 : 0;
export {};
