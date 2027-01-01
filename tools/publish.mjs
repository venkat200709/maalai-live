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
const MINUTE$3 = 6e4;
const HOUR$1 = 60 * MINUTE$3;
const DAY$2 = 24 * HOUR$1;
const WINDOW = {
	opens: -2,
	closes: 6
};
const EVENING = {
	from: 0,
	to: 4
};
const CLOSE = .97;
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
	const minute = Math.floor(time / MINUTE$3) * MINUTE$3;
	const { year = 0, month = 1, day = 1, hour = 0, minute: past = 0 } = Object.fromEntries(format.formatToParts(minute).map(({ type, value }) => [type, Number(value)]));
	return Date.UTC(year, month - 1, day, hour, past) - minute;
}
function localTime(time, zone) {
	const { format, days } = clockOf(zone);
	const day = Math.floor(time / DAY$2);
	let steady = days.get(day);
	if (steady === void 0) {
		const first = exactOffset(format, day * DAY$2);
		steady = first === exactOffset(format, (day + 1) * DAY$2) ? first : null;
		days.set(day, steady);
	}
	return time + (steady ?? exactOffset(format, time));
}
function localParts(time, zone) {
	const local = localTime(time, zone);
	const past = local - Math.floor(local / DAY$2) * DAY$2;
	return {
		date: isoDate(local),
		hours: Math.floor(past / MINUTE$3) / 60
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
	return localParts(time - (fromSunset(grid.lat, grid.lon, time) ?? 0) * HOUR$1, grid.time_zone).date;
}
function evenings(grid, start, step, every = step) {
	const dayOf = (time) => Math.floor(localTime(time, grid.time_zone) / DAY$2);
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
		const evening = dayOf(time - hours * HOUR$1);
		windows.set(evening, windows.get(evening) ?? []);
		windows.get(evening)?.push({
			time,
			value
		});
	});
	const daySlots = DAY$2 / every;
	const windowSlots = (WINDOW.closes - WINDOW.opens) * HOUR$1 / every;
	const found = [];
	for (const [number, window] of windows) {
		const day = days.get(number) ?? [];
		if (day.length < .8 * daySlots || window.length < .8 * windowSlots) continue;
		const highest = (items) => items.reduce((best, item) => item.value > best.value ? item : best);
		const climbed = window.filter((item, index) => index > 0 && item.value > (window[index - 1]?.value ?? item.value));
		const peak = highest(window).value;
		const top = climbed.length > 0 ? highest(climbed) : null;
		found.push({
			date: isoDate(number * DAY$2),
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
	const oldest = (/* @__PURE__ */ new Date(Date.parse(tonight) - 28 * DAY$2)).toISOString().slice(0, 10);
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
	return (averaged_minutes ?? sources[source]?.averaged_minutes ?? 0) * MINUTE$3;
}
function paceOf(world, grid) {
	const step = world.step_minutes * MINUTE$3;
	const interval = (world.sources[grid.source]?.interval_minutes ?? 0) * MINUTE$3;
	return averagedOver(world, grid) >= step ? step : Math.max(step, interval);
}
function usualEvening(world, grid, tonight) {
	const given = grid.usual?.[tonight];
	if (given !== void 0) return given;
	const held = learned.get(grid) ?? {
		past: evenings(grid, Date.parse(world.start), world.step_minutes * MINUTE$3, paceOf(world, grid)),
		usual: /* @__PURE__ */ new Map()
	};
	learned.set(grid, held);
	const oldest = (/* @__PURE__ */ new Date(Date.parse(tonight) - 28 * DAY$2)).toISOString().slice(0, 10);
	const recent = held.past.filter(({ date }) => date >= oldest && date < tonight);
	const found = held.usual.get(tonight) ?? (recent.length < 14 ? null : usual(grid, recent, tonight));
	held.usual.set(tonight, found);
	return found;
}
function risen(now, { low, peak }) {
	return peak <= low ? 0 : (now - low) / (peak - low);
}
function bloom(now, usual) {
	return Math.min(1, Math.max(0, risen(now, usual)));
}
const climbedTo = (value, before) => CLOSE * value > Math.min(...before);
function atEveningPeak(tonight, hours, expected) {
	const now = tonight.at(-1);
	if (now === void 0 || hours === null || !inWindow(hours)) return false;
	const highest = Math.max(...tonight);
	const before = tonight.at(-2);
	const after = before !== void 0 && before === highest;
	if (!climbedTo(after ? before : now, tonight)) return false;
	if (expected !== null && now >= .97 * Math.max(expected, highest)) return true;
	return before !== void 0 && now <= before && (now >= .97 * highest || after);
}
function wasEveningPeak(evening, index) {
	const then = evening[index];
	if (then === void 0) return false;
	return then >= .97 * Math.max(...evening) && climbedTo(then, evening.slice(0, index + 1));
}
function cameDown(evening) {
	const top = Math.max(...evening);
	return Math.min(...evening.slice(evening.lastIndexOf(top))) < CLOSE * top;
}
function windowAround(grid, start, step, at) {
	const hours = fromSunset(grid.lat, grid.lon, at);
	if (hours === null || !inWindow(hours)) return {
		soFar: [],
		later: [],
		over: false
	};
	const slotOf = (edge) => (at + (edge - hours) * HOUR$1 - start) / step;
	const [first, last] = [Math.max(0, Math.ceil(slotOf(WINDOW.opens))), Math.floor(slotOf(WINDOW.closes))];
	const here = Math.floor((at - start) / step);
	const held = (from, to) => grid.series.slice(from, to).filter((value) => value !== null);
	return {
		soFar: held(first, here + 1),
		later: held(here + 1, last + 1),
		over: grid.series.findLastIndex((value) => value !== null) >= last
	};
}
function phaseOf(hours, peak, settled, evening, index) {
	if (hours === null) return null;
	if (hours < WINDOW.opens) return "before";
	if (hours > WINDOW.closes) return "after";
	if (peak) return "peak";
	const highest = Math.max(...evening);
	if (settled && !evening.some((_, slot) => wasEveningPeak(evening, slot))) return "level";
	if (settled && !cameDown(evening)) return "high";
	return evening.slice(0, index + 1).includes(highest) && evening[index] !== highest ? "below" : "climbing";
}
function judged(world, grid, now, newest, past = false) {
	const source = world.sources[grid.source];
	const step = world.step_minutes * MINUTE$3;
	const interval = (source?.interval_minutes ?? 0) * MINUTE$3;
	const averaged = averagedOver(world, grid);
	const until = newest && newest.at + averaged;
	const hours = fromSunset(grid.lat, grid.lon, now);
	const normal = usualEvening(world, grid, eveningDate(grid, newest?.at ?? now));
	const lasts = newest && newest.at + Math.max(step, averaged || interval);
	const outOfDate = until === null || lasts === null ? true : past ? now >= lasts : now - until > 3 * Math.max(interval, 15 * MINUTE$3);
	const then = newest && fromSunset(grid.lat, grid.lon, newest.at);
	const { soFar, later, over } = newest ? windowAround(grid, Date.parse(world.start), step, newest.at) : {
		soFar: [],
		later: [],
		over: false
	};
	const tonight = newest ? [...soFar.slice(0, -1), newest.megawatts] : [];
	const evening = past ? [...tonight, ...later] : tonight;
	const index = tonight.length - 1;
	const expected = normal?.peakClock == null ? null : normal.peak;
	const fresh = !outOfDate && normal !== null && hours !== null && inWindow(hours);
	const settled = past && over;
	const peak = fresh && (settled ? cameDown(evening) : atEveningPeak(tonight, then, expected)) && (!past || then !== null && inWindow(then) && wasEveningPeak(evening, index));
	return {
		grid,
		hours,
		megawatts: newest?.megawatts ?? null,
		measuredAt: newest?.at ?? null,
		measuredUntil: until,
		usual: normal,
		bloom: normal && newest ? bloom(newest.megawatts, normal) : null,
		rise: normal && newest ? risen(newest.megawatts, normal) : null,
		highest: tonight.length > 0 ? Math.max(...tonight) : null,
		top: later.length > 0 && past ? Math.max(...later) : null,
		read: newest && fromSunset(grid.lat, grid.lon, newest.at + averaged / 2),
		peak,
		past,
		settled,
		phase: phaseOf(hours, peak, settled, evening, index),
		evening: hours !== null && hours >= EVENING.from && hours <= EVENING.to,
		outOfDate,
		learning: normal === null,
		visitor: null
	};
}
function visitorOf(world, grid, moment) {
	const step = world.step_minutes * MINUTE$3;
	const told = grid.live_then?.[Math.floor((moment - Date.parse(world.watched_from ?? "")) / step)];
	if (told === void 0) return null;
	const slot = Math.floor((moment - Date.parse(world.start)) / step) - Number.parseInt(told, 36);
	const megawatts = grid.series[slot];
	if (megawatts == null) return {
		live: false,
		peak: false
	};
	return {
		live: true,
		peak: judged(world, grid, moment, {
			at: Date.parse(world.start) + slot * step,
			megawatts
		}).peak
	};
}
function stateAt(world, grid, moment) {
	const start = Date.parse(world.start);
	const step = world.step_minutes * MINUTE$3;
	const length = Math.max(step, averagedOver(world, grid));
	const last = Math.floor((moment - start) / step);
	const back = grid.series.slice(0, last + 1).findLastIndex((value) => value !== null);
	const megawatts = grid.series[back];
	if (megawatts == null) return judged(world, grid, moment, null, true);
	return {
		...judged(world, grid, moment, {
			at: Math.floor((start + back * step) / length) * length,
			megawatts
		}, true),
		visitor: visitorOf(world, grid, moment)
	};
}
// ../packages/live/src/film.ts
const MINUTE$2 = 6e4;
const DAY$1 = 24 * (60 * MINUTE$2);
const WHOLE = .95;
const SOON = 2;
function silenceAt({ silences = [] }, moment) {
	return silences.find(({ from, until }) => Date.parse(from) <= moment && moment < Date.parse(until)) ?? null;
}
function daysOf(world, grid) {
	const start = Date.parse(world.start);
	const step = world.step_minutes * MINUTE$2;
	const days = /* @__PURE__ */ new Map();
	grid.series.forEach((value, slot) => {
		if (value === null) return;
		const time = start + slot * step;
		const { date, hours } = localParts(time, grid.time_zone);
		days.set(date, days.get(date) ?? []);
		days.get(date)?.push({
			value,
			time,
			clock: hours
		});
	});
	return [...days].flatMap(([date, day]) => {
		if (day.length < WHOLE * DAY$1 / paceOf(world, grid)) return [];
		const top = day.reduce((best, one) => one.value > best.value ? one : best);
		const hours = fromSunset(grid.lat, grid.lon, top.time + step / 2);
		const evening = hours !== null && inWindow(hours) && eveningDate(grid, top.time) === date;
		return [{
			date,
			clock: top.clock,
			evening,
			soon: evening && hours >= 0 && hours <= SOON
		}];
	});
}
// ../packages/live/src/record.ts
const MINUTE$1 = 6e4;
const HOUR = 60 * MINUTE$1;
const HOLDS = 6;
const UNREAD = ".";
const share = (part, all) => all > 0 ? Math.round(100 * part / all) / 100 : 0;
function liveShare(world, { live_then = "" }) {
	const first = Date.parse(world.watched_from ?? "");
	const watched = [...live_then].filter((told, slot) => told !== UNREAD && !silenceAt(world, first + slot * world.step_minutes * MINUTE$1));
	return watched.length > 0 ? watched.filter((told) => told !== "-").length / watched.length : void 0;
}
function silent({ watched_from, generated_at, silences = [] }) {
	const first = Date.parse(watched_from ?? generated_at);
	const hours = (from, until) => Math.max(0, Date.parse(until) - from) / HOUR;
	const held = silences.map(({ from, until }) => hours(Math.max(first, Date.parse(from)), until));
	return {
		hours: Math.round(held.reduce((sum, one) => sum + one, 0)),
		of: Math.round(hours(first, generated_at))
	};
}
function month(world) {
	const counts = /* @__PURE__ */ new Map();
	for (const { date, evening } of world.grids.flatMap((grid) => daysOf(world, grid))) {
		const day = counts.get(date) ?? {
			date,
			whole: 0,
			evening: 0
		};
		counts.set(date, {
			date,
			whole: day.whole + 1,
			evening: day.evening + Number(evening)
		});
	}
	const days = [...counts.values()].filter(({ whole }) => 2 * whole > world.grids.length).sort((a, b) => a.date.localeCompare(b.date)).slice(-28);
	const ranked = days.map(({ date, whole, evening }) => ({
		date,
		share: share(evening, whole)
	})).sort((a, b) => a.share - b.share);
	const [lowest, highest, last] = [
		ranked[0],
		ranked.at(-1),
		days.at(-1)
	];
	if (!lowest || !highest || !last) return null;
	const sum = (key) => days.reduce((total, day) => total + day[key], 0);
	return {
		days: days.length,
		whole: sum("whole"),
		evening: sum("evening"),
		until: last.date,
		lowest,
		highest
	};
}
function record(world) {
	const start = Date.parse(world.start);
	const step = world.step_minutes * MINUTE$1;
	let [seen, early, stays] = [
		0,
		0,
		0
	];
	const still = Array.from({ length: HOLDS }, () => ({
		same: 0,
		all: 0
	}));
	const dates = /* @__PURE__ */ new Set();
	const evenings = {
		peak: /* @__PURE__ */ new Set(),
		high: /* @__PURE__ */ new Set()
	};
	for (const grid of world.grids) {
		const length = Math.max(step, averagedOver(world, grid));
		const peaks = grid.series.map((megawatts, slot) => {
			if (megawatts === null) return null;
			const time = start + slot * step;
			const hours = fromSunset(grid.lat, grid.lon, time);
			if (hours === null || !inWindow(hours)) return false;
			const { settled, phase, learning } = stateAt(world, grid, time);
			if (settled && !learning && (phase === "peak" || phase === "high")) evenings[phase].add(`${grid.id} ${eveningDate(grid, time)}`);
			const at = Math.floor(time / length) * length;
			return judged(world, grid, at + length, {
				at,
				megawatts
			}).peak;
		});
		peaks.forEach((peak, slot) => {
			if (!peak) return;
			const time = start + slot * step;
			const ends = (time + step) % length === 0;
			still.forEach((count, index) => {
				const later = ends ? peaks[slot + index + 1] : null;
				if (later == null) return;
				count.all += 1;
				count.same += Number(later);
			});
			const { settled, megawatts, top, phase } = stateAt(world, grid, time);
			if (!settled) return;
			dates.add(eveningDate(grid, time));
			const rose = top !== null && (megawatts ?? 0) < .97 * top;
			seen += 1;
			early += Number(rose);
			stays += Number(!rose && phase === "high");
		});
	}
	const holds = still.map(({ same, all }) => share(same, all));
	return {
		since: world.watched_from ?? null,
		silent: silent(world),
		days: dates.size,
		seen,
		early,
		stays,
		peaks: evenings.peak.size,
		high: evenings.high.size,
		holds,
		month: month(world)
	};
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
	const watched = Date.parse(world.watched_from ?? "");
	const unseen = Math.max(0, (first - watched) / step) || 0;
	return {
		...world,
		start: new Date(first).toISOString(),
		watched_from: watched ? new Date(watched + unseen * step).toISOString() : null,
		grids: world.grids.map((grid) => ({
			...grid,
			rest: [],
			live_then: grid.live_then?.slice(unseen),
			live_share: liveShare(world, grid),
			live_ever: /[^.-]/.test(grid.live_then ?? ""),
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
writeFileSync(join(to, "now.json"), JSON.stringify({
	...recent(world),
	kept: record(world)
}));
for (const past of pasts(world)) writeFileSync(join(to, "grids", `${past.id}.json`), JSON.stringify(past));
for (const name of [
	"world.json",
	"countries.json",
	"status.json"
]) if (existsSync(join(from, name))) copyFileSync(join(from, name), join(to, name));
console.log(`${world.grids.length} grids of ${world.generated_at} written to ${to}`);
export {};
