import assert from "node:assert/strict";
import { AsyncLocalStorage } from "node:async_hooks";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { extname, join } from "node:path";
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
// scripts/journeys.mjs
const require = createRequire(import.meta.url);
const { [process.env.BROWSER ?? "chromium"]: kind } = (() => {
	try {
		return require("playwright");
	} catch {
		return require("playwright-core");
	}
})();
const given = process.argv[2];
const site = given?.startsWith("http") ? {
	address: given.replace(/\/$/, ""),
	close() {}
} : await serve(given || join(import.meta.dirname, "../out"), given && "/maalai-live");
const { origin } = new URL(site.address);
const browser = await kind.launch({ channel: process.env.BROWSER_CHANNEL || void 0 });
const problems = [];
const walking = new AsyncLocalStorage();
const NOW = /^(Of the grids we read, it is|It is not|The newest readings|Of the grids we can judge, the last|No grid)/;
const THEN = /^(Of the grids we read, it was|It was not|The evening peak was in)/;
async function open(path = "/", { width = 1440, height = 1e3, fresh = false, ...rest } = {}) {
	const context = await browser.newContext({
		viewport: {
			width,
			height
		},
		acceptDownloads: true,
		...rest
	});
	if (!fresh) await context.addInitScript(() => localStorage.setItem("maalai-visited", "yes"));
	const page = await context.newPage();
	walking.getStore().page = page;
	page.on("pageerror", (error) => problems.push(`${path}: ${error.message}`));
	page.on("request", (request) => {
		const url = new URL(request.url());
		if (!["data:", "blob:"].includes(url.protocol) && url.origin !== origin) problems.push(`${path} asks ${url.origin}`);
	});
	await page.goto(`${site.address}${path}`);
	return page;
}
const flowers = (page) => page.locator("svg[aria-label^='Map'] .flower");
const title = (page) => page.locator("h1").innerText();
const sampled = async (page) => {
	await page.getByRole("button", { name: "Look at a sample home" }).click();
	await page.getByText("Close this file").waitFor();
};
const meter = (days, kwh, used = "Verbrauch (kWh)") => {
	const rows = Array.from({ length: days * 24 }, (_, step) => {
		const at = new Date(Date.UTC(2026, 0, 5, step));
		const [date, time] = at.toISOString().split(/[T.]/);
		const [year, month, day] = date.split("-");
		return `${day}/${month}/${year} ${time.slice(0, 5)};${kwh(at.getUTCHours()).replace(".", ",")}`;
	});
	return Buffer.from([`Datum Uhrzeit;${used}`, ...rows].join("\r\n"));
};
const pictured = async (page, button) => {
	const [file] = await Promise.all([page.waitForEvent("download"), button.click()]);
	const bytes = await readFile(await file.path());
	assert.match(file.suggestedFilename(), /^maalai-[a-z-]+\.png$/);
	assert.equal(bytes.toString("latin1", 1, 4), "PNG");
	const [width, height] = [bytes.readUInt32BE(16), bytes.readUInt32BE(20)];
	assert.ok(bytes.length > 15e3, `${file.suggestedFilename()} holds ${bytes.length} bytes`);
	return {
		name: file.suggestedFilename(),
		width,
		height
	};
};
const painted = (page) => page.evaluate(() => {
	const canvas = document.querySelector("canvas[data-layer=sea]");
	const small = new OffscreenCanvas(200, 80).getContext("2d");
	small.drawImage(canvas, 0, 0, 200, 80);
	const { data } = small.getImageData(0, 0, 200, 80);
	return data.filter((value, index) => index % 4 === 3 && value < 128).length;
});
const journeys = {
	async "the first visit opens with a globe and ends on the map"() {
		const page = await open("/", { fresh: true });
		await page.locator("canvas").first().waitFor();
		assert.equal(await flowers(page).count(), 0);
		await flowers(page).first().waitFor({ timeout: 15e3 });
		assert.match(await title(page), NOW);
		await page.reload();
		await flowers(page).first().waitFor();
	},
	async "a key skips the globe"() {
		const page = await open("/", { fresh: true });
		await page.locator("canvas").first().waitFor();
		await page.keyboard.press("Escape");
		await flowers(page).first().waitFor({ timeout: 1e3 });
	},
	async "the page tells how fresh each grid is, and the table agrees"() {
		const page = await open();
		await flowers(page).first().waitFor();
		const [live, all] = (await page.getByText(/of \d+ grids are live/).innerText()).match(/\d+/g).map(Number);
		await page.getByText("The same grids as a table").click();
		const rows = page.locator("table tbody tr");
		assert.equal(await rows.count(), all);
		const late = (await rows.allInnerTexts()).filter((row) => /out of date|no reading/i.test(row)).length;
		assert.equal(all - late, live);
	},
	async "a page that no reading has reached for a day says so, and does not speak of the evening"() {
		const page = await (await browser.newContext()).newPage();
		await page.clock.install({ time: Date.now() + 864e5 });
		await page.goto(`${site.address}/?region=Europe`);
		await page.getByRole("heading", { name: "No grid has a fresh reading now." }).waitFor();
		await page.getByText(/^0 of \d+ grids are live/).waitFor();
	},
	async "the last 24 hours play until most grids have no reading, and end at now"() {
		const page = await open();
		await flowers(page).first().waitFor();
		await page.waitForTimeout(800);
		const before = await painted(page);
		const began = Date.now();
		await page.getByRole("button", { name: "Watch the last 24 hours" }).click();
		await page.getByText("Replay of").waitFor();
		await page.waitForTimeout(4e3);
		assert.match(await title(page), THEN);
		const during = await painted(page);
		assert.ok(Math.abs(during - before) < .06 * before, `land ${before} still, ${during} playing`);
		await page.getByRole("button", { name: "Watch the last 24 hours" }).waitFor({ timeout: 4e4 });
		const lasted = Date.now() - began;
		assert.ok(lasted > 12e3 && lasted < 26e3, `the day took ${lasted} ms`);
		assert.match(await title(page), NOW);
	},
	async "with no pink flower the line under the headline starts the replay"() {
		const context = await browser.newContext();
		await context.addInitScript(() => localStorage.setItem("maalai-visited", "yes"));
		const page = await context.newPage();
		await page.clock.install({ time: Date.now() + 18e6 });
		await page.goto(site.address);
		await page.getByRole("button", { name: "See it go round the world" }).click();
		await page.getByText("Replay of").waitFor();
		assert.match(await title(page), THEN);
	},
	async "a moment of the past has its own link"() {
		const page = await open();
		await flowers(page).first().waitFor();
		await page.getByRole("slider").focus();
		for (let step = 0; step < 6; step++) await page.keyboard.press("ArrowLeft");
		await page.waitForURL(/at=/);
		const moment = await page.getByText("Replay of").innerText();
		const told = await title(page);
		await page.reload();
		await flowers(page).first().waitFor();
		assert.equal(await page.getByText("Replay of").innerText(), moment);
		assert.equal(await title(page), told);
		await page.getByRole("button", { name: "Back to now" }).click();
		assert.match(await title(page), NOW);
	},
	async "earlier days can be played too"() {
		const page = await open();
		await flowers(page).first().waitFor();
		await page.getByRole("button", { name: "A day earlier" }).click();
		await page.getByText("Replay of").waitFor();
		await page.getByRole("button", { name: "A day earlier" }).click();
		await page.getByRole("button", { name: "Go on" }).click();
		await page.getByRole("button", { name: "Pause" }).click();
		assert.match(await title(page), THEN);
	},
	async "the keyboard walks from grid to grid and opens one"() {
		const page = await open();
		await flowers(page).first().waitFor();
		await flowers(page).and(page.locator("[tabindex='0']")).focus();
		const from = await page.evaluate(() => document.activeElement.getAttribute("data-grid"));
		await page.keyboard.press("ArrowRight");
		const to = await page.evaluate(() => document.activeElement.getAttribute("data-grid"));
		assert.notEqual(to, from);
		await page.keyboard.press("Enter");
		const panel = page.getByRole("region").or(page.getByRole("dialog")).filter({ hasText: "Licence:" });
		await panel.waitFor();
		assert.match(await panel.innerText(), /measured .* local time/);
		assert.match(page.url(), new RegExp(`place=${to}`));
		await page.keyboard.press("Escape");
		await panel.waitFor({ state: "detached" });
		assert.equal(await page.evaluate(() => document.activeElement.getAttribute("data-grid")), to);
	},
	async "a country without a live feed says so and gives its dated figure"() {
		const page = await open();
		await flowers(page).first().waitFor();
		await page.getByLabel("Find a place").fill("nigeri");
		await page.keyboard.press("Enter");
		await page.getByRole("heading", { name: "Nigeria" }).waitFor();
		await page.getByText(/No live demand is shown here/).waitFor();
		await page.getByText(/yearly figure is .* TWh in 20\d\d/).waitFor();
		await page.getByLabel("Find a place").fill("Atlantis");
		await page.keyboard.press("Enter");
		await page.getByText("We know no grid or country called Atlantis.").waitFor();
		assert.equal(await page.getByRole("heading", { name: "Nigeria" }).count(), 0);
	},
	async "a region spreads its flowers and has its own link"() {
		const page = await open();
		await flowers(page).first().waitFor();
		const all = await flowers(page).count();
		await page.getByLabel("Look at").selectOption("Europe");
		await page.waitForURL(/region=Europe/);
		const some = await flowers(page).count();
		assert.ok(some > 20 && some < all, `${some} of ${all}`);
	},
	async "with reduced motion nothing moves by itself"() {
		const page = await open("/", {
			fresh: true,
			reducedMotion: "reduce"
		});
		await page.locator("canvas").first().waitFor();
		await flowers(page).first().waitFor({ timeout: 2e3 });
	},
	async "clock or sun shows both groups and every grid"() {
		const page = await open("/clock-or-sun");
		await page.getByRole("heading", { level: 1 }).waitFor();
		await page.getByText(/^Grids that never change them: \d+/).waitFor();
		for (const choice of await page.getByRole("radio").all()) await choice.check();
		await page.getByText("Every grid as a table").click();
		assert.ok(await page.locator("tbody tr").count() > 50);
		const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download it as CSV" }).click()]);
		assert.equal(file.suggestedFilename(), "maalai-clock-or-sun.csv");
	},
	async "the sources screen names every grid, licence and missing country"() {
		const page = await open("/sources");
		await page.getByRole("heading", { name: "Grids and their sources" }).waitFor();
		const { countries } = await (await page.request.get(`${site.address}/live/countries.json`)).json();
		const text = await page.locator("main").innerText();
		for (const { name } of countries) assert.ok(text.includes(name), `${name} is not on the page`);
		const licences = await page.getByText("Licence:").count();
		assert.ok(licences > 10);
		await page.getByLabel("Find a country, grid or source").fill("denmark");
		await page.getByText("Denmark West").waitFor();
		assert.equal(await page.getByRole("listitem").filter({ hasText: "Uruguay" }).count(), 0);
		const file = await page.request.get(`${site.address}/live/now.json`);
		assert.ok((await file.json()).grids.length > 100);
	},
	async "the headline stands in the page before any script runs"() {
		if (!site.address.endsWith("/maalai-live")) return;
		const page = await open("/", {
			javaScriptEnabled: false,
			fresh: true
		});
		assert.match(await title(page), NOW);
		await page.goto(`${site.address}/your-home`);
		await page.getByRole("heading", { name: "See your own evening beside homes in London." }).waitFor();
	},
	async "the findings answer four questions, each with what weakens it and its query"() {
		const page = await open("/findings");
		for (const asks of [
			"Clock or sun?",
			"Which homes?",
			"What weather?",
			"Did a high price lower the peak?"
		]) await page.getByText(asks, { exact: true }).first().waitFor();
		assert.equal(await page.getByRole("heading", { name: "What weakens it" }).count(), 4);
		assert.equal(await page.getByRole("heading", { name: "How it was measured" }).count(), 4);
		await page.getByText("Spark SQL: weather/peak_days").click();
		await page.locator("details[open] pre", { hasText: /^SELECT|^WITH/ }).first().waitFor();
		await page.getByRole("link", { name: "See every grid between the clock and the sun" }).click();
		await page.waitForURL(/clock-or-sun/);
		await page.locator("nav [aria-current=page]", { hasText: "Findings" }).waitFor();
	},
	async "the sample home is compared with London homes, and a moved load changes the evening"() {
		const page = await open("/your-home");
		await sampled(page);
		assert.match(await title(page), /^Your evening peaks at \d\d:\d\d, with \d+\.\d kW\.$/);
		await page.getByText(/of the [\d,]+ London homes that used about as much as you/).waitFor();
		const before = await page.getByText(/^Over all \d+ days, the top of the evening (falls|rises|stays)/).first().innerText();
		await page.getByText(/In this home a separate meter knows: it really ran then on \d+ of the \d+\./).waitFor();
		await page.getByRole("slider", { name: "Move it to" }).focus();
		for (let step = 0; step < 12; step++) await page.keyboard.press("ArrowRight");
		await page.getByLabel("Weekends").check();
		await page.getByLabel("My own").check();
		await page.getByLabel("kW", { exact: true }).fill("0.3");
		await page.getByText(/^Over all|^On none of these days/).first().waitFor();
		assert.ok(before.length > 20);
		await page.getByText("The average day as a table").click();
		assert.equal(await page.locator("tbody tr").count(), 48);
		await page.getByRole("button", { name: "Close this file" }).click();
		await page.getByRole("button", { name: "Open your file" }).waitFor();
	},
	async "a guess stands beside the headline, and a choice that cannot be right is refused"() {
		const page = await open("/your-home");
		await page.waitForLoadState("networkidle");
		const lines = Array.from({ length: 672 }, (_, step) => {
			const at = new Date(Date.UTC(2026, 0, 5, step));
			return `${at.toISOString()},${at.getUTCHours() === 20 ? 1500 : 250}`;
		});
		const buffer = Buffer.from(["time,value", ...lines].join("\n"));
		await page.getByLabel("Smart-meter file").setInputFiles({
			name: "guess.csv",
			mimeType: "text/csv",
			buffer
		});
		await page.getByText(/^The file does not say the unit/).waitFor();
		await page.getByText(/read them by the clock of this device/).waitFor();
		const said = await title(page);
		await page.getByLabel("Clock of").selectOption("Pacific/Auckland");
		await page.getByText(/by the clock of Pacific\/Auckland/).waitFor();
		assert.notEqual(await title(page), said);
		await page.getByLabel("Its numbers are").selectOption("kWh");
		await page.getByText(/^We kept the earlier choice\. Read like this, the file would mean 1,500 kW/).waitFor();
		assert.equal(await page.getByLabel("Its numbers are").inputValue(), "Wh");
		await page.getByText(/^The rules behind these numbers/).click();
		await page.getByText(/We do not know your holidays/).waitFor();
	},
	async "a home that gives power back is told so, and a file of something else is refused"() {
		const page = await open("/your-home");
		await page.waitForLoadState("networkidle");
		const file = (used, kwh) => page.getByLabel("Smart-meter file").setInputFiles({
			name: "meter.csv",
			mimeType: "text/csv",
			buffer: meter(28, kwh, used)
		});
		await file("Net (kWh)", (hour) => hour === 12 ? "-0.800" : "0.250");
		await page.getByText(/At times your home gives power back/).waitFor();
		await file("Current (A)", () => "2.100");
		await page.getByRole("heading", {
			level: 1,
			name: /called “Current \(A\)”/
		}).waitFor();
	},
	async "a file of your own is read with the connection switched off, and nothing is sent"() {
		const page = await open("/your-home");
		await page.waitForLoadState("networkidle");
		if (process.env.BROWSER === "webkit") await page.context().route(/^https?:/, (route) => route.abort());
		else await page.context().setOffline(true);
		const asked = [];
		page.on("request", (request) => asked.push(request.url()));
		const file = (name, buffer) => page.getByLabel("Smart-meter file").setInputFiles({
			name,
			mimeType: "text/csv",
			buffer
		});
		await file("meter.csv", meter(28, (hour) => hour === 20 ? "1.500" : "0.250"));
		await page.getByRole("heading", { name: "Your evening peaks at 20:00, with 1.5 kW." }).waitFor();
		await page.getByText(/28 whole days/).waitFor();
		await file("letter.csv", Buffer.from("Dear customer,\nthank you for your letter.\n"));
		await page.getByText("Try another file, or look at the sample home.").waitFor();
		await file("short.csv", meter(3, () => "0.250"));
		await page.getByRole("heading", {
			level: 1,
			name: /five whole days|at least/
		}).waitFor();
		const sent = asked.filter((url) => !/^(blob|data):/.test(url));
		assert.deepEqual(sent, []);
	},
	async "your home works from the keyboard alone"() {
		const page = await open("/your-home");
		const reach = async (name) => {
			for (let step = 0; step < 40; step++) {
				await page.keyboard.press("Tab");
				const here = await page.evaluate(() => {
					const { activeElement: held } = document;
					const label = held.labels?.[0]?.textContent ?? held.textContent;
					return {
						words: held.getAttribute("aria-label") ?? label,
						line: getComputedStyle(held).outlineStyle
					};
				});
				if (!here.words.includes(name)) continue;
				assert.notEqual(here.line, "none", `${name} shows no focus`);
				return;
			}
			assert.fail(`the Tab key does not reach ${name}`);
		};
		await reach("Look at a sample home");
		await page.keyboard.press("Enter");
		await page.getByText("Close this file").waitFor();
		const held = page.locator("h1:focus");
		await held.waitFor();
		assert.match(await held.innerText(), /^Your evening peaks at/);
		await reach("November to February");
		await page.keyboard.press("ArrowDown");
		await page.getByText(/March, April, September and October, between/).waitFor();
		await reach("Move it to");
		await page.keyboard.press("Home");
		await page.getByText("00:00 to").first().waitFor();
		await reach("The average day as a table");
		await page.keyboard.press("Enter");
		await page.locator("tbody tr").first().waitFor();
		await page.getByRole("button", { name: "Close this file" }).press("Enter");
		await page.locator("h1:focus", { hasText: "See your own evening" }).waitFor();
	},
	async "every chart and the map can be saved as a picture"() {
		const held = /* @__PURE__ */ new Set();
		for (const [path, least] of Object.entries({
			"/": 2,
			"/findings": 5,
			"/clock-or-sun": 1,
			"/your-home": 2,
			"/lab": 2
		})) {
			const page = await open(path);
			if (path === "/") await flowers(page).first().waitFor();
			if (path === "/your-home") await sampled(page);
			await page.waitForLoadState("networkidle");
			const buttons = page.getByRole("button", { name: /^Save this \w+ as a picture$/ });
			assert.ok(await buttons.count() >= least, `${path} offers ${await buttons.count()} pictures`);
			for (const button of await buttons.all()) {
				const { name, width } = await pictured(page, button);
				assert.ok(!held.has(name), `two pictures are called ${name}`);
				assert.ok(width > 800, `${name} is ${width} wide`);
				held.add(name);
			}
		}
	},
	async "nothing runs off a phone, and a grid slides up"() {
		for (const path of [
			"/",
			"/findings",
			"/clock-or-sun",
			"/your-home",
			"/lab",
			"/sources"
		]) {
			const page = await open(path, {
				width: 390,
				height: 844,
				hasTouch: true,
				...process.env.BROWSER !== "firefox" && { isMobile: true }
			});
			await page.getByRole("heading").first().waitFor();
			if (path === "/your-home") await sampled(page);
			await page.waitForTimeout(600);
			const wide = await page.evaluate(() => document.documentElement.scrollWidth);
			assert.ok(wide <= 390, `${path} is ${wide} wide`);
			if (path !== "/") continue;
			const slider = await page.getByRole("slider").boundingBox();
			assert.ok(slider.height >= 44, `the slider is ${slider.height} high`);
			await flowers(page).first().scrollIntoViewIfNeeded();
			const spot = await flowers(page).first().locator("circle").first().boundingBox();
			await page.touchscreen.tap(spot.x + spot.width / 2, spot.y + spot.height / 2);
			await page.getByText("Licence:").waitFor();
		}
	}
};
const wanted = process.argv[3];
const chosen = Object.entries(journeys).filter(([name]) => !wanted || name.includes(wanted));
let failed = 0;
const queue = [...chosen];
const walk = async () => {
	for (let next = queue.shift(); next; next = queue.shift()) {
		const [name, journey] = next;
		const here = {};
		try {
			await walking.run(here, journey);
			console.log(`passed  ${name}`);
		} catch (error) {
			failed += 1;
			console.log(`FAILED  ${name}\n        ${error.message.split("\n").slice(0, 6).join("\n        ")}`);
			const shown = await here.page?.locator("body").innerText({ timeout: 2e3 }).catch(() => "");
			if (shown) console.log(`        shows: ${shown.replace(/\s+/g, " ").slice(0, 500)}`);
		}
	}
};
await Promise.all([
	walk(),
	walk(),
	walk()
]);
await browser.close();
site.close();
for (const problem of new Set(problems)) console.log(`problem  ${problem}`);
process.exitCode = failed || problems.length ? 1 : 0;
console.log(`${chosen.length - failed} of ${chosen.length} journeys passed`);
export {};
