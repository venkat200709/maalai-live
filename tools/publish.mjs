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
const MINUTE$4 = 6e4;
const HOUR$3 = 60 * MINUTE$4;
const DAY$2 = 24 * HOUR$3;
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
	const minute = Math.floor(time / MINUTE$4) * MINUTE$4;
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
		hours: Math.floor(past / MINUTE$4) / 60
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
	return localParts(time - (fromSunset(grid.lat, grid.lon, time) ?? 0) * HOUR$3, grid.time_zone).date;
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
		const evening = dayOf(time - hours * HOUR$3);
		windows.set(evening, windows.get(evening) ?? []);
		windows.get(evening)?.push({
			time,
			value
		});
	});
	const daySlots = DAY$2 / every;
	const windowSlots = (WINDOW.closes - WINDOW.opens) * HOUR$3 / every;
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
	return (averaged_minutes ?? sources[source]?.averaged_minutes ?? 0) * MINUTE$4;
}
function paceOf(world, grid) {
	const step = world.step_minutes * MINUTE$4;
	const interval = (world.sources[grid.source]?.interval_minutes ?? 0) * MINUTE$4;
	return averagedOver(world, grid) >= step ? step : Math.max(step, interval);
}
function usualEvening(world, grid, tonight) {
	const given = grid.usual?.[tonight];
	if (given !== void 0) return given;
	const held = learned.get(grid) ?? {
		past: evenings(grid, Date.parse(world.start), world.step_minutes * MINUTE$4, paceOf(world, grid)),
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
	const slotOf = (edge) => (at + (edge - hours) * HOUR$3 - start) / step;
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
	const step = world.step_minutes * MINUTE$4;
	const interval = (source?.interval_minutes ?? 0) * MINUTE$4;
	const averaged = averagedOver(world, grid);
	const until = newest && newest.at + averaged;
	const hours = fromSunset(grid.lat, grid.lon, now);
	const normal = usualEvening(world, grid, eveningDate(grid, newest?.at ?? now));
	const lasts = newest && newest.at + Math.max(step, averaged || interval);
	const outOfDate = until === null || lasts === null ? true : past ? now >= lasts : now - until > 3 * Math.max(interval, 15 * MINUTE$4);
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
	const step = world.step_minutes * MINUTE$4;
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
function stateOf(world, grid, now) {
	const { latest } = grid;
	return judged(world, grid, now, latest && {
		at: Date.parse(latest.measured_at),
		megawatts: latest.megawatts
	});
}
function stateAt(world, grid, moment) {
	const start = Date.parse(world.start);
	const step = world.step_minutes * MINUTE$4;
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
function worldState(worlds, now) {
	return worlds.flatMap((world) => world.grids.map((grid) => stateOf(world, grid, now))).sort((a, b) => (b.megawatts ?? 0) - (a.megawatts ?? 0));
}
// ../packages/live/src/film.ts
const MINUTE$3 = 6e4;
const DAY$1 = 24 * (60 * MINUTE$3);
const WHOLE = .95;
const SOON = 2;
const LARGE = .1;
function film(worlds, from, until) {
	const step = (worlds[0]?.step_minutes ?? 30) * MINUTE$3;
	const first = Math.floor(from / step) * step;
	const moments = [];
	for (let moment = first; moment <= until; moment += step) moments.push(worlds.flatMap((world) => world.grids.map((grid) => stateAt(world, grid, moment))));
	return {
		from: first,
		step,
		moments
	};
}
function silenceAt({ silences = [] }, moment) {
	return silences.find(({ from, until }) => Date.parse(from) <= moment && moment < Date.parse(until)) ?? null;
}
const held$1 = (states) => states.reduce((sum, { megawatts }) => sum + Math.max(0, megawatts ?? 0), 0);
function peakHomes(states, homes) {
	const within = /* @__PURE__ */ new Map();
	for (const state of states) {
		const name = homes.get(state.grid.id) ?? state.grid.name;
		within.set(name, [...within.get(name) ?? [], state]);
	}
	const size = ({ grids }) => grids[0]?.megawatts ?? 0;
	return [...within].flatMap(([name, all]) => {
		const grids = all.filter(({ peak, outOfDate }) => peak && !outOfDate).sort((a, b) => (b.megawatts ?? 0) - (a.megawatts ?? 0));
		const large = grids.length === all.length || held$1(grids) >= .1 * held$1(all);
		return grids.length > 0 ? [{
			name,
			grids,
			large
		}] : [];
	}).sort((a, b) => Number(b.large) - Number(a.large) || size(b) - size(a));
}
function lastPeak(worlds, now, homes) {
	const step = (worlds[0]?.step_minutes ?? 30) * MINUTE$3;
	const newest = Math.floor(now / step) * step;
	for (let moment = newest; moment > newest - DAY$1; moment -= step) {
		const [states = []] = film(worlds, moment, moment).moments;
		const large = peakHomes(states, homes).filter((home) => home.large);
		if (large.length > 0) return {
			moment,
			homes: large
		};
	}
	return null;
}
function daysOf(world, grid) {
	const start = Date.parse(world.start);
	const step = world.step_minutes * MINUTE$3;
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
// ../packages/live/src/words.ts
function power(megawatts) {
	const sign = Math.round(megawatts) < 0 ? "−" : "";
	const size = Math.abs(megawatts);
	if (Math.round(size) < 1e3) return `${sign}${Math.round(size)} MW`;
	return `${sign}${(size / 1e3).toFixed(size < 99950 ? 1 : 0)} GW`;
}
function percent(share) {
	const size = Math.round(Math.abs(share) * 100);
	return `${share < 0 && size > 0 ? "−" : ""}${size}%`;
}
function clock(hours) {
	const minutes = Math.round(hours * 60) % 1440;
	return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
}
const HOUR$2 = 36e5;
const HALF_HOUR = HOUR$2 / 2;
const dayMonth = new Intl.DateTimeFormat("en-GB", {
	timeZone: "UTC",
	day: "numeric",
	month: "short"
});
function measured({ grid, measuredAt, measuredUntil }, now) {
	if (measuredAt === null) return "None";
	const { date } = localParts(measuredAt, grid.time_zone);
	const day = date === localParts(now, grid.time_zone).date ? "" : `${dayMonth.format(Date.parse(date))}, `;
	const [from, to] = [measuredAt, measuredUntil ?? measuredAt].map((time) => clock(localParts(time, grid.time_zone).hours));
	return `${day}${from}${from === to ? "" : ` to ${to}`}`;
}
function listed(names) {
	if (names.length < 2) return names.join("");
	return `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}
function lasting(hours) {
	const minutes = Math.round(Math.abs(hours) * 60);
	if (minutes < 60) return `${minutes} min`;
	return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")} min`;
}
function endedAgo({ measuredUntil }, now) {
	return lasting(Math.max(0, now - (measuredUntil ?? now)) / HOUR$2);
}
function utc(moment) {
	return `${clock(moment / HOUR$2 % 24)} UTC, ${dayMonth.format(moment)}`;
}
function homesOf(countries) {
	const shared = countries.filter(({ grids }) => grids.length > 1);
	return new Map(shared.flatMap(({ name, grids }) => grids.map((id) => [id, name.replace(/ of America$/, "")])));
}
const the = (name) => /^(United|Netherlands|Faroe)/.test(name) ? `the ${name}` : name;
const short = ({ grid }) => grid.name.replace(/ \(.*\)$/, "");
function within(state, home) {
	const ending = [
		` of the ${home}`,
		` of ${home}`,
		` ${home}`
	].find((end) => short(state).endsWith(end));
	return ending ? short(state).slice(0, -ending.length) : short(state);
}
const ownName = (state, home) => short(state).startsWith(home) || /^(North|South|East|West)(ern)?$/.test(within(state, home));
function placesWords(states, homes, others = 0) {
	const parts = [];
	const shared = /* @__PURE__ */ new Map();
	for (const state of states) {
		const home = homes.get(state.grid.id);
		if (!home || ownName(state, home)) {
			parts.push(the(short(state)));
			continue;
		}
		if (!shared.has(home)) parts.push(home);
		shared.set(home, [...shared.get(home) ?? [], within(state, home)]);
	}
	const told = [
		...[...shared].map(([home, names]) => `${listed(names)} in ${the(home)}`),
		...parts.filter((part) => !shared.has(part)),
		...others > 0 ? [`${others} more`] : []
	];
	if (told.length > 1 && shared.size > 0) return `${told.slice(0, -1).join(", ")}, and ${told.at(-1)}`;
	return listed(told);
}
const isCurrent = (state) => !state.outOfDate && state.megawatts !== null;
const bySize = (a, b) => (b.megawatts ?? 0) - (a.megawatts ?? 0);
function sorted(states) {
	const all = [...states].sort(bySize);
	const current = all.filter(isCurrent);
	return {
		current,
		evenings: current.filter(({ evening }) => evening),
		peaks: current.filter(({ peak }) => peak),
		unread: all.filter((state) => state.evening && !isCurrent(state))
	};
}
function named(states, homes, past = false) {
	const { evenings, peaks, unread } = sorted(states);
	const leading = peakHomes(states, homes).flatMap(({ grids }) => grids.slice(0, 1));
	if (past && leading.length > 0) return leading.slice(0, 3);
	return (evenings.length > 0 ? [...evenings, ...unread] : peaks).slice(0, 3);
}
function eveningWords(states, homes, past = false) {
	const { evenings, unread } = sorted(states);
	const told = [...evenings, ...unread];
	if (told.length === 0) return "";
	const places = placesWords(told.slice(0, 3), homes, told.length - 3);
	const none = past ? ", but we hold no reading from there" : ", but no fresh reading has come from there";
	const some = `, ${unread.length} of them without a ${past ? "" : "fresh "}reading`;
	const but = evenings.length === 0 ? none : unread.length > 0 ? some : "";
	return `Of the grids we read, it ${past ? "was evening" : "is evening now"} in ${places}${but}.`;
}
function peakPlaces(found, homes) {
	const where = found.map(({ name, grids, large }) => {
		if (large) return the(name);
		return grids.length === 1 ? placesWords(grids, homes) : `parts of ${the(name)}`;
	});
	const others = where.length - 3;
	const rest = others > 0 ? [`${others} more ${others === 1 ? "place" : "places"}`] : [];
	return listed([...where.slice(0, 3), ...rest]);
}
function highest({ peak, megawatts, highest }) {
	if (!peak || !megawatts || !highest) return "";
	const gap = Math.round((1 - megawatts / highest) * 100);
	return ` That is ${gap > 0 ? `${gap}% below` : "about"} its highest of this evening so far.`;
}
function holding(state, now, kept) {
	if (!state.peak || !kept || kept.seen === 0) return "";
	const age = Math.max(0, now - (state.measuredUntil ?? now));
	const share = kept.holds[Math.min(kept.holds.length - 1, Math.floor(age / HALF_HOUR))];
	return ` Of such peaks, ${Math.round((share ?? 0) * 100)}% still hold that long after the reading.`;
}
function usually(state) {
	const { usual, learning, megawatts } = state;
	if (!usual || learning || !megawatts || megawatts < 0) return "";
	if (usual.peakClock === null) return ` On days like this its demand usually falls through the evening.`;
	const gap = Math.round((usual.peak / megawatts - 1) * 100);
	const compared = gap === 0 ? "about as high" : `${Math.abs(gap)}% ${gap > 0 ? "higher" : "lower"}`;
	return ` On days like this its evening peak usually comes at ${clock(usual.peakClock)} and is ${compared}.`;
}
function newest(state, now) {
	const when = `${measured(state, now)} local time`;
	return `${the(short(state)).replace(/^t/, "T")} used ${power(state.megawatts ?? 0)} in its newest reading, ${when}, ${endedAgo(state, now)} ago.`;
}
function nextEvening(states) {
	const coming = states.filter(({ hours }) => hours !== null && hours < 0).sort((a, b) => (b.hours ?? 0) - (a.hours ?? 0))[0];
	return coming ? `Next of our grids is ${the(short(coming))}, where the sun sets in ${lasting(coming.hours ?? 0)}.` : "";
}
function learningWords(states, homes) {
	const waiting = sorted(states).current.filter(({ learning }) => learning);
	if (waiting.length === 0) return "";
	return ` Not judged yet: ${placesWords(waiting.slice(0, 2), homes, waiting.length - 2)}, whose usual evening we still learn.`;
}
function headline(states, homes, now, kept, last) {
	const { current, evenings, peaks } = sorted(states);
	const evening = eveningWords(states, homes);
	const first = evenings[0] ?? peaks[0];
	if (current.length === 0) {
		const ended = Math.max(...states.map(({ measuredUntil }) => measuredUntil ?? 0));
		return {
			title: "No grid has a fresh reading now.",
			detail: [ended > 0 ? `The newest one ended at ${utc(ended)}.` : "", evening].filter(Boolean).join(" ")
		};
	}
	if (first && peaks.length > 0) {
		const places = placesWords(named(states, homes), homes, peaks.length - 3);
		return {
			title: evenings.length > 0 ? evening : `The newest readings show the evening peak so far in ${places}.`,
			detail: newest(first, now) + highest(first) + holding(first, now, kept) + usually(first)
		};
	}
	const told = evening || "It is not evening in any of our grids now.";
	if (!last) return {
		title: told,
		detail: nextEvening(states)
	};
	const then = evening || `${told} ${nextEvening(states)}`;
	return {
		title: `Of the grids we can judge, the last evening peak was in ${peakPlaces(last.homes, homes)}, at ${utc(last.moment).slice(0, 9)}.`,
		detail: `No live flower is pink now.${learningWords(states, homes)} ${then} Last means the last half hour in which at least ${percent(LARGE)} of a country's demand was at its peak.`
	};
}
const neverLive = ({ live_ever }) => live_ever === false;
function neverWords(grids, kept) {
	const never = grids.filter(neverLive).map(({ name }) => the(name));
	if (!kept?.since || never.length === 0) return "";
	return `Never live at any half hour since ${utc(Date.parse(kept.since))}: ${listed(never)}.`;
}
// ../packages/live/src/reading.ts
const HOUR$1 = 36e5;
const MONTH = 708 * HOUR$1;
const longDay = new Intl.DateTimeFormat("en-GB", {
	timeZone: "UTC",
	dateStyle: "long"
});
function since(first, now) {
	if (!first || now - Date.parse(first) > MONTH) return "in the last 30 days";
	return `since ${longDay.format(Date.parse(first))}`;
}
function silence(health, now) {
	const { first_visit, longest_silence, silences, silent_hours } = health;
	if (!longest_silence || !first_visit) return "";
	const { from, until } = longest_silence;
	const hours = (Date.parse(until) - Date.parse(from)) / HOUR$1;
	const life = Math.min(720, (Date.parse(health.generated_at) - Date.parse(first_visit)) / HOUR$1);
	const often = silences === 1 ? "once" : `${silences} times`;
	const all = silences ? ` It was silent for more than an hour ${often}, together ${Math.round(silent_hours ?? 0)} of ${Math.round(life)} hours.` : "";
	return `We aim at a visit of the collector every 15 minutes, day and night, and it began on ${longDay.format(Date.parse(first_visit))}.${all} Its longest silence ${since(first_visit, now)} was ${lasting(hours)}, from ${utc(Date.parse(from))}. A source that offers only its present value lost those readings for good.`;
}
function firstWords(states, { countries, generated_at, live_share, collected_share }, health, kept, now) {
	const read = countries.filter(({ missing }) => missing === null);
	const missing = countries.filter((country) => country.missing !== null);
	const without = missing.filter(({ yearly_twh }) => yearly_twh === null).length;
	const live = states.filter(({ outOfDate }) => !outOfDate).length;
	const grids = states.map(({ grid }) => grid);
	return [
		`${states.length} grids in ${read.length} countries and territories are read. At ${utc(now)}, ${live} of them are live. At the last visit of the collector, ${utc(Date.parse(generated_at))}, the live ones covered ${percent(live_share)} of the world's yearly electricity demand, and ${percent(collected_share)} with those that report late. For the other ${missing.length} countries and territories we show a yearly figure with its year instead, and for ${without} of these we found none.`,
		silence(health, now),
		neverWords(grids, kept)
	];
}
const HOLDS$1 = 27e5;
const written = (text) => text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll("\"", "&quot;");
function spoken(world, held, health, now) {
	const states = worldState([world], now);
	const homes = homesOf(held.countries);
	const last = states.some(({ peak }) => peak) ? null : lastPeak([world], now, homes);
	const { title, detail } = headline(states, homes, now, world.kept, last);
	const [counts, silence, never] = firstWords(states, held, health, world.kept, now);
	return {
		"index.html": {
			headline: title,
			detail
		},
		"sources.html": {
			"read-counts": counts,
			"read-silence": silence,
			"read-never": never
		}
	};
}
function filled(page, words, now) {
	return Object.entries(words).reduce((text, [id, said]) => {
		const place = new RegExp(`(<(\\w+) id="${id}")(?: data-until="\\d+")?([^>]*>)[^<]*(</\\2>)`);
		if (!place.test(text)) throw new Error(`The page has no place for ${id}`);
		return text.replace(place, (_, start, _tag, rest, end) => `${start} data-until="${now + HOLDS$1}"${rest}${written(said)}${end}`);
	}, page);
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
// ../packages/live/bin/publish.ts
const [from, to, pages] = process.argv.slice(2);
if (!from || !to) throw new Error("Usage: publish <folder of the data branch> <folder to fill> [folder of the pages]");
const held = (name) => JSON.parse(readFileSync(join(from, name), "utf8"));
const world = held("world.json");
const now = {
	...recent(world),
	kept: record(world)
};
mkdirSync(join(to, "grids"), { recursive: true });
writeFileSync(join(to, "now.json"), JSON.stringify(now));
for (const past of pasts(world)) writeFileSync(join(to, "grids", `${past.id}.json`), JSON.stringify(past));
for (const name of [
	"world.json",
	"countries.json",
	"status.json"
]) if (existsSync(join(from, name))) copyFileSync(join(from, name), join(to, name));
if (pages) {
	const moment = Date.now();
	const words = spoken(now, held("countries.json"), held("status.json"), moment);
	for (const [name, said] of Object.entries(words)) {
		const page = join(pages, name);
		writeFileSync(page, filled(readFileSync(page, "utf8"), said, moment));
	}
}
console.log(`${world.grids.length} grids of ${world.generated_at} written to ${to}`);
export {};
