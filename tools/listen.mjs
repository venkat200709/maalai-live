import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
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
// scripts/listen.mjs
const require = createRequire(import.meta.url);
const { chromium } = require("playwright-core");
const { nvda, NVDAKeyCodeCommands: go } = require("@guidepup/guidepup");
const { navigateNVDAtoWebContent } = require(join(process.cwd(), "node_modules/@guidepup/playwright/lib/navigateNVDAtoWebContent.js"));
const [folder, target = "heard.txt"] = process.argv.slice(2);
const site = await serve(folder, "/maalai-live");
const browser = await chromium.launch({
	channel: "chrome",
	headless: false,
	args: ["--start-maximized"]
});
const context = await browser.newContext({
	viewport: null,
	reducedMotion: "reduce"
});
const heard = [];
const began = Date.now();
const note = (line) => {
	heard.push(line);
	console.log(`${((Date.now() - began) / 1e3).toFixed(0).padStart(4)} s  ${line}`);
};
const page = await context.newPage();
async function open(path) {
	note(`== ${path}`);
	await page.goto(`${site.address}${path}`, { waitUntil: "networkidle" });
	await page.evaluate(() => window.addEventListener("click", (event) => event.stopImmediatePropagation(), {
		capture: true,
		once: true
	}));
	await navigateNVDAtoWebContent({
		nvda,
		page,
		applicationName: "Google Chrome",
		capture: true
	});
}
async function hear(what, command, times = 1) {
	const from = heard.length;
	for (let time = 0; time < times; time++) {
		await (typeof command === "string" ? nvda.press(command) : nvda.perform(command));
		note(`${what}: ${await nvda.lastSpokenPhrase()}`);
	}
	return heard.slice(from).join("\n");
}
async function until(words, what, command, most = 40) {
	for (let time = 0; time < most; time++) if (words.test(await hear(what, command))) return heard.at(-1) ?? "";
	return assert.fail(`${words} was not heard`);
}
const walks = {
	async "the map has an equal table that is read row by row"() {
		await open("/");
		assert.match(await hear("next heading", go.moveToNextHeading), /heading/i);
		await hear("end of the page", "Control+End");
		await until(/The same grids as a table/, "button before", go.moveToPreviousButton, 8);
		await hear("Enter", "Enter");
		await until(/table/i, "next table", go.moveToNextTable, 3);
		await until(/column 1/i, "down", go.moveToNext, 6);
		const rows = await hear("next row", go.moveToNextRow, 4);
		assert.match(rows, /row 2/i);
		assert.match(await hear("next column", go.moveToNextColumn, 3), /From sunset at that moment|Demand/);
	},
	async "a grid on the map says its name, its demand and its state"() {
		await open("/");
		await until(/GW|MW/, "Tab", "Tab", 12);
		await hear("arrow", "ArrowRight", 2);
	},
	async "the findings are read by their headings"() {
		await open("/findings");
		const told = await hear("next heading", go.moveToNextHeading, 6);
		assert.match(told, /When clocks change/);
		assert.match(told, /What weakens it/);
	},
	async "your home answers in words and says what a moved load changes"() {
		await open("/your-home");
		await until(/Look at a sample home/, "Tab", "Tab", 12);
		await hear("Enter", "Enter");
		await page.getByText("Close this file").waitFor();
		await page.waitForTimeout(1500);
		assert.match(await hear("focus is at", go.reportCurrentFocus), /Your evening peaks at/);
		await until(/Move it to/, "Tab", "Tab", 14);
		const before = (await nvda.spokenPhraseLog()).length;
		await hear("arrow", "ArrowRight", 2);
		await page.waitForTimeout(2500);
		const after = (await nvda.spokenPhraseLog()).slice(before).join(" | ");
		note(`after the slider: ${after}`);
		assert.match(after, /The top of the evening/);
	}
};
let failed = 0;
await nvda.start({ capture: true });
note("NVDA with Google Chrome on Windows");
for (const [name, walk] of Object.entries(walks)) try {
	await walk();
	console.log(`passed  ${name}`);
} catch (error) {
	failed += 1;
	console.log(`FAILED  ${name}\n        ${error.message.split("\n").slice(0, 4).join("\n        ")}`);
}
await nvda.stop();
await browser.close();
site.close();
writeFileSync(target, `${heard.join("\n")}\n`);
process.exitCode = failed ? 1 : 0;
export {};
