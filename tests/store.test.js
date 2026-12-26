import {test, afterEach} from 'node:test';
import assert from 'node:assert/strict';
import {createStore, browserSource, browserStorage, forget} from '../app/store.js';
import {setNow} from '../app/read.js';
import {cleanLooks, contrast, inkOn, COLORS, THEMES} from '../app/looks.js';
import sample from '../sample-data.js';
import config from '../config.js';

const DAY = 86400000, noon = new Date(2026, 5, 17, 12);
setNow(() => new Date(noon)); afterEach(() => setNow(() => new Date(noon)));
function area() { const m = new Map(); return {full: false, getItem: k => m.has(k) ? m.get(k) : null, setItem(k, v) { if (this.full) throw new Error('full'); m.set(k, String(v)); }, removeItem: k => m.delete(k), m}; }
async function start(a = area(), data = sample) { const storage = browserStorage(a); return {a, storage, store: await createStore({source: browserSource(data, storage), lists: config.lists, cameras: config.cameras})}; }
const titles = rows => rows.map(r => r.title);

test('the sample shows up, and nothing is saved until you change something', async () => { const {a, store} = await start(); assert.equal(store.lists.items('shopping').length, 4); assert.equal(store.lists.items('shopping', 'done').length, 1); assert.equal(a.m.size, 0); });
test('changes survive a reload', async () => {
  const {a, store} = await start(); await store.lists.add('shopping', [{title: 'Oat milk', quantity: '2'}]); await store.lists.finish('shopping', store.lists.items('shopping').find(i => i.title === 'Milk').id);
  const again = (await start(a)).store; assert.equal(again.lists.items('shopping')[0].title, 'Oat milk'); assert.ok(titles(again.lists.items('shopping', 'done')).includes('Milk'));
});
test('several things keep their order, and doubles are named, not added', async () => { const {store} = await start(); const r = await store.lists.add('shopping', [{title: 'Tea'}, {title: 'milk'}, {title: 'Jam'}]); assert.deepEqual(titles(store.lists.items('shopping')).slice(0, 2), ['Tea', 'Jam']); assert.deepEqual(r.already, ['milk']); });
test('undo takes back exactly one change', async () => {
  const {store} = await start(), id = store.lists.items('errands')[0].id, before = titles(store.lists.items('errands'));
  const undo = await store.lists.trash('errands', id); await store.lists.add('errands', [{title: 'Post office'}]); assert.equal(store.lists.items('errands', 'trash').length, 1);
  await undo(); assert.deepEqual(titles(store.lists.items('errands')), ['Post office', ...before]);
});
test('undo of an add removes only what was added', async () => { const {store} = await start(), n = store.lists.items('shopping').length; const {undo} = await store.lists.add('shopping', [{title: 'A'}, {title: 'B'}]); await undo(); assert.equal(store.lists.items('shopping').length, n); });
test('editing keeps the row and refuses an empty name', async () => { const {store} = await start(), id = store.lists.items('shopping')[0].id; await store.lists.edit('shopping', id, {title: 'Whole milk', notes: 'Cold'}); assert.equal(store.lists.items('shopping')[0].notes, 'Cold'); await assert.rejects(store.lists.edit('shopping', id, {title: '  '}), /name/); assert.equal(store.lists.items('shopping')[0].title, 'Whole milk'); });
test('emptying Trash deletes only the trash', async () => { const {store} = await start(), n = store.lists.items('shopping').length; await store.lists.trash('shopping', store.lists.items('shopping')[0].id); await store.lists.emptyTrash('shopping'); assert.equal(store.lists.items('shopping', 'trash').length, 0); assert.equal(store.lists.items('shopping').length, n - 1); });
test('changes made at the same moment are all kept', async () => { const {store} = await start(); await Promise.all(Array.from({length: 12}, (_, i) => store.lists.add('errands', [{title: 'Job ' + i}]))); assert.equal(store.lists.items('errands').length, 14); });
test('a failed save changes nothing and says so, and the next one works', async () => { const {a, store} = await start(), n = store.lists.items('shopping').length; a.full = true; await assert.rejects(store.lists.add('shopping', [{title: 'Tea'}]), /could not be saved/); assert.equal(store.lists.items('shopping').length, n); a.full = false; await store.lists.add('shopping', [{title: 'Tea'}]); assert.equal(store.lists.items('shopping').length, n + 1); });
test('a full list refuses more', async () => { const {store} = await start(area(), {...sample, lists: {shopping: Array.from({length: 500}, (_, i) => ({title: 'x' + i}))}}); await assert.rejects(store.lists.add('shopping', [{title: 'one more'}]), /full/); });

test('a reminder done once is done; a repeating one moves on at the same time of day', async () => {
  const {store} = await start(), [plants, trash] = store.reminders.waiting(); await store.reminders.finish(plants.id); assert.equal(store.reminders.done()[0].title, 'Water the plants');
  await store.reminders.finish(trash.id); const next = store.reminders.waiting().find(r => r.id === trash.id); assert.equal(Math.round((next.at - trash.at) / DAY), 7); assert.equal(new Date(next.at).getHours(), 19);
});
test('a long-forgotten repeating reminder lands in the future, on the right weekday', async () => {
  const {store} = await start(), old = new Date(2026, 1, 3, 8).getTime(), {reminder} = await store.reminders.add({title: 'Stretch', at: old, repeat: 'weekly'}); await store.reminders.finish(reminder.id);
  const next = new Date(store.reminders.waiting().find(r => r.id === reminder.id).at); assert.ok(next > noon && next - noon <= 7 * DAY); assert.equal(next.getDay(), new Date(old).getDay()); assert.equal(next.getHours(), 8);
});
test('undo of a finished repeating reminder brings the old time back', async () => { const {store} = await start(), trash = store.reminders.waiting()[1]; const undo = await store.reminders.finish(trash.id); await undo(); assert.equal(store.reminders.waiting()[1].at, trash.at); });
test('undo of a removed reminder brings it back', async () => { const {store} = await start(), id = store.reminders.waiting()[0].id; const undo = await store.reminders.remove(id); assert.equal(store.reminders.waiting().length, 2); await undo(); assert.equal(store.reminders.waiting().length, 3); });
test('a reminder needs words and a time', async () => { const {store} = await start(); await assert.rejects(store.reminders.add({title: '', at: 1e12})); await assert.rejects(store.reminders.add({title: 'x', at: NaN})); });

test('the calendar counts from today and drops what is over', async () => { const {store} = await start(); assert.equal(store.calendar()[0].title, 'Dinner with Alex'); setNow(() => new Date(2026, 5, 17, 22)); assert.equal(store.calendar()[0].title, 'Pick up groceries'); });
test('the mode decides which events are alerts, and read alerts stay read', async () => {
  const {a, store} = await start(), events = () => store.alerts().filter(x => x.kind === 'event').length; assert.equal(events(), 3); await store.security.setMode('away'); assert.equal(events(), 5);
  await store.readAlerts(store.alerts().map(x => x.id)); assert.equal(store.alerts().filter(x => x.unread).length, 0); assert.equal((await start(a)).store.alerts().filter(x => x.unread).length, 0); await assert.rejects(store.security.setMode('constructor'));
});
test('find looks everywhere but Trash', async () => { const {store} = await start(); assert.deepEqual(store.find('milk').map(f => f.kind), ['list']); assert.equal(store.find('alex')[0].kind, 'calendar'); assert.equal(store.find('cat')[0].kind, 'event'); await store.lists.trash('shopping', store.lists.items('shopping')[0].id); assert.equal(store.find('milk').length, 0); assert.equal(store.find('m').length, 0); });
test('damaged or strange saves never break it', async () => {
  for (const bad of ['{', 'null', '7', '"x"', '[]', '{"shopping":7}', '{"shopping":[null,{"title":5},{"title":"ok","id":"a"},{"title":"twin","id":"a"}]}', '[{"title":"x","at":1e99},{"title":"y","at":"soon"}]']) {
    const a = area(); for (const part of ['lists', 'reminders', 'readAlerts', 'mode']) a.setItem('porchleaf:' + part, bad); const {store} = await start(a); store.alerts(); store.find('ok'); store.calendar(); await store.lists.add('shopping', [{title: 'Tea'}]); assert.equal(store.lists.items('shopping')[0].title, 'Tea');
  }
});
test('no saving allowed: it still works until the page closes', async () => { const s = browserStorage({setItem() { throw new Error('no'); }}); assert.equal(s.keeps, false); const store = await createStore({source: browserSource(sample, s), lists: config.lists, cameras: config.cameras}); await store.lists.add('shopping', [{title: 'Tea'}]); assert.equal(store.lists.items('shopping')[0].title, 'Tea'); });
test('start over brings the sample back and keeps your look', async () => { const {a, storage, store} = await start(); storage.set('looks', '{}'); await store.lists.add('shopping', [{title: 'Tea'}]); forget(storage); await store.reload(); assert.equal(store.lists.items('shopping').length, 4); assert.equal(a.m.size, 1); forget(storage, true); assert.equal(a.m.size, 0); });
test('watchers hear each change, and can stop', async () => { const {store} = await start(); let n = 0; const stop = store.watch(() => n++); await store.lists.add('shopping', [{title: 'A'}]); stop(); await store.lists.add('shopping', [{title: 'B'}]); assert.equal(n, 1); });

test('looks: only real choices are kept', () => { assert.deepEqual(cleanLooks({mode: 'x', dark: 'paper', light: 'sand', bar: 'red;}', logo: '#ABCDEF', corners: 1, yourName: '  Sam '}), {mode: 'dark', dark: 'oled', light: 'sand', bar: null, logo: '#abcdef', corners: 'rounded', assistantName: '', yourName: 'Sam'}); assert.equal(cleanLooks(null).dark, 'oled'); });
test('text on every bar color is easy to read', () => { for (const [name, hex] of COLORS) assert.ok(contrast(hex, inkOn(hex)) >= 4.5, name); for (let n = 0; n < 0xffffff; n += 65537 * 3 + 1021) { const hex = '#' + n.toString(16).padStart(6, '0'); assert.ok(contrast(hex, inkOn(hex)) >= 4.5, hex); } });
test('every sample event uses a camera that exists', () => { for (const e of sample.events) assert.ok(config.cameras.some(c => c.id === e.camera)); assert.equal(Object.keys(THEMES).length, 9); });
