/* The real calendar and weather for Home. The home server reads them; this only gets titles, times and numbers.
   Every time is the home's time, also on a phone in another time zone. */
import {dayName, midnight, today} from './read.js';
import {homeTime, homeDay, there} from './cameras.js';
import {ago} from './services.js';

const EVERY = 60000, SOON = 1500;

/* Asks the home server again every minute, but only while a page that shows it is open. "keep": how many seconds an answer may be shown at most. */
export function createDays({ask, keep, now = () => Date.now()}) {
  let got = null, at = 0, lost = '', timer = 0; const watchers = new Set();
  const tell = () => { for (const watcher of [...watchers]) watcher(); };
  async function look() {
    clearTimeout(timer);
    if (!document.hidden) { try { got = await ask(); at = now(); lost = ''; } catch (error) { lost = error.message; } tell(); }
    if (watchers.size) { clearTimeout(timer); timer = setTimeout(look, !lost && got?.looking ? SOON : EVERY); }
  }
  const seen = () => { if (!document.hidden) { tell(); look(); } };
  return {
    /* {state: 'waiting' | 'unknown' | 'read', why, age, ...}. With a "why" next to 'read' this is the last answer, and there is no newer one. */
    get() {
      const past = got ? Math.max(0, (now() - at) / 1000) : 0, age = (got?.age || 0) + past;
      if (!got || age > keep) return {state: lost ? 'unknown' : 'waiting', why: lost};
      return {...got, age, past, why: lost || got.why || ''};
    },
    watch(fn) {
      watchers.add(fn); if (watchers.size === 1) { document.addEventListener('visibilitychange', seen); look(); }
      return () => { watchers.delete(fn); if (!watchers.size) { clearTimeout(timer); document.removeEventListener('visibilitychange', seen); } };
    }
  };
}

/* ---------- The calendar ---------- */
const HOUR = 3600000, OLD = 1500;   // an answer older than this many seconds gets its age next to it
/* The next days at home: what they are called, and the date. Without a clock it is this device's own day. */
export const dayAt = (day, clock, now = today().getTime()) => { const d = clock ? new Date((homeDay(now, clock) + day) * 86400000) : midnight(day), say = options => d.toLocaleDateString([], clock ? {...options, timeZone: 'UTC'} : options); return {number: clock ? d.getUTCDate() : d.getDate(), long: say({weekday: 'long'}), short: say({weekday: 'short'})}; };
export const dayWord = (day, clock, now) => day < 2 ? dayName(day) : dayAt(day, clock, now).long;
/* One row for every day an event is on: {title, day, first, words, name}. What is over by now is left out. */
export function calendarRows(view, days = 7, now = today().getTime()) {
  if (view.state !== 'read') return [];
  const begin = homeDay(now, view.clock), rows = [], many = view.calendars.length > 1;
  for (const e of view.events) for (let day = Math.max(0, e.first - begin); day < days && begin + day <= e.last; day++) {
    if (!e.whole && !day && Math.max(e.to, e.to === e.from ? e.from + HOUR : 0) <= now) continue;
    const time = at => homeTime(at, view.clock), starts = begin + day === e.first, ends = begin + day === e.last;
    const words = e.whole || !starts && !ends ? 'All day' : starts && ends ? time(e.from) + (e.to > e.from ? ' – ' + time(e.to) : '') : starts ? 'From ' + time(e.from) : 'Until ' + time(e.to);
    rows.push({title: e.title, day, whole: words === 'All day', at: starts && !e.whole ? e.from : 0, words, short: !e.whole && starts ? time(e.from) : words, name: many ? view.calendars[e.calendar]?.name : '', once: day === Math.max(0, e.first - begin)});
  }
  return rows.sort((a, b) => a.day - b.day || b.whole - a.whole || a.at - b.at);
}
/* What is missing from the calendar right now, in whole sentences. An empty list means everything was read. */
export function calendarGaps(view) {
  if (view.state === 'waiting') return []; if (view.state === 'unknown' && !view.calendars) return [view.why];
  const out = view.why ? [view.why + ' This is what it last said, ' + ago(view.age) + '.'] : [];
  for (const one of view.calendars) {
    const past = (one.age || 0) + view.past;
    if (one.why) out.push(one.why + (one.state === 'read' ? ' This is what it last said, ' + ago(past) + '.' : '')); else if (one.state === 'waiting') out.push('Still reading “' + one.name + '”.'); else if (past > OLD) out.push('“' + one.name + '” was read ' + ago(past) + '.');
    if (one.unread) out.push((one.unread === 1 ? 'One event in “' : one.unread + ' events in “') + one.name + '” can’t be read for sure, so ' + (one.unread === 1 ? 'it isn’t' : 'they aren’t') + ' shown. Look in your calendar app.');
  }
  if (view.more) out.push('There are too many events to show them all.');
  return out;
}

/* ---------- The weather ---------- */
export const hourName = (at, clock) => there(at, clock).toLocaleTimeString([], {hour: 'numeric', timeZone: 'UTC'});
/* The sample, in the same form as a real answer. Its first hour is always the current one. */
export function sampleWeather(w) {
  const start = today(); start.setMinutes(0, 0, 0);
  const hours = w.hours.slice(0, 12).map((x, i) => { const d = new Date(start); d.setHours(d.getHours() + i); return {at: d.getTime(), temp: Number(x.temp) || 0, sky: x.sky, night: d.getHours() < 6 || d.getHours() > 19, rain: null}; });
  return {state: 'read', place: w.place, unit: w.unit, high: w.high, low: w.low, rain: w.rain, now: hours[0], hours, age: 0, why: ''};
}
/* The hours that are still ahead, the current one first, with what it is like right now in it. */
export function weatherHours(view, now = Date.now()) { return view.state === 'read' ? view.hours.filter(x => x.at > now - HOUR).map((x, i) => i || x.at > now ? x : {...x, ...view.now}) : []; }
export const weatherAge = view => view.age > OLD * 1.6 || view.why ? ago(view.age) : '';
