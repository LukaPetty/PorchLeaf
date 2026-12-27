/* All data goes through here. The pages call these functions and never touch where the data lives.

   A "source" is any object with these two functions:
     load(part)          gives the part, or undefined when nothing is saved yet
     save(part, value)   keeps it; an error means "not saved"
   Parts: lists, reminders, readAlerts, mode (all changed by the pages), and calendar, weather, events (only read).
   browserSource below reads the sample file and saves in this browser. To use real data, write another source with
   the same two functions and pass it to createStore in main.js.

   When several people change the same lists, saving whole parts would erase what someone else just did. A source for that
   has two more functions, and then lists and reminders go through them instead (home-server.js is the one included):
     change(what)        sends one change to a row and gives {result, state}; an error means "not saved"
     latest()            gives {lists, reminders} when something is new, or null */
import {today, midnight, dayOf} from './read.js';
import {calendarRows} from './days.js';

const PREFIX = 'porchleaf:';
const copy = value => structuredClone(value);
const text = (value, max) => typeof value === 'string' ? value.trim().slice(0, max) : '';
const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
const minutes = time => { const m = /^(\d{1,2}):(\d\d)$/.exec(time || ''); return m && +m[1] < 24 && +m[2] < 60 ? m[1] * 60 + +m[2] : 0; };
export const MAX_ITEMS = 500;

/* Browser storage, or plain memory when the browser doesn't allow it (some private windows). */
export function browserStorage(area) {
  try {
    area ??= globalThis.localStorage;
    area.setItem(PREFIX + 'test', '1'); area.removeItem(PREFIX + 'test');
    return {keeps: true, get: key => area.getItem(PREFIX + key), set: (key, value) => area.setItem(PREFIX + key, value), drop: key => area.removeItem(PREFIX + key)};
  } catch {
    const memory = new Map();
    return {keeps: false, get: key => memory.get(key) ?? null, set: (key, value) => memory.set(key, value), drop: key => memory.delete(key)};
  }
}

export function browserSource(sample, storage) {
  return {
    async load(part) {
      const saved = storage.get(part);
      if (saved !== null) try { return JSON.parse(saved); } catch { /* damaged: use the sample again */ }
      return copy(sample[part]);
    },
    async save(part, value) { storage.set(part, JSON.stringify(value)); }
  };
}

/* ---------- Checking what comes in. Anything odd is dropped, so a damaged save can't break a page. ---------- */
function cleanItem(raw, i) {
  const title = text(raw?.title, 200); if (!title) return null;
  return {id: text(raw.id, 40) || (i === undefined ? newId() : 'sample-' + i), title, quantity: text(raw.quantity, 80), notes: text(raw.notes, 500), done: raw.done === true, deleted: raw.deleted === true, stamp: Number(raw.stamp) || 0};
}
function cleanReminder(raw, i) {
  const title = text(raw?.title, 200); if (!title) return null;
  let at = Number(raw.at);
  if (!raw.at) { const d = midnight(Number(raw.day) || 0), m = minutes(raw.time); d.setHours(Math.floor(m / 60), m % 60); at = d.getTime(); }
  if (!Number.isFinite(at) || Math.abs(at) > 8e15) return null;
  return {id: text(raw.id, 40) || (i === undefined ? newId() : 'sample-' + i), title, at, repeat: ['daily', 'weekly'].includes(raw.repeat) ? raw.repeat : '', done: raw.done === true, stamp: Number(raw.stamp) || 0};
}
function unique(rows) { const seen = new Set(); return rows.filter(row => row && !seen.has(row.id) && seen.add(row.id)).slice(0, MAX_ITEMS); }
const rowsOf = (value, clean) => unique((Array.isArray(value) ? value : []).map((raw, i) => clean(raw, i)));   // sample rows keep the same id on every load

export const MODES = {
  home: {name: 'Home', note: 'People only', kinds: ['person']},
  away: {name: 'Away', note: 'Everything', kinds: ['person', 'animal', 'package']},
  night: {name: 'Night', note: 'People, animals', kinds: ['person', 'animal']}
};

/* "live" is app/cameras.js when real cameras are connected, and "calendar" comes from app/days.js when a real calendar is.
   Their events then take the place of the sample ones. "weather" is false when the real weather is connected. */
export async function createStore({source, lists: names, cameras, live = null, calendar = null, weather = true}) {
  const listIds = names.map(list => list.id), cameraIds = cameras.map(camera => camera.id);
  const state = {}, watchers = new Set(), shared = typeof source.change === 'function';
  let line = Promise.resolve();   // changes run one at a time, in the order they were made

  async function reload() {
    const parts = ['lists', 'reminders', 'readAlerts', 'mode', 'calendar', 'weather', 'events'];
    const got = Object.fromEntries(await Promise.all(parts.map(async part => [part, await source.load(part)])));
    if (!shared) takeRows(got); else { const now = await source.latest(); if (now) takeRows(now); }
    state.readAlerts = (Array.isArray(got.readAlerts) ? got.readAlerts : []).filter(id => typeof id === 'string');
    state.mode = Object.hasOwn(MODES, got.mode) ? got.mode : 'home';
    state.calendar = (Array.isArray(got.calendar) ? got.calendar : []).filter(e => text(e?.title, 200));
    state.weather = got.weather && Array.isArray(got.weather.hours) && got.weather.hours.length ? got.weather : null;
    state.events = unique((Array.isArray(got.events) ? got.events : []).map(e => e && cameraIds.includes(e.camera) && MODES.away.kinds.includes(e.kind) && typeof e.id === 'string'
      ? {id: e.id, camera: e.camera, kind: e.kind, min: minutes(e.time), says: text(e.says, 300)} : null)).sort((a, b) => a.min - b.min);
  }
  function takeRows(got) {
    state.lists = Object.fromEntries(listIds.map(id => [id, rowsOf(got.lists?.[id], cleanItem)]));
    state.reminders = rowsOf(got.reminders, cleanReminder);
  }
  const events = () => live ? live.get().events : state.events, cameraNames = () => Object.fromEntries((live ? live.get().cameras : cameras).map(c => [c.id, c.name]));
  const rings = event => live ? event.kind !== 'animal' : MODES[state.mode].kinds.includes(event.kind);   // what the bell shows
  const tell = () => { for (const watcher of [...watchers]) watcher(); };

  /* Work on a copy, save it, and only then show it. If saving fails, nothing changes and the page hears why. */
  function change(part, edit) {
    const job = line.then(async () => {
      const draft = copy(state[part]), result = edit(draft), value = result?.replace !== undefined ? result.replace : draft;
      try { await source.save(part, value); } catch { throw new Error('That could not be saved. This browser may be out of room.'); }
      state[part] = value; tell();
      return result;
    });
    line = job.catch(() => {});
    return job;
  }
  /* Every edit of one row gives back a function that undoes just that edit. */
  async function editRow(part, rowsIn, id, edit) {
    let before;
    await change(part, draft => {
      const rows = rowsIn(draft), at = rows.findIndex(row => row.id === id);
      if (at < 0) throw new Error('That was already removed.');
      before = copy(rows[at]);
      const next = edit(rows[at]); if (next === null) rows.splice(at, 1); else rows[at] = {...next, id, stamp: before.stamp + 1};
    });
    return () => change(part, draft => {
      const rows = rowsIn(draft), at = rows.findIndex(row => row.id === id), back = {...before, stamp: before.stamp + 2};
      if (at < 0) rows.unshift(back); else rows[at] = back;
    });
  }

  /* ---------- Shared rows: every change is sent on its own, and shown only after the server has saved it. ---------- */
  function send(what) {
    const job = line.then(async () => {
      try { const asked = typeof what === 'function' ? what() : what; if (!asked) return null; const {result, state: now} = await source.change(asked); if (now) { takeRows(now); tell(); } return result; }
      catch (error) { if (error.state) { takeRows(error.state); tell(); } throw error; }
    });
    line = job.catch(() => {});
    return job;
  }
  const undoing = work => async () => { try { await work(); } catch (error) { throw ['changed', 'gone'].includes(error.code) ? new Error('Someone changed that since, so it can’t be undone.') : error; } };
  const place = (part, list) => part === 'lists' ? {part, list} : {part};
  const rowOf = (part, list, id) => (part === 'lists' ? state.lists[list] : state.reminders).find(row => row.id === id);
  const plain = row => { const {id, stamp, ...fields} = row; return fields; };
  async function addShared(part, list, rows) {
    const {added, already} = await send({do: 'add', ...place(part, list), rows});
    return {added, already, undo: undoing(() => send({do: 'remove', ...place(part, list), rows: added.map(row => ({id: row.id, version: row.stamp}))}))};
  }
  /* "seen" is the stamp of the row the person was looking at. When the row has moved on since, the change is refused. */
  async function editShared(part, list, id, edit, seen) {
    let before, next;
    const result = await send(() => {
      const row = rowOf(part, list, id), no = (words, code) => Object.assign(new Error(words), {code});
      if (!row) throw no('That was already removed.', 'gone');
      if (seen !== undefined && row.stamp !== seen) throw no('Someone else changed that just now. Here is the latest.', 'changed');
      before = copy(row); next = edit(copy(row));
      if (next === null) return {do: 'remove', ...place(part, list), rows: [{id, version: row.stamp}]};
      const fields = Object.fromEntries(Object.entries(plain(next)).filter(([key, value]) => value !== before[key]));
      return Object.keys(fields).length ? {do: 'edit', ...place(part, list), id, version: row.stamp, fields} : null;
    });
    if (next === null) return undoing(() => send({do: 'add', ...place(part, list), rows: [plain(before)]}));
    const fields = Object.fromEntries(Object.keys(plain(next)).filter(key => next[key] !== before[key]).map(key => [key, before[key]]));
    return undoing(async () => { if (Object.keys(fields).length) await send({do: 'edit', ...place(part, list), id, version: result.row.stamp, fields}); });
  }
  const editItem = (list, id, edit, seen) => { const rowsIn = inList(list); return shared ? editShared('lists', list, id, edit, seen) : editRow('lists', rowsIn, id, edit); };
  const editReminder = (id, edit, seen) => shared ? editShared('reminders', '', id, edit, seen) : editRow('reminders', all, id, edit);
  const inList = list => { if (!listIds.includes(list)) throw new Error('No such list.'); return draft => draft[list]; };
  const all = draft => draft;

  await reload();
  return {
    shared,
    /* Asks a shared source for anything new. */
    async refresh() { const now = await source.latest(); if (now) { takeRows(now); tell(); } },
    reload: async () => { await reload(); tell(); },
    watch(fn) { watchers.add(fn); return () => watchers.delete(fn); },

    lists: {
      names,
      items: (list, where = 'todo') => state.lists[list].filter(item => where === 'trash' ? item.deleted : !item.deleted && item.done === (where === 'done')),
      /* Adds several at once. Things already waiting on the list are left alone and named in "already". */
      async add(list, wanted) {
        const added = [], already = [], rowsIn = inList(list);
        if (shared) return addShared('lists', list, wanted.map(raw => cleanItem(raw)).filter(Boolean).map(({title, quantity, notes}) => ({title, quantity, notes})));
        await change('lists', draft => {
          for (const raw of wanted) {
            const item = cleanItem({title: raw.title, quantity: raw.quantity, notes: raw.notes}); if (!item) continue;
            const same = rowsIn(draft).some(row => !row.done && !row.deleted && row.title.toLowerCase() === item.title.toLowerCase());
            if (same) { already.push(item.title); continue; }
            if (rowsIn(draft).length >= MAX_ITEMS) throw new Error('This list is full. Empty its Trash first.');
            rowsIn(draft).splice(added.length, 0, item); added.push(item);
          }
        });
        return {added, already, undo: () => change('lists', draft => { const ids = added.map(item => item.id); draft[list] = draft[list].filter(row => !ids.includes(row.id)); })};
      },
      get: (list, id) => state.lists[list].find(item => item.id === id),
      edit: (list, id, fields, seen) => editItem(list, id, row => { const next = cleanItem({...row, ...fields}); if (!next) throw new Error('Give it a name to save it.'); return next; }, seen),
      finish: (list, id, done = true, seen) => editItem(list, id, row => ({...row, done}), seen),
      trash: (list, id, deleted = true, seen) => editItem(list, id, row => ({...row, deleted}), seen),
      async emptyTrash(list) { inList(list); if (shared) { await send({do: 'empty', ...place('lists', list)}); return; } await change('lists', draft => { draft[list] = draft[list].filter(row => !row.deleted); }); }
    },

    reminders: {
      waiting: () => state.reminders.filter(r => !r.done).sort((a, b) => a.at - b.at),
      done: () => state.reminders.filter(r => r.done).sort((a, b) => b.at - a.at),
      async add(fields) {
        const reminder = cleanReminder(fields); if (!reminder || !Number(fields.at)) throw new Error('A reminder needs words and a time.');
        if (shared) { const {title, at, repeat} = reminder, {added, undo} = await addShared('reminders', '', [{title, at, repeat}]); return {reminder: added[0], undo}; }
        await change('reminders', draft => { if (draft.length >= MAX_ITEMS) throw new Error('There are too many reminders. Remove some first.'); draft.push(reminder); });
        return {reminder, undo: () => change('reminders', draft => ({replace: draft.filter(r => r.id !== reminder.id)}))};
      },
      get: id => state.reminders.find(r => r.id === id),
      edit: (id, fields, seen) => editReminder(id, row => { const next = cleanReminder({...row, ...fields}); if (!next) throw new Error('A reminder needs words and a time.'); return next; }, seen),
      /* Done once is done. A repeating one moves on to its next time after now, at the same time of day. */
      finish: (id, seen) => editReminder(id, row => {
        if (!row.repeat) return {...row, done: true};
        const step = row.repeat === 'weekly' ? 7 : 1, next = new Date(row.at);
        const behind = Math.floor(-dayOf(next) / step); if (behind > 1) next.setDate(next.getDate() + (behind - 1) * step);
        do next.setDate(next.getDate() + step); while (next <= today());
        return {...row, at: next.getTime()};
      }, seen),
      reopen: (id, seen) => editReminder(id, row => ({...row, done: false}), seen),
      remove: (id, seen) => editReminder(id, () => null, seen)
    },

    /* What is real here, so nobody calls it a sample, or the other way around. */
    real: {calendar: !!calendar, weather: !weather, cameras: !!live},
    /* Calendar events with real dates, the ones already over left out. */
    calendar(days = 7) {
      if (calendar) return calendarRows(calendar.get(), days);
      return state.calendar.map(e => { const d = midnight(Number(e.day) || 0), m = minutes(e.time); d.setHours(Math.floor(m / 60), m % 60); return {title: text(e.title, 200), at: d.getTime(), day: Number(e.day) || 0}; })
        .filter(e => e.day >= 0 && e.day < days && (e.day > 0 || e.at > today().getTime() - 3600000)).sort((a, b) => a.at - b.at);
    },
    weather: () => weather ? state.weather : null,

    security: {
      cameras, events, mode: () => state.mode, alerts: rings,
      setMode: async mode => { if (!Object.hasOwn(MODES, mode)) throw new Error('No such mode.'); const before = state.mode; await change('mode', () => ({replace: mode})); return () => change('mode', () => ({replace: before})); }
    },

    /* What the bell shows: reminders that are due or come up within a day, and events: the sample ones the mode lets through, or real people and packages. */
    alerts() {
      const t = today().getTime(), names = cameraNames();
      const due = state.reminders.filter(r => !r.done && r.at < t + 86400000).sort((a, b) => a.at - b.at).map(r => ({id: 'r:' + r.id + ':' + r.at, kind: 'reminder', title: r.title, at: r.at}));
      const seen = events().filter(rings).reverse().map(e => ({id: 'e:' + e.id, kind: 'event', title: e.says, min: e.min, camera: names[e.camera], event: e.id}));
      return [...due, ...seen].map(alert => ({...alert, unread: !state.readAlerts.includes(alert.id)}));
    },
    readAlerts(ids) { return change('readAlerts', draft => ({replace: [...new Set([...draft, ...ids])].slice(-1000)})); },

    find(words) {
      const term = words.trim().toLowerCase(); if (term.length < 2) return [];
      const has = (...parts) => parts.some(part => part && part.toLowerCase().includes(term)), camera = cameraNames();
      return [
        ...names.flatMap(list => state.lists[list.id].filter(i => !i.deleted && has(i.title, i.notes)).map(i => ({kind: 'list', list: list.id, title: i.title, where: list.name + (i.done ? ', done' : '')}))),
        ...state.reminders.filter(r => !r.done && has(r.title)).map(r => ({kind: 'reminder', title: r.title, at: r.at})),
        ...this.calendar().filter(e => e.once !== false && has(e.title)).map(e => ({kind: 'calendar', title: e.title, at: e.at, day: e.day, words: e.words})),
        ...events().filter(e => has(e.says, e.kind, camera[e.camera])).map(e => ({kind: 'event', title: e.says, where: camera[e.camera], event: e.id}))
      ].slice(0, 40);
    }
  };
}
/* "Start over": forget everything this browser saved, looks included when asked. */
export function forget(storage, looks = false) { for (const part of ['lists', 'reminders', 'readAlerts', 'mode', ...(looks ? ['looks'] : [])]) storage.drop(part); }
