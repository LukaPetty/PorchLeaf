import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createServices, sampleServices, sayChecks, sayAdBlock, sayGameMode, ago} from '../app/services.js';
import sample from '../sample-data.js';

globalThis.document = {hidden: false, addEventListener() {}, removeEventListener() {}};
const checks = (...list) => sayChecks({state: 'read', past: 0, checks: list.map(([name, is, seconds]) => ({name, is, ...(seconds === undefined ? {} : {ago: seconds})}))}, true);
const settle = () => new Promise(done => setTimeout(done, 5));

test('"All up" needs every check to be up and fresh', () => {
  assert.equal(checks(['A', 'up', 10], ['B', 'up', 20]).big, 'All up'); assert.equal(checks(['A', 'up', 10], ['B', 'old', 9000]).big, '1 of 2 up'); assert.equal(checks(['A', 'up', 10], ['B', 'never']).big, '1 of 2 up'); assert.equal(checks(['A', 'up', 10], ['B', 'pending', 5]).big, '1 of 2 up');
  assert.equal(checks(['A', 'up', 10], ['B', 'something', 5]).big, '1 of 2 up'); assert.equal(checks(['A', 'up', 10], ['B', 'care', 5]).big, '1 up'); assert.equal(checks(['A', 'care', 10]).big, 'In maintenance'); assert.equal(checks().big, 'No checks');
});
test('what is down comes first and is named', () => { const say = checks(['A', 'up', 10], ['B', 'down', 90], ['C', 'old', 9000], ['D', 'down', 70], ['E', 'down', 70]); assert.equal(say.big, '3 down'); assert.equal(say.line, 'B, D +1 more'); assert.deepEqual(say.rows.map(r => r.name), ['B', 'D', 'E', 'C', 'A']); assert.equal(say.small, 'Checked just now'); });
test('the age counts on while the page is open', () => { assert.equal(sayChecks({state: 'read', past: 50, checks: [{name: 'A', is: 'up', ago: 20}]}).small, 'Checked 1 min ago'); assert.deepEqual([5, 60, 3599, 3600, 86400, 200000].map(ago), ['just now', '1 min ago', '59 min ago', '1 h ago', '1 day ago', '2 days ago']); });
test('no answer is never good news', () => { for (const say of [sayChecks, sayAdBlock, sayGameMode]) { assert.equal(say({state: 'unknown', why: 'No.', past: 0}).big, 'Unknown'); assert.equal(say({state: 'waiting', past: 0}).big, 'Looking…'); assert.equal(say({state: 'unset', past: 0}, true).big, 'Not set up'); } assert.equal(sayAdBlock({state: 'new', past: 0}).big, 'Unknown'); assert.equal(sayGameMode({state: 'new', past: 0}).big, 'Unknown'); });
test('ad blocking in words', () => {
  assert.equal(sayAdBlock({state: 'paused', left: 300, past: 0}).line, 'Back on in 5 min'); assert.equal(sayAdBlock({state: 'paused', left: 300, past: 250}).line, 'Back on in less than a minute'); assert.equal(sayAdBlock({state: 'paused', left: 30, past: 31}).line, 'Back on any moment now');
  assert.match(sayAdBlock({state: 'off', past: 0}).line, /stays off/); assert.match(sayAdBlock({state: 'brief', left: 90, past: 0}).line, /^Turns off in 2 min/); assert.equal(sayAdBlock({state: 'on', share: 0, past: 0}).line, '0% blocked in the last 24 hours');
});
test('Game Mode only says what is true', () => { assert.equal(sayGameMode({state: 'ai', loaded: 0, held: 0, past: 0}).big, 'AI may use the card'); assert.equal(sayGameMode({state: 'ai', loaded: 2, held: 1, past: 0}).small, '1 model is paused separately'); assert.equal(sayGameMode({state: 'moving', loaded: 1, past: 0}).big, 'Making room…'); });
test('nothing is asked until a page looks, and it stops when the page closes', async () => { let asked = 0; const s = createServices({ask: async () => { asked++; return {adblock: {state: 'on'}}; }, change: async () => ({})}); await settle(); assert.equal(asked, 0); const stop = s.watch(() => {}); await settle(); assert.equal(asked, 1); assert.equal(s.get('adblock').state, 'on'); assert.equal(s.get('checks').state, 'unset'); stop(); });
test('an old answer never hides a change', async () => {
  let hold = false, free; const s = createServices({ask: () => hold ? new Promise(done => { free = done; }) : Promise.resolve({adblock: {state: 'on'}}), change: async () => ({state: 'paused', left: 300})});
  let stop = s.watch(() => {}); await settle(); stop(); hold = true; stop = s.watch(() => {}); await s.change('adblock', {minutes: 5, seen: 'on'}); assert.equal(s.get('adblock').state, 'paused');
  free({adblock: {state: 'on'}}); await settle(); assert.equal(s.get('adblock').state, 'paused'); stop();
});
test('a refused change shows the latest state and says why', async () => { const s = createServices({ask: async () => ({gamemode: {state: 'ai', loaded: 0}}), change: async () => { throw Object.assign(new Error('Someone else'), {now: {state: 'games', loaded: 0}}); }}), stop = s.watch(() => {}); await settle(); await assert.rejects(s.change('gamemode', {}), /Someone else/); assert.equal(s.get('gamemode').state, 'games'); stop(); });
test('without an answer everything is unknown', async () => { let down = false; const s = createServices({ask: async () => { if (down) throw new Error('No answer from your home server.'); return {checks: {state: 'read', checks: []}}; }, change: async () => ({})}); let stop = s.watch(() => {}); await settle(); stop(); down = true; stop = s.watch(() => {}); await settle(); assert.equal(s.get('checks').state, 'unknown'); stop(); });
test('a reading this page heard long ago does not count', async () => { let clock = 0; const s = createServices({ask: async () => ({adblock: {state: 'on'}}), change: async () => ({}), now: () => clock}), stop = s.watch(() => {}); await settle(); clock = 61000; assert.equal(s.get('adblock').state, 'waiting'); stop(); });
test('the sample is marked as one and touches nothing', async () => { const s = sampleServices(sample.checks), stop = s.watch(() => {}); await settle(); assert.equal(s.sample, true); assert.equal(s.live('checks'), false); assert.equal(sayChecks(s.get('checks')).big, '1 down'); await s.change('adblock', {minutes: 5}); assert.equal(s.get('adblock').state, 'paused'); await s.change('adblock', {minutes: 0}); assert.equal(s.get('adblock').state, 'on'); await s.change('gamemode', {games: true}); assert.equal(s.get('gamemode').state, 'games'); stop(); });
