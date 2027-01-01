import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
// ../packages/malar/malar.js
const R = Math.PI / 180;
const wrap = (x, m) => (x % m + m) % m;
function sun(time) {
	const d = +time / 864e5 - 10957.5;
	const g = (357.529 + .98560028 * d) * R;
	const l = (280.459 + .98564736 * d + 1.915 * Math.sin(g) + .02 * Math.sin(2 * g)) * R;
	const e = (23.439 - 36e-8 * d) * R;
	const ra = Math.atan2(Math.cos(e) * Math.sin(l), Math.cos(l)) / R;
	const lon = wrap(ra - (280.46061837 + 360.98564736629 * d) + 180, 360) - 180;
	return {
		lat: Math.asin(Math.sin(e) * Math.sin(l)) / R,
		lon
	};
}
const span = (lat, dec, altitude) => (Math.sin(altitude * R) - Math.sin(lat * R) * Math.sin(dec * R)) / (Math.cos(lat * R) * Math.cos(dec * R));
function fromSunset(lat, lon, time) {
	const s = sun(time);
	const c = span(lat, s.lat, -.833);
	if (Math.abs(c) >= 1) return null;
	const angle = wrap(lon - s.lon + 180, 360) - 180;
	return wrap((angle - Math.acos(c) / R) / 15 + 12, 24) - 12;
}
// ../packages/live/src/definitions.ts
const MINUTE$1 = 6e4;
const HOUR = 60 * MINUTE$1;
const DAY$1 = 24 * HOUR;
const WINDOW = {
	opens: -2,
	closes: 6
};
const COVERED = .8;
const clocks = /* @__PURE__ */ new Map();
function clockOf(zone) {
	const known = clocks.get(zone);
	if (known) return known;
	const clock = {
		format: new Intl.DateTimeFormat("en-US", {
			timeZone: zone,
			hourCycle: "h23",
			year: "numeric",
			month: "numeric",
			day: "numeric",
			hour: "numeric",
			minute: "numeric"
		}),
		days: /* @__PURE__ */ new Map()
	};
	clocks.set(zone, clock);
	return clock;
}
const isoDate = (local) => new Date(local).toISOString().slice(0, 10);
function exactOffset(format, time) {
	const minute = Math.floor(time / MINUTE$1) * MINUTE$1;
	const { year = 0, month = 1, day = 1, hour = 0, minute: past = 0 } = Object.fromEntries(format.formatToParts(minute).map(({ type, value }) => [type, Number(value)]));
	return Date.UTC(year, month - 1, day, hour, past) - minute;
}
function localTime(time, zone) {
	const { format, days } = clockOf(zone);
	const day = Math.floor(time / DAY$1);
	let steady = days.get(day);
	if (steady === void 0) {
		const first = exactOffset(format, day * DAY$1);
		steady = first === exactOffset(format, (day + 1) * DAY$1) ? first : null;
		days.set(day, steady);
	}
	return time + (steady ?? exactOffset(format, time));
}
function localParts(time, zone) {
	const local = localTime(time, zone);
	const past = local - Math.floor(local / DAY$1) * DAY$1;
	return {
		date: isoDate(local),
		hours: Math.floor(past / MINUTE$1) / 60
	};
}
function median(values) {
	const sorted = [...values].sort((a, b) => a - b);
	const middle = sorted.length >> 1;
	const upper = sorted[middle] ?? NaN;
	return sorted.length % 2 ? upper : ((sorted[middle - 1] ?? NaN) + upper) / 2;
}
const inWindow = (hours) => hours >= WINDOW.opens && hours <= WINDOW.closes;
function eveningDate(grid, time) {
	return localParts(time - (fromSunset(grid.lat, grid.lon, time) ?? 0) * HOUR, grid.time_zone).date;
}
function evenings(grid, start, step, every = step) {
	const dayOf = (time) => Math.floor(localTime(time, grid.time_zone) / DAY$1);
	const days = /* @__PURE__ */ new Map();
	const windows = /* @__PURE__ */ new Map();
	grid.series.forEach((value, slot) => {
		if (value === null) return;
		const time = start + slot * step;
		const day = dayOf(time);
		days.set(day, days.get(day) ?? []);
		days.get(day)?.push(value);
		const hours = fromSunset(grid.lat, grid.lon, time);
		if (hours === null || !inWindow(hours)) return;
		const evening = dayOf(time - hours * HOUR);
		windows.set(evening, windows.get(evening) ?? []);
		windows.get(evening)?.push({
			time,
			value
		});
	});
	const daySlots = DAY$1 / every;
	const windowSlots = (WINDOW.closes - WINDOW.opens) * HOUR / every;
	const found = [];
	for (const [number, window] of windows) {
		const day = days.get(number) ?? [];
		if (day.length < COVERED * daySlots || window.length < COVERED * windowSlots) continue;
		const highest = (items) => items.reduce((best, item) => item.value > best.value ? item : best);
		const climbed = window.filter((item, index) => index > 0 && item.value > (window[index - 1]?.value ?? item.value));
		const peak = highest(window).value;
		const top = climbed.length > 0 ? highest(climbed) : null;
		found.push({
			date: isoDate(number * DAY$1),
			low: Math.min(...day),
			peak,
			peakAt: top && top.value >= .97 * peak ? top.time : null
		});
	}
	return found.sort((a, b) => a.date.localeCompare(b.date));
}
function clockFrom(noon, hours) {
	return hours < noon - 12 ? hours + 24 : hours;
}
function usual(grid, past, tonight) {
	const rest = new Set(grid.rest);
	const oldest = (/* @__PURE__ */ new Date(Date.parse(tonight) - 28 * DAY$1)).toISOString().slice(0, 10);
	const alike = past.filter(({ date }) => date < tonight && date >= oldest && rest.has(date) === rest.has(tonight));
	if (alike.length < 3) return null;
	const tops = alike.flatMap(({ peakAt }) => peakAt === null ? [] : [clockFrom(18, localParts(peakAt, grid.time_zone).hours)]);
	return {
		low: median(alike.map(({ low }) => low)),
		peak: median(alike.map(({ peak }) => peak)),
		peakClock: tops.length * 2 > alike.length ? median(tops) % 24 : null,
		days: alike.length
	};
}
const learned = /* @__PURE__ */ new WeakMap();
function averagedOver({ sources }, { averaged_minutes, source }) {
	return (averaged_minutes ?? sources[source]?.averaged_minutes ?? 0) * MINUTE$1;
}
function usualEvening(world, grid, tonight) {
	const given = grid.usual?.[tonight];
	if (given !== void 0) return given;
	const step = world.step_minutes * MINUTE$1;
	const interval = (world.sources[grid.source]?.interval_minutes ?? 0) * MINUTE$1;
	const every = averagedOver(world, grid) >= step ? step : Math.max(step, interval);
	const held = learned.get(grid) ?? {
		past: evenings(grid, Date.parse(world.start), step, every),
		usual: /* @__PURE__ */ new Map()
	};
	learned.set(grid, held);
	const oldest = (/* @__PURE__ */ new Date(Date.parse(tonight) - 28 * DAY$1)).toISOString().slice(0, 10);
	const recent = held.past.filter(({ date }) => date >= oldest && date < tonight);
	const found = held.usual.get(tonight) ?? (recent.length < 14 ? null : usual(grid, recent, tonight));
	held.usual.set(tonight, found);
	return found;
}
// ../packages/live/src/files.ts
const MINUTE = 6e4;
const DAY = 1440 * MINUTE;
function usualSince(world, grid, first) {
	const end = Date.parse(world.start) + grid.series.length * world.step_minutes * MINUTE;
	const dates = /* @__PURE__ */ new Set();
	if (grid.latest) dates.add(eveningDate(grid, Date.parse(grid.latest.measured_at)));
	for (let time = first; time <= end + DAY; time += 60 * MINUTE) dates.add(eveningDate(grid, time));
	return Object.fromEntries([...dates].map((date) => [date, usualEvening(world, grid, date)]));
}
function recent(world) {
	const step = world.step_minutes * MINUTE;
	const start = Date.parse(world.start);
	const length = Math.max(0, ...world.grids.map(({ series }) => series.length));
	const skipped = Math.max(0, length - 3 * DAY / step);
	const first = start + skipped * step;
	return {
		...world,
		start: new Date(first).toISOString(),
		grids: world.grids.map((grid) => ({
			...grid,
			rest: [],
			series: grid.series.slice(skipped),
			usual: usualSince(world, grid, first)
		}))
	};
}
function pasts({ start, step_minutes, grids }) {
	return grids.map(({ id, series }) => ({
		id,
		start,
		step_minutes,
		series
	}));
}
new Intl.DateTimeFormat("en-GB", {
	timeZone: "UTC",
	day: "numeric",
	month: "short"
});
// ../packages/live/bin/publish.ts
const [from, to] = process.argv.slice(2);
if (!from || !to) throw new Error("Usage: publish <folder of the data branch> <folder to fill>");
const world = JSON.parse(readFileSync(join(from, "world.json"), "utf8"));
mkdirSync(join(to, "grids"), { recursive: true });
writeFileSync(join(to, "now.json"), JSON.stringify(recent(world)));
for (const past of pasts(world)) writeFileSync(join(to, "grids", `${past.id}.json`), JSON.stringify(past));
for (const name of [
	"world.json",
	"countries.json",
	"status.json"
]) if (existsSync(join(from, name))) copyFileSync(join(from, name), join(to, name));
console.log(`${world.grids.length} grids of ${world.generated_at} written to ${to}`);
export {};
