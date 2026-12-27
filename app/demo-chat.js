/* The demo chat's answers. There is no AI here: it looks for a few words and answers from the sample data.
   It gives back what to show, and the page draws it as plain text. */
import {readItems, readWhen, startAt, dateOf, clock} from './read.js';
import {when, count} from './parts.js';
import {skyName} from './drawings.js';

export const IDEAS = ['What’s next today?', 'What are my reminders?', 'What’s the weather?', 'Add oat milk to the list'];
export async function answer(question, {store, names}) {
  const q = question.toLowerCase().replace(/[’']/g, ''), list = names.find(l => q.includes(l.name.toLowerCase())) || names[0];
  let m = question.match(/^\s*(?:please\s+)?(?:add|put)\s+(.+?)(?:\s+(?:to|on)\s+(?:the|my|our)\s+(?:[\w-]+\s+)?list)?[.!]?\s*$/i);
  if (m && list) {
    const {added, already, undo} = await store.lists.add(list.id, readItems(m[1]));
    return {text: added.length ? 'Added to ' + list.name + '.' : already.join(', ') + (already.length > 1 ? ' are' : ' is') + ' already on ' + list.name + '.', rows: added.map(i => ({title: i.title, side: i.quantity})), link: ['lists', 'Open Lists'], undo: added.length ? undo : null};
  }
  m = question.match(/^\s*(?:please\s+)?remind me\s+(.+?)[.!]?\s*$/i);
  if (m) {
    const read = readWhen('remind me ' + m[1]), at = dateOf(startAt(read));
    if (!read.title) return {text: 'What should I remind you about?'}; if (at < new Date()) return {text: 'That time has already passed. Try a later one.'};
    const {undo} = await store.reminders.add({title: read.title, at: at.getTime(), repeat: startAt(read).repeat});
    return {text: 'Reminder set.' + (read.note ? ' ' + read.note : ''), rows: [{title: read.title, sub: when(at)}], link: ['reminders', 'Open Reminders'], undo};
  }
  if (/remind/.test(q)) { const rows = store.reminders.waiting().slice(0, 5); return {text: rows.length ? 'You have ' + count(rows.length, 'reminder') + ' coming up.' : 'You have no reminders.', rows: rows.map(r => ({title: r.title, sub: when(r.at)})), link: ['reminders', 'Open Reminders']}; }
  const known = {weather: /weather|rain|cold|warm|hot|umbrella/, cameras: /camera|door|gate|outside|visitor|security/, calendar: /today|next|calendar|plan|week|tomorrow|day/}, topic = Object.keys(known).find(name => known[name].test(q));
  if (topic && store.real[topic] && !/\blists?\b|shopping|errand|to.?do|buy/.test(q)) return {text: 'This demo doesn’t look at your real ' + topic + '. Open ' + (topic === 'cameras' ? 'Security' : 'Home') + ' for that.'};
  if (/weather|rain|cold|warm|hot|umbrella/.test(q)) { const w = store.weather(); return {text: w ? 'It’s ' + w.hours[0].temp + '° and ' + skyName(w.hours[0].sky).toLowerCase() + ' in ' + w.place + '. High ' + w.high + '°, low ' + w.low + '°, ' + w.rain + '% chance of rain.' : 'There is no sample weather.'}; }
  if (/\blists?\b|shopping|errand|to.?do|buy/.test(q) && list) { const rows = store.lists.items(list.id); return {text: rows.length ? count(rows.length, 'thing') + ' on ' + list.name + '.' : list.name + ' is empty.', rows: rows.slice(0, 8).map(i => ({title: i.title, sub: i.notes, side: i.quantity})), link: ['lists', 'Open Lists']}; }
  if (/camera|door|gate|outside|visitor|security/.test(q)) { const e = store.security.events().at(-1); return {text: e ? 'The last sample event was at ' + clock(e.min) + '. ' + e.says + ' It’s a drawing, not a real camera.' : 'There are no sample events.', link: ['security', 'Open Security']}; }
  if (/today|next|calendar|plan|week|tomorrow|day/.test(q)) { const rows = store.calendar(); return {text: rows.length ? 'Next up: ' + rows[0].title + '.' : 'Nothing on the calendar.', rows: rows.slice(0, 4).map(e => ({title: e.title, sub: when(e.at)}))}; }
  return {text: 'This demo only knows a few questions, and no AI is connected. Try one of the ideas, or set your own chat page in config.js.', ideas: true};
}
