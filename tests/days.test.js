import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createDays, calendarRows, calendarGaps, dayAt, sampleWeather, weatherHours, weatherAge, hourName} from '../app/days.js';
import {createStore} from '../app/store.js';
import {setNow} from '../app/read.js';
import sample from '../sample-data.js';

globalThis.document = {hidden: false, addEventListener() {}, removeEventListener() {}};
const settle = () => new Promise(done => setTimeout(done, 5)), HOUR = 3600000, DAY = 86400000;
const utc = (...when) => Date.UTC(...when), number = at => Math.floor(at / DAY);
const PARIS = [[utc(2026, 0, 1), 60]], WORDS = 'The calendar “Family” doesn’t answer.';
/* An event at the home's own clock, which is one hour ahead of UTC here. */
const at = (title, from, to, more = {}) => ({title, whole: false, from, to, first: number(from + HOUR), last: number(Math.max(from, to - 1) + HOUR), calendar: 0, ...more});
const whole = (title, day, days = 1) => ({title, whole: true, from: null, to: null, first: number(utc(2026, 0, day)), last: number(utc(2026, 0, day)) + days - 1, calendar: 0});
const view = (events, more = {}) => ({state: 'read', clock: PARIS, events, more: false, why: '', age: 5, past: 0, calendars: [{name: 'Family', state: 'read', age: 5, unread: 0}], ...more});
const zones = work => { const before = process.env.TZ; try { for (const zone of ['Europe/Paris', 'America/Los_Angeles', 'Pacific/Auckland', 'Asia/Kolkata']) { process.env.TZ = zone; work(zone); } } finally { if (before === undefined) delete process.env.TZ; else process.env.TZ = before; } };
const flat = rows => rows.map(r => r.day + ' ' + r.title + ' ' + r.words.replace(/ /g, ' '));

test('days and times are the home’s, whatever zone the phone is in', () => zones(zone => {
  const now = utc(2026, 0, 5, 22, 30), rows = calendarRows(view([at('Late', utc(2026, 0, 5, 22, 45), utc(2026, 0, 5, 22, 50)), at('After midnight', utc(2026, 0, 5, 23, 15), utc(2026, 0, 6, 0)), whole('Trip', 6, 2)]), 7, now);   // 23:30 at home
  assert.deepEqual(flat(rows), ['0 Late 11:45 PM – 11:50 PM', '1 Trip All day', '1 After midnight 12:15 AM – 1:00 AM', '2 Trip All day'], zone);
  assert.deepEqual([0, 1, 6].map(d => dayAt(d, PARIS, now).number), [5, 6, 11]); assert.equal(dayAt(1, PARIS, now).long, 'Tuesday'); assert.equal(dayAt(0, PARIS, now + HOUR).number, 6);
}));
test('across the hour the clocks change', () => zones(() => {
  const spring = [[utc(2026, 2, 22), 60], [utc(2026, 2, 29, 1), 120]], from = utc(2026, 2, 28, 21), to = utc(2026, 2, 29, 4), night = {title: 'Night shift', whole: false, from, to, first: number(utc(2026, 2, 28)), last: number(utc(2026, 2, 29)), calendar: 0};
  assert.deepEqual(flat(calendarRows(view([night], {clock: spring}), 7, utc(2026, 2, 28, 12))), ['0 Night shift From 10:00 PM', '1 Night shift Until 6:00 AM']);
}));
test('an event over several days', () => { const e = at('Fair', utc(2026, 0, 5, 9), utc(2026, 0, 7, 11)); assert.deepEqual(flat(calendarRows(view([e]), 7, utc(2026, 0, 5, 8))), ['0 Fair From 10:00 AM', '1 Fair All day', '2 Fair Until 12:00 PM']); assert.deepEqual(flat(calendarRows(view([e]), 7, utc(2026, 0, 7, 8))), ['0 Fair Until 12:00 PM']); assert.deepEqual(calendarRows(view([e]), 7, utc(2026, 0, 5, 8)).map(r => r.once), [true, false, false]); });
test('what is over goes away, and what is going on stays', () => {
  const e = [at('Over', utc(2026, 0, 5, 7), utc(2026, 0, 5, 8)), at('Now', utc(2026, 0, 5, 7), utc(2026, 0, 5, 10)), at('Point', utc(2026, 0, 5, 7, 30), utc(2026, 0, 5, 7, 30)), whole('Day', 5), whole('Yesterday', 4)];
  assert.deepEqual(calendarRows(view(e), 7, utc(2026, 0, 5, 8)).map(r => r.title), ['Day', 'Now', 'Point']); assert.deepEqual(calendarRows(view(e), 7, utc(2026, 0, 5, 8, 31)).map(r => r.title), ['Day', 'Now']); assert.equal(calendarRows(view(e), 7, utc(2026, 0, 5, 8))[2].words, '8:30 AM'.replace(' ', calendarRows(view(e), 7, utc(2026, 0, 5, 8))[2].words[4]));
});
test('only seven days show, and the calendar’s name only when there are several', () => {
  const e = [whole('In', 11), whole('Out', 12)]; assert.deepEqual(calendarRows(view(e), 7, utc(2026, 0, 5, 8)).map(r => [r.title, r.name]), [['In', '']]);
  assert.equal(calendarRows(view(e, {calendars: [{name: 'Family'}, {name: 'School'}]}), 7, utc(2026, 0, 5, 8))[0].name, 'Family');
});
test('what is missing is said', () => {
  const one = more => calendarGaps(view([], {calendars: [{name: 'Family', state: 'read', age: 5, unread: 0, ...more}]}));
  assert.deepEqual(one({}), []); assert.match(one({unread: 1})[0], /^One event in “Family” can’t be read for sure, so it isn’t shown/); assert.match(one({unread: 3})[0], /^3 events .* they aren’t/); assert.deepEqual(one({state: 'unknown', why: WORDS}), [WORDS]);
  assert.deepEqual(one({why: WORDS, age: 7200}), [WORDS + ' This is what it last said, 2 h ago.']); assert.match(one({age: 7200})[0], /read 2 h ago/); assert.match(one({state: 'waiting'})[0], /Still reading/); assert.match(calendarGaps(view([], {more: true}))[0], /too many/);
  assert.deepEqual(calendarGaps({state: 'waiting', why: ''}), []); assert.deepEqual(calendarGaps({state: 'unknown', why: 'No answer.'}), ['No answer.']); assert.match(calendarGaps(view([], {why: 'No answer from your home server.', age: 120}))[0], /2 min ago/);
});
test('an answer gets older on the page too, and one that is too old goes away', async () => {
  let clock = 0, down = false; const d = createDays({keep: 3600, now: () => clock, ask: async () => { if (down) throw new Error('No answer.'); return {state: 'read', age: 100, looking: false}; }}); assert.equal(d.get().state, 'waiting'); let stop = d.watch(() => {}); await settle(); assert.equal(d.get().age, 100); clock = 600000; assert.equal(d.get().age, 700);
  stop(); down = true; stop = d.watch(() => {}); await settle(); assert.deepEqual([d.get().state, d.get().why], ['read', 'No answer.']); clock = 3600000; assert.deepEqual(d.get(), {state: 'unknown', why: 'No answer.'}); stop();
});
test('nothing is asked until a page looks', async () => { let asked = 0; const d = createDays({keep: 60, ask: async () => { asked++; return {state: 'read', age: 0}; }}); await settle(); assert.equal(asked, 0); const a = d.watch(() => {}), b = d.watch(() => {}); await settle(); assert.equal(asked, 1); a(); b(); });

const hours = begin => Array.from({length: 12}, (_, i) => ({at: begin + i * HOUR, temp: 10 + i, sky: 'rain', night: false, rain: 0}));
test('the hours move on, and only the present one gets the weather of now', () => {
  const now = {temp: 3, sky: 'clear', night: true}, v = {state: 'read', hours: hours(utc(2026, 0, 5, 8)), now}; let got = weatherHours(v, utc(2026, 0, 5, 8, 20)); assert.deepEqual([got.length, got[0].temp, got[0].night, got[1].temp], [12, 3, true, 11]);
  got = weatherHours(v, utc(2026, 0, 5, 9, 10)); assert.deepEqual([got.length, got[0].temp, got[0].at], [11, 3, utc(2026, 0, 5, 9)]); assert.deepEqual(weatherHours({state: 'waiting'}), []); assert.equal(weatherAge({age: 100, why: ''}), ''); assert.equal(weatherAge({age: 3000, why: ''}), '50 min ago'); assert.equal(weatherAge({age: 600, why: 'No.'}), '10 min ago');
});
test('the hours are named by the home’s clock', () => zones(() => assert.equal(hourName(utc(2026, 0, 5, 23), PARIS).replace(/ /g, ' '), '12 AM')));
test('the sample weather begins with this hour', () => { const v = sampleWeather(sample.weather), got = weatherHours(v); assert.equal(got.length, 12); assert.deepEqual([got[0].temp, got[0].sky, v.high, v.rain], [55, 'part', 61, 20]); assert.equal(new Date(got[0].at).getHours(), new Date().getHours()); });

test('real events take the place of the sample, also in Find', async () => {
  setNow(() => new Date(utc(2026, 0, 5, 8)));
  try {
    const real = {get: () => view([whole('Trip to the coast', 6, 3), at('Dinner', utc(2026, 0, 5, 18), utc(2026, 0, 5, 19))])}, source = {load: async part => sample[part], save: async () => {}}, make = more => createStore({source, lists: [{id: 'shopping', name: 'Shopping'}], cameras: [], ...more});
    const store = await make({calendar: real, weather: false}); assert.deepEqual(store.find('coast').map(f => [f.title, f.day]), [['Trip to the coast', 1]]); assert.deepEqual(store.find('piano'), []); assert.equal(store.weather(), null); assert.deepEqual(store.real, {calendar: true, weather: true, cameras: false});
    const plain = await make({}); assert.equal(plain.find('piano').length, 1); assert.deepEqual(plain.real, {calendar: false, weather: false, cameras: false}); assert.equal(plain.weather().place, 'Anytown');
  } finally { setNow(); }
});
