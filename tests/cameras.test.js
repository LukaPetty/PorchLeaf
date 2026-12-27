import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createCameras, sayAlerts, sayDark, homeTime} from '../app/cameras.js';
import {createStore} from '../app/store.js';

globalThis.document = {hidden: false, addEventListener() {}, removeEventListener() {}};
const settle = () => new Promise(done => setTimeout(done, 5));
const camera = (id, more = {}) => ({id, name: 'Camera ' + id, muted: false, private: false, live: true, since: 0, ...more});
const event = (id, more = {}) => ({id, camera: 'one', kind: 'person', what: 'person', min: 60, says: '', at: 0, going: false, clip: 'yes', ...more});
const all = (more = {}) => ({state: 'read', version: 3, paused: 0, feed: null, more: false, cameras: [camera('one'), camera('two')], events: [event('a'), event('b', {kind: 'animal', what: 'owl'}), event('c', {kind: 'package', what: 'package', says: 'A box.'})], ...more});

test('nothing is asked until a page looks', async () => { let asked = 0; const c = createCameras({ask: async () => { asked++; return all(); }}); await settle(); assert.equal(asked, 0); assert.equal(c.get().state, 'waiting'); const stop = c.watch(() => {}); await settle(); assert.equal(asked, 1); assert.equal(c.get().cameras.length, 2); stop(); });
test('an event without a text gets a plain one', async () => { const c = createCameras({ask: async () => all()}), stop = c.watch(() => {}); await settle(); assert.deepEqual(c.get().events.map(e => e.says), ['A person', 'An owl', 'A box.']); stop(); });
test('an old answer shows no picture and no events', async () => { let clock = 0; const c = createCameras({ask: async () => all(), now: () => clock}), stop = c.watch(() => {}); await settle(); clock = 21000; const got = c.get(); assert.equal(got.state, 'waiting'); assert.deepEqual([got.events.length, got.cameras.some(x => x.live)], [0, false]); stop(); });
test('without an answer the reason shows, and no picture', async () => { let down = false; const c = createCameras({ask: async () => { if (down) throw new Error('No answer.'); return all(); }}); let stop = c.watch(() => {}); await settle(); stop(); down = true; stop = c.watch(() => {}); await settle(); const got = c.get(); assert.deepEqual([got.state, got.why, got.events.length, got.cameras.some(x => x.live)], ['unknown', 'No answer.', 0, false]); stop(); });
test('an answer from before a change is too old', async () => {
  let hold = false, free; const c = createCameras({ask: () => hold ? new Promise(done => { free = done; }) : Promise.resolve(all()), change: async what => { assert.equal(what.version, 3); return all({version: 4, cameras: [camera('one', {private: true, live: undefined})], events: []}); }});
  let stop = c.watch(() => {}); await settle(); stop(); hold = true; stop = c.watch(() => {}); await c.change({do: 'private', camera: 'one', on: true}); free(all()); await settle(); assert.equal(c.camera('one').private, true); assert.equal(c.get().events.length, 0); stop();
});
test('a refused change shows what is true now', async () => { const c = createCameras({ask: async () => all(), change: async () => { throw Object.assign(new Error('Someone else'), {now: all({version: 9, paused: -1})}); }}), stop = c.watch(() => {}); await settle(); await assert.rejects(c.change({do: 'pause', minutes: 30}), /Someone else/); assert.deepEqual([c.get().version, c.get().paused], [9, -1]); stop(); });
test('the bell and Find use the real events, and no sample ones', async () => {
  const c = createCameras({ask: async () => all()}), stop = c.watch(() => {}); await settle();
  const store = await createStore({source: {load: async part => part === 'events' ? [{id: 'e1', camera: 'one', kind: 'person', time: '08:00', says: 'A sample person'}] : undefined, save: async () => {}}, lists: [], cameras: [{id: 'one', name: 'Drawing'}], live: c});
  assert.deepEqual(store.alerts().map(a => [a.event, a.camera]), [['c', 'Camera one'], ['a', 'Camera one']]); assert.deepEqual(store.find('sample'), []); assert.equal(store.find('owl')[0].where, 'Camera one'); stop();
});
test('why there is no picture', () => {
  assert.deepEqual(sayDark(camera('a', {private: true}), {state: 'unknown'}), ['Private', '']); assert.deepEqual(sayDark(undefined, {state: 'waiting'}), ['Looking…', '']); assert.deepEqual(sayDark(camera('a'), {state: 'read'}), ['No picture', 'yet']);
  const at = new Date(2026, 0, 5, 14, 5).getTime(); assert.match(sayDark(camera('a', {since: at - 9e6}), {state: 'unknown'}, at, at)[1], /since 2:05/);
});
test('a phone in another time zone shows the home’s times', () => {
  const before = process.env.TZ, utc = (...when) => Date.UTC(...when), home = [[utc(2026, 0, 1), 60]];
  try {
    for (const zone of ['America/Los_Angeles', 'Asia/Tokyo', 'UTC']) {
      process.env.TZ = zone; const noon = utc(2026, 0, 5, 11), dark = (since, now) => sayDark(camera('a', {since}), {state: 'unknown', clock: home}, 0, now)[1];
      assert.match(homeTime(noon + 5000, home, true), /^12:00:05/); assert.match(dark(noon, noon + 9e5), /^since 12:00/);
      // midnight at home is at 23:00 UTC
      assert.match(dark(utc(2026, 0, 5, 22, 50), utc(2026, 0, 5, 23, 10)), /^since yesterday, 11:50/); assert.match(dark(utc(2026, 0, 5, 23, 5), utc(2026, 0, 6, 8)), /^since 12:05/); assert.match(dark(utc(2026, 0, 2, 12), utc(2026, 0, 5, 12)), /^since Jan 2, 1:00/);
      const say = (paused, now) => sayAlerts({feed: {asked: 5}, paused, clock: home}, true, now).big;
      assert.match(say(utc(2026, 0, 5, 23, 20), utc(2026, 0, 5, 22, 50)), /until tomorrow, 12:20/); assert.match(say(utc(2026, 0, 5, 23, 40), utc(2026, 0, 5, 23, 10)), /until 12:40/); assert.match(say(utc(2026, 0, 5, 16), utc(2026, 0, 5, 15)), /until 5:00/);
      // the clocks change at 01:00 UTC on March 29
      const spring = [[utc(2026, 2, 22), 60], [utc(2026, 2, 29, 1), 120]]; assert.match(homeTime(utc(2026, 2, 29, 0, 59), spring), /^1:59/); assert.match(homeTime(utc(2026, 2, 29, 1), spring), /^3:00/); assert.match(sayAlerts({feed: {asked: 5}, paused: utc(2026, 2, 29, 1, 15), clock: spring}, true, utc(2026, 2, 29, 0, 45)).big, /until 3:15/);
    }
  } finally { if (before === undefined) delete process.env.TZ; else process.env.TZ = before; }
});
test('phone alerts in words', () => {
  const at = new Date(2026, 0, 5, 23, 50).getTime(), say = (paused, asked = 5, own = true) => sayAlerts({feed: {asked}, paused}, own, at);
  assert.equal(say(0).big, 'On'); assert.equal(say(at - 1).big, 'On'); assert.match(say(at + 60000).big, /^Paused until 11:51/); assert.match(say(at + 1800000).big, /tomorrow, 12:20/); assert.match(say(-1).big, /you turn/); assert.match(say(-1, 5, false).big, /the owner turns/);
  assert.match(say(0, null).line, /hasn’t asked/); assert.match(say(0, 600).line, /10 min ago/); assert.equal(sayAlerts({feed: null, paused: 0}, true).big, 'Not connected');
});
