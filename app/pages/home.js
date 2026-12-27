import {h, icon, toast, slide, group, when as ruler} from '../controls.js';
import {readItems, readWhen, startAt, dateOf, dayName, dayOf, clock, midnight, today} from '../read.js';
import {typeBox, saving, sheet, round, choice, when, count, replay} from '../parts.js';
import blocks from './blocks.js';
import {houseLeaf, sky, skyName, scene} from '../drawings.js';
import {livePicture} from './live.js';
import {dayAt, dayWord, calendarGaps, sampleWeather, weatherHours, weatherAge, hourName} from '../days.js';
import {ago} from '../services.js';

const out = (href, words, cls = '') => h('a', {href, class: cls, target: '_blank', rel: 'noopener noreferrer'}, words);   // opens another site, but only when it is tapped
const time = at => { const d = new Date(at); return clock(d.getHours() * 60 + d.getMinutes()); };
export default function (main, app) {
  const {store, looks, names, cameras, cams, cal, sky: wx, tiles, has, go} = app, redraw = [], leaving = [];

  /* ---------- Head: the logo, a greeting and the bell ---------- */
  const EXTRA = tiles.filter(tile => ['checks', 'adblock', 'gamemode'].includes(tile)), {services} = app, fact = h('p', {class: 'fact'});
  const hello = h('h1', {tabindex: '-1'}), badge = h('span', {class: 'bell-count'}), logo = houseLeaf(); logo.classList.add('grow');
  const bell = round('bell', 'Alerts', openAlerts, 'bell'); bell.append(badge);
  main.append(h('header', {class: 'head home-head'}, h('span', {class: 'logo'}, logo), h('div', {class: 'head-text'}, hello, fact), bell));
  redraw.push(() => {
    const hour = today().getHours(), you = looks.you(), unread = store.alerts().filter(a => a.unread).length;
    hello.textContent = (hour < 5 ? 'Good night' : hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening') + (you ? ', ' + you : '');
    const says = whatIsReal(); if (fact.textContent !== says) fact.textContent = says;
    badge.hidden = !unread; badge.textContent = unread > 9 ? '9+' : unread; bell.setAttribute('aria-label', unread ? count(unread, 'new alert') : 'Alerts');
  });
  /* One true line about what is real here. Find and the bell use the calendar and the events, so those count also without a block. */
  function whatIsReal() {
    const real = [cams ? 'cameras' : '', cal ? 'calendar' : '', wx && tiles.includes('weather') ? 'weather' : '', app.brain && has('chat') ? 'chat' : ''].filter(Boolean), last = real.pop(), sample = !store.shared || !cal || !cams && cameras.length > 0 || !wx && tiles.includes('weather') && store.weather();
    const parts = [store.shared ? 'lists are shared' : '', last ? (real.length ? real.join(', ') + ' and ' : '') + last + (real.length || last === 'cameras' ? ' are real' : ' is real') : '', EXTRA.some(services.live) ? 'services are live' : ''].filter(Boolean);
    if (!parts.length) return 'Showing sample data'; const words = parts.join(', '); return words[0].toUpperCase() + words.slice(1) + (sample ? ', the rest is sample data' : '');
  }
  function openAlerts() {
    const alerts = store.alerts(), rows = kind => alerts.filter(a => a.kind === kind), box = h('div', {class: 'results'});
    const part = (title, list, page) => { if (list.length) box.append(h('h3', {}, title), ...list.slice(0, 40).map(a => h(has(page) ? 'button' : 'div', {class: 'result', onclick: has(page) ? () => go(page, a.event ? {event: a.event} : null) : null}, h('strong', {}, a.title), h('small', {}, (a.unread ? 'New · ' : '') + (a.kind === 'event' ? clock(a.min) + ' · ' + a.camera : (a.at < Date.now() ? 'Due since ' : '') + when(a.at)))))); };
    part('Reminders', rows('reminder'), 'reminders'); part(cams ? 'Seen today' : 'Sample events', rows('event'), 'security');
    sheet('Alerts', alerts.length ? box : h('p', {class: 'lead'}, 'Nothing new'));
    const fresh = alerts.filter(a => a.unread).map(a => a.id); if (fresh.length) store.readAlerts(fresh).catch(error => toast(error.message));
  }

  /* ---------- The text box: ask, add to a list, make a reminder, or find ---------- */
  const canAsk = has('chat'), listsOn = names.length > 0, places = [...names.map(l => [l.id, l.name]), ['remind', 'Reminder']];
  let mode = '', target = places[0][0], own = false, picker = null;
  const hint = canAsk ? 'Ask, add or find' : 'Add or find';
  const box = typeBox({label: hint, button: canAsk ? 'Ask' : 'Find', glyph: canAsk ? 'up' : 'search', max: 1000, submit, input: update});
  const what = h('div', {class: 'bits', role: 'group', 'aria-label': 'What to do with it'},
    canAsk ? h('button', {class: 'bit h', onclick: ask}, 'Ask ' + looks.assistant()) : null, h('button', {class: 'bit', 'aria-expanded': 'false', onclick: () => adding(target === 'remind' ? places[0][0] : target)}, listsOn ? 'Add to list' : 'Remind me'),
    listsOn ? h('button', {class: 'bit', onclick: () => adding('remind')}, 'Remind me') : null, h('button', {class: 'bit', onclick: find}, 'Find'));
  const which = choice('Where it goes', places, target, v => adding(v)), items = h('div', {class: 'bits'}), note = h('p', {class: 'fine', role: 'status'}), place = h('div');
  const save = h('button', {class: 'b c full', onclick: add}, 'Add'), addBox = h('div', {class: 'adding', hidden: true}, which, items, place, note, save);
  box.inside.append(what, addBox); main.append(box.el);
  const reminder = () => { const read = readWhen(box.field.value); return {title: read.title, note: read.note, ...(own ? picker.value : startAt(read))}; };
  function adding(to) { target = to; mode = 'add'; addBox.hidden = false; what.hidden = true; which.show(to); update(); group(which); }
  function submit() { if (!box.field.value.trim()) return box.field.focus(); if (mode === 'add') add(); else if (canAsk) ask(); else find(); }
  function ask() { const text = box.field.value.trim(); if (text) go('chat', {ask: text}); }
  function done() { mode = ''; own = false; addBox.hidden = true; what.hidden = false; box.clear(); }
  function update() {
    const text = box.field.value.trim(); box.open(!!text); if (!text) { mode = ''; own = false; addBox.hidden = true; what.hidden = false; return; }
    if (mode !== 'add') return;
    const remind = target === 'remind'; place.hidden = !remind; note.textContent = '';
    if (!remind) { items.replaceChildren(...readItems(text).map(i => h('span', {class: 'bit'}, i.title, i.quantity ? h('b', {}, i.quantity) : null))); save.textContent = 'Add to ' + names.find(l => l.id === target).name; return; }
    if (!picker) { picker = ruler(startAt(readWhen(text)), () => { own = true; say(); }); place.append(picker.el); }
    if (!own) picker.set({...startAt(readWhen(text)), touched: false}); say(); save.textContent = 'Set reminder';
  }
  function say() { const v = reminder(); items.replaceChildren(h('span', {class: 'bit'}, (v.title || 'What should it say?') + ' · ' + dayName(v.day) + ', ' + clock(v.min))); note.textContent = v.note || (dateOf(v) < today() ? 'That time has already passed. Pick another one.' : ''); }
  async function add() {
    save.disabled = true;
    try {
      if (target === 'remind') {
        const v = reminder(), at = dateOf(v); if (!v.title) throw new Error('What should it remind you of?'); if (at < today()) throw new Error('That time has already passed.');
        const {undo} = await store.reminders.add({title: v.title, at: at.getTime(), repeat: v.repeat}); done(); toast(v.title + ' · ' + when(at), () => saving(undo));
      } else {
        const {added, already, undo} = await store.lists.add(target, readItems(box.field.value)); done();
        toast([added.length > 1 ? added.length + ' things added' : added.length ? added[0].title + ' added' : '', already.length ? already[0] + (already.length > 1 ? ' and more were' : ' was') + ' already there' : ''].filter(Boolean).join('. '), added.length ? () => saving(undo) : null);
      }
    } catch (error) { toast(error.message); } finally { save.disabled = false; }
  }
  function find() {
    const results = h('div', {class: 'results', role: 'status'}), field = h('input', {type: 'text', class: 'line', 'aria-label': 'Find', placeholder: 'Find', maxlength: '100', autocomplete: 'off', enterkeyhint: 'search', value: box.field.value.trim().slice(0, 100)});
    const draw = () => { const found = store.find(field.value); results.replaceChildren(...(found.length ? found.map(f => { const page = {list: 'lists', reminder: 'reminders', event: 'security', calendar: ''}[f.kind], open = page && has(page); return h(open ? 'button' : 'div', {class: 'result', onclick: open ? () => go(page, f.event ? {event: f.event} : null) : null}, h('strong', {}, f.title), h('small', {}, {list: f.where, reminder: 'Reminder', calendar: cal ? 'Calendar' : 'Sample calendar', event: (cams ? 'Seen today, ' : 'Sample event, ') + f.where}[f.kind] + (f.words ? ' · ' + dayWord(f.day, cal?.get().clock) + ', ' + f.words : f.at ? ' · ' + when(f.at) : ''))); }) : [h('p', {class: 'lead'}, field.value.trim().length < 2 ? 'Type at least two letters.' : 'Nothing found')])); };
    field.addEventListener('input', draw); draw(); sheet('Find', field, results);
  }

  /* ---------- Tiles ---------- */
  const grid = h('div', {class: 'grid'});
  const hit = (page, label, onclick) => page ? h('a', {class: 'hit', href: '#' + page, 'aria-label': label, draggable: 'false'}) : h('button', {class: 'hit', 'aria-label': label, onclick});
  const make = {
    ...blocks(app, redraw),
    calendar() {
      let day = 0; const name = h('h2'), number = h('div', {class: 'n'}), first = h('strong'), more = h('span'), bars = h('span', {class: 'wk', 'aria-hidden': 'true'}, Array.from({length: 7}, () => h('i')));
      const step = h('button', {class: 'step', 'aria-label': 'Next day', onclick: () => { day = (day + 1) % 7; draw(); replay(number, 'flip'); }}, icon('fwd'));
      const el = h('section', {class: 'tile slide', 'data-kind': 'calendar'}, hit('', 'Open the week. Left and right arrows change the day', week), h('div', {class: 'tile-top'}, name, step), number, h('div', {class: 'says'}, first, more), bars);
      const say = e => e.short || time(e.at), at = () => cal ? cal.get() : {state: 'read'};
      function draw() {
        const view = at(), all = store.calendar(), on = all.filter(e => e.day === day), next = !on.length && !day && all[0], date = d => dayAt(d, view.clock), gaps = cal ? calendarGaps(view) : [];
        name.textContent = day ? date(day).long : 'Today'; number.textContent = date(day).number;
        first.textContent = on.length ? on[0].title : view.state === 'waiting' ? 'Looking…' : view.state === 'unknown' ? 'Can’t be read' : gaps.length ? 'Nothing found' : day ? 'Nothing planned' : 'Clear from here';
        more.textContent = [on.length ? say(on[0]) + (on.length > 1 ? ' · +' + (on.length - 1) + ' more' : '') : next ? date(next.day).short + ' ' + say(next) + ' · ' + next.title : '', gaps.length && view.state === 'read' ? (view.why ? 'Read ' + ago(view.age) : 'Not all of it is here') : ''].filter(Boolean).join(' · ');
        [...bars.children].forEach((bar, i) => { bar.className = i === day ? 'on' : all.some(e => e.day === i) ? 'ev' : ''; });
      }
      function week() {
        const view = at(), all = store.calendar(), gaps = cal ? calendarGaps(view) : [], days = h('div', {class: 'results'}, Array.from({length: 7}, (_, d) => { const on = all.filter(e => e.day === d); return [h('h3', {}, dayWord(d, view.clock)), ...(on.length ? on.map(e => h('div', {class: 'result'}, h('strong', {}, e.title), h('small', {}, (e.words || time(e.at)) + (e.name ? ' · ' + e.name : '')))) : [h('div', {class: 'result'}, h('small', {}, gaps.length ? 'Nothing found' : 'Nothing planned'))])]; }).flat());
        sheet('This week', ...gaps.map(words => h('p', {class: 'note'}, words)), view.state === 'read' ? days : view.state === 'waiting' ? h('p', {class: 'lead'}, 'Looking…') : null, h('p', {class: 'lead'}, cal ? 'Change events in your calendar app. This only shows them.' : 'Sample calendar'));
      }
      slide(el, 18, () => day, n => { day = n; draw(); }, () => 6); redraw.push(draw); return el;
    },
    weather() {
      const sample = store.weather(); if (!wx && !sample) return null;
      let hour = 0, hours = []; const look = () => { const view = wx ? wx.get() : sampleWeather(sample); hours = weatherHours(view); if (hour >= hours.length) hour = 0; return view; };
      const name = h('h2'), big = h('div', {class: 'n'}), art = h('span', {class: 'art'}), words = h('strong'), small = h('small'), bars = h('span', {class: 'hrs', 'aria-hidden': 'true'}, Array.from({length: 12}, () => h('i')));
      const step = h('button', {class: 'step', 'aria-label': 'Next hour', onclick: () => { if (hours.length) hour = (hour + 1) % hours.length; draw(); replay(big, 'flip'); }}, icon('fwd'));
      const el = h('section', {class: 'tile slide', 'data-kind': 'weather'}, hit('', 'Open the hours. Left and right arrows change the hour', open), h('div', {class: 'tile-top'}, name, step), h('div', {class: 'temp'}, big, art), h('div', {class: 'says'}, words, small), wx ? h('div', {class: 'foot'}, bars, out('https://open-meteo.com/', 'Open-Meteo', 'source')) : bars);
      function draw() {
        const view = look(), x = hours[hour]; step.hidden = !x;
        if (!x) { name.textContent = 'Weather'; big.textContent = '–'; art.replaceChildren(); delete art.dataset.is; words.textContent = view.state === 'unknown' ? 'Unknown' : 'Looking…'; small.textContent = view.state === 'unknown' ? view.why : ''; for (const bar of bars.children) bar.className = ''; return; }
        const temps = hours.map(one => one.temp), low = Math.min(...temps), span = Math.max(1, Math.max(...temps) - low), old = weatherAge(view), is = x.sky + x.night;
        name.textContent = hour ? hourName(x.at, view.clock) : view.place || 'Weather'; big.textContent = x.temp + '°'; if (art.dataset.is !== is) { art.dataset.is = is; art.replaceChildren(sky(x.sky, x.night)); }
        words.textContent = skyName(x.sky); small.textContent = (old ? 'Read ' + old + ' · ' : '') + 'H ' + view.high + '° · L ' + view.low + '°' + (view.rain === null ? '' : ' · ' + view.rain + '% rain');
        [...bars.children].forEach((bar, i) => { bar.className = i < temps.length ? (i === hour ? 'on ' : '') + 'h' + Math.round((temps[i] - low) / span * 5) : ''; });
      }
      function open() {
        const view = look(), rows = h('div', {class: 'results'}, hours.map((x, i) => h('div', {class: 'result across'}, h('strong', {}, i ? hourName(x.at, view.clock) : 'Now'), h('small', {}, skyName(x.sky) + (x.rain ? ', ' + x.rain + '% chance' : '')), h('b', {}, x.temp + '°' + (view.unit || '')))));
        if (!wx) return sheet('Sample weather', rows);
        sheet(hours.length ? 'Weather in ' + view.place : 'Weather', view.why ? h('p', {class: 'note'}, view.why + (hours.length ? ' This is from ' + ago(view.age) + '.' : '')) : null, hours.length ? rows : view.why ? null : h('p', {class: 'lead'}, 'Looking…'),
          h('p', {class: 'lead'}, 'A forecast can be wrong. Don’t rely on this page for storm warnings.'), h('p', {class: 'fine'}, out('https://open-meteo.com/', 'Weather data by Open-Meteo.com'), ', ', out('https://creativecommons.org/licenses/by/4.0/', 'CC BY 4.0'), ', rounded and shortened here.'));
      }
      slide(el, 14, () => hour, n => { hour = n; draw(); }, () => Math.max(0, hours.length - 1)); redraw.push(draw); return el;
    },
    lists() {
      if (!names.length) return null;
      const total = h('h2', {class: 'title'}), rows = h('div'), el = h('section', {class: 'tile', 'data-page': 'lists', 'data-kind': 'lists'}, has('lists') ? hit('lists', 'Open lists') : null, total, rows);
      let held = [];   // a row you just ticked stays in place, so a second tap takes it back
      redraw.push(() => {
        const all = names.flatMap(l => store.lists.items(l.id).map(item => ({...item, list: l.id}))); total.textContent = all.length ? all.length + ' to do' : 'All done';
        const find = (list, id) => [...store.lists.items(list), ...store.lists.items(list, 'done')].find(i => i.id === id);
        held = held.map(r => { const item = find(r.list, r.id); return item && {...item, list: r.list}; }).filter(Boolean);
        for (const item of all) if (held.length < 3 && !held.some(r => r.id === item.id && r.list === item.list)) held.push(item);
        if (held.length && held.every(r => r.done) && all.length) held = all.slice(0, 3);
        const focus = document.activeElement?.closest?.('.tick')?.dataset.key;
        rows.replaceChildren(...held.map(item => h('button', {class: 'tick', 'data-key': item.list + item.id, 'aria-pressed': String(item.done), onclick: () => saving(() => store.lists.finish(item.list, item.id, !item.done, item.stamp))}, h('i', {}), h('span', {}, item.title))));
        if (focus) [...rows.children].find(b => b.dataset.key === focus)?.focus();
      });
      return el;
    },
    reminders() {
      const due = h('h2', {class: 'title'}), title = h('strong'), small = h('small'); let next = null;
      const button = h('button', {class: 'b', onclick: () => { const {id, title, stamp} = next; return saving(() => store.reminders.finish(id, stamp), title + ' done'); }}, 'Done');
      const el = h('section', {class: 'tile', 'data-page': 'reminders', 'data-kind': 'reminders'}, hit('reminders', 'Open reminders'), due, h('div', {class: 'says'}, title, small), button);
      redraw.push(() => {
        next = store.reminders.waiting()[0]; button.hidden = !next; if (!next) { due.textContent = 'None set'; title.textContent = small.textContent = ''; return; }
        const left = Math.ceil((next.at - today()) / 60000), day = dayOf(new Date(next.at));
        due.textContent = left <= 0 ? 'Due now' : left < 60 ? 'In ' + left + ' min' : (day ? midnight(day).toLocaleDateString([], day < 7 ? {weekday: 'short'} : {month: 'short', day: 'numeric'}) + ' ' : '') + time(next.at);
        title.textContent = next.title; small.textContent = {daily: 'Every day', weekly: 'Every week'}[next.repeat] || '';
      });
      return el;
    },
    security() {
      if (cams) return realCameras();
      if (!cameras.length) return null;
      let at = 0; const art = h('div', {class: 'picture'}), name = h('span', {class: 'pill'}), line = h('p', {class: 'camera-line'});
      const el = h('section', {class: 'tile wide', 'data-page': 'security', 'data-kind': 'security'}, art, hit('', 'Show the next picture', () => { at = (at + 1) % cameras.length; draw(); }), h('div', {class: 'camera-labels'}, name, has('security') ? h('a', {class: 'pill light', href: '#security'}, 'All cameras') : null), line);
      function draw() { const c = cameras[at], last = store.security.events().filter(e => e.camera === c.id).pop(); if (art.dataset.id !== c.id) { art.dataset.id = c.id; art.replaceChildren(scene(c.scene)); } name.textContent = c.name; line.textContent = 'A drawing, not a camera' + (last ? ' · sample event at ' + clock(last.min) : ''); }
      redraw.push(draw); return el;
    }
  };
  /* Real cameras: one picture that keeps up while Home is open. A tap shows the next camera. */
  function realCameras() {
    let id = ''; const name = h('span', {class: 'pill'}), line = h('p', {class: 'camera-line'}), shown = livePicture(cams, () => id, 'big', 8000); shown.el.classList.add('picture');
    const move = () => { const all = cams.get().cameras; if (all.length) id = all[(all.findIndex(c => c.id === id) + 1) % all.length].id; draw(); shown.draw(); };
    const el = h('section', {class: 'tile wide', 'data-page': 'security', 'data-kind': 'security'}, shown.el, hit('', 'Show the next camera', move), h('div', {class: 'camera-labels'}, name, has('security') ? h('a', {class: 'pill light', href: '#security'}, 'All cameras') : null), line);
    function draw() {
      const view = cams.get(); if (!id && view.cameras.length) id = view.cameras[0].id;
      const c = cams.camera(id), last = view.events.filter(e => e.camera === id).pop(), says = view.state === 'unknown' ? view.why : view.state === 'waiting' ? 'Looking…' : c?.private ? 'Private right now' : last ? last.says + ' · ' + clock(last.min) : 'Nothing seen today';
      name.textContent = c ? c.name : 'Cameras'; if (line.textContent !== says) line.textContent = says;
    }
    redraw.push(draw); leaving.push(shown.stop); return el;
  }
  grid.append(...tiles.map(tile => make[tile]()).filter(Boolean)); main.append(grid);

  const draw = () => { for (const part of redraw) part(); };
  draw(); const stops = [store.watch(draw), EXTRA.length ? services.watch(draw) : () => {}, ...[cams, cal, tiles.includes('weather') ? wx : null].filter(Boolean).map(one => one.watch(draw)), ...leaving], timer = setInterval(draw, 30000), seen = () => { if (!document.hidden) draw(); };
  document.addEventListener('visibilitychange', seen);
  return () => { for (const stop of stops) stop(); clearInterval(timer); document.removeEventListener('visibilitychange', seen); };
}
