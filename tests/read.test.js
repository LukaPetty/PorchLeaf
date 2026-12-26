import {test, afterEach} from 'node:test';
import assert from 'node:assert/strict';
import {readItem, readItems, readWhen, startAt, dateOf, setNow, dayName} from '../app/read.js';

const at = (h, m = 0) => setNow(() => new Date(2026, 5, 17, h, m));   // a Wednesday
afterEach(() => setNow());
const items = (text, join) => readItems(text, join).map(i => i.quantity ? i.title + '|' + i.quantity : i.title);
const said = text => { const w = readWhen(text); return [w.title, w.day, w.min, w.repeat]; };

test('one thing, with and without an amount', () => {
  assert.deepEqual(items('milk'), ['Milk']);
  assert.deepEqual(items('2 bags rice'), ['Rice|2 bags']);
  assert.deepEqual(items('three cans of beans'), ['Beans|3 cans']);
  assert.deepEqual(items('a dozen eggs'), ['Eggs|1 dozen']);
  assert.deepEqual(items('6 bananas'), ['Bananas|6']);
  assert.equal(readItem('  oat   milk ').title, 'Oat milk');
});
test('a number that belongs to the name is kept when it is not at the start', () => assert.deepEqual(items('7up'), ['7up']));
test('commas, new lines and semicolons split', () => assert.deepEqual(items('milk, eggs\nbread; tea,,'), ['Milk', 'Eggs', 'Bread', 'Tea']));
test('"and" splits a list but not things that belong together', () => {
  assert.deepEqual(items('milk, eggs and bread'), ['Milk', 'Eggs', 'Bread']);
  assert.deepEqual(items('mac and cheese'), ['Mac and cheese']);
  assert.deepEqual(items('milk, salt and pepper'), ['Milk', 'Salt and pepper']);
  assert.deepEqual(items('2 apples and 3 pears'), ['Apples|2', 'Pears|3']);
  assert.deepEqual(items('2 apples and 3 pears', true), ['Apples and 3 pears|2']);
});
test('empty text gives nothing, and a long paste stops at 25', () => { assert.deepEqual(items(' , ;'), []); assert.equal(items(Array(60).fill('x').join(',')).length, 25); });
test('HTML is only text', () => assert.deepEqual(items('<img src=x onerror=alert(1)>'), ['<img src=x onerror=alert(1)>']));

test('days and times', () => {
  at(10);
  assert.deepEqual(said('Call Alex tomorrow at 5pm'), ['Call Alex', 1, 1020, '']);
  assert.deepEqual(said('remind me to water the plants at 9:30 am'), ['Water the plants', null, 570, '']);
  assert.deepEqual(said('trash every tuesday at 7pm'), ['Trash', 6, 1140, 'weekly']);
  assert.deepEqual(said('stretch every morning'), ['Stretch', null, 540, 'daily']);
  assert.deepEqual(said('call at noon'), ['Call', null, 720, '']);
  assert.deepEqual(said('movie tonight'), ['Movie', 0, 1200, '']);
  assert.deepEqual(said('dentist on friday at 10'), ['Dentist', 2, 600, '']);
  assert.deepEqual(said('party on june 20 at 3pm'), ['Party', 3, 900, '']);
});
test('"in 2 hours" can pass midnight', () => { at(23, 30); assert.deepEqual(said('check oven in 2 hours'), ['Check oven', 1, 90, '']); });
test('a time that has passed today means tomorrow', () => { at(18); const w = startAt(readWhen('call Alex at 5pm')); assert.equal(w.day, 1); assert.equal(dateOf(w).getHours(), 17); });
test('a weekly day that has passed today means next week', () => { at(18); assert.equal(readWhen('trash every wednesday at 5pm').day, 7); });
test('no time gives a time soon', () => { at(10, 7); assert.deepEqual(startAt(readWhen('call Alex')), {min: 645, day: 0, repeat: ''}); at(23, 40); assert.deepEqual(startAt(readWhen('call Alex')), {min: 540, day: 1, repeat: ''}); });
test('what it cannot do is said out loud', () => { at(10); assert.match(readWhen('pay rent every month').note, /daily or weekly/); });
test('impossible times are left as words', () => { at(10); assert.equal(readWhen('meet at 99').min, null); assert.equal(readWhen('meet on 13/45').day, null); });
test('day names', () => { at(10); assert.deepEqual([0, 1].map(dayName), ['Today', 'Tomorrow']); });
