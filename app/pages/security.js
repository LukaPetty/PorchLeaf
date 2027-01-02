import {h, group} from '../controls.js';
import {clock} from '../read.js';
import {head, sheet, round, choice, saving, count, empty, replay} from '../parts.js';
import {scene} from '../drawings.js';
import {MODES} from '../store.js';
import {KINDS} from '../cameras.js';
import {dayLine} from '../day.js';
import live from './live.js';

let filter = 'all';
/* Drawn cameras and a made-up day. With real cameras, live.js shows the page instead. */
export default function (main, app) {
  if (app.cams) return live(main, app);
  const {store, cameras, handed} = app;
  const {security} = store, events = security.events(), byId = Object.fromEntries(cameras.map(c => [c.id, c]));
  const top = head('Security');
  const says = e => KINDS[e.kind][0] + ' · ' + byId[e.camera].name;

  /* ---------- Cameras: one drawn picture each ---------- */
  function full(at) {
    const view = h('div', {class: 'full'}), name = h('p', {class: 'lead', 'aria-live': 'polite'});
    const show = n => { at = (n + cameras.length) % cameras.length; view.replaceChildren(scene(cameras[at].scene)); name.textContent = cameras[at].name + ' · ' + (at + 1) + ' of ' + cameras.length; };
    show(at); sheet('Camera', view, h('div', {class: 'row'}, name, cameras.length > 1 ? h('span', {class: 'row'}, round('back', 'Previous camera', () => show(at - 1)), round('fwd', 'Next camera', () => show(at + 1))) : null)).classList.add('wide');
  }
  const cams = h('div', {class: 'cams'}, cameras.map((c, i) => { const n = events.filter(e => e.camera === c.id).length; return h('button', {class: 'cam', 'aria-label': 'Open ' + c.name, onclick: () => full(i)}, scene(c.scene), h('span', {class: 'tag'}, 'DRAWING'), h('span', {class: 'cam-name'}, c.name, h('small', {}, n ? count(n, 'event') : 'Nothing seen'))); }));

  /* ---------- One event, played as a short drawn scene ---------- */
  function play(event) {
    let at = events.indexOf(event); const view = h('div', {class: 'full'}), words = h('p', {class: 'lead', 'aria-live': 'polite'});
    const show = n => { at = Math.max(0, Math.min(events.length - 1, n)); const e = events[at]; view.replaceChildren(scene(byId[e.camera].scene, e.kind)); replay(view, 'playing'); words.textContent = clock(e.min) + ', ' + byId[e.camera].name + '. ' + e.says; back.disabled = !at; next.disabled = at === events.length - 1; day.pick(at); };
    const back = round('back', 'Earlier event', () => show(at - 1)), next = round('fwd', 'Later event', () => show(at + 1));
    sheet('Sample event', view, words, h('div', {class: 'row'}, back, h('button', {class: 'b c', onclick: () => show(at)}, 'Play again'), next)).classList.add('wide'); show(at);
  }

  const day = dayLine({events: () => events, says, play});

  /* ---------- Events, by kind or camera ---------- */
  const kinds = Object.keys(KINDS).filter(k => events.some(e => e.kind === k)), options = [['all', 'All'], ...kinds.map(k => [k, KINDS[k][1] + ' ' + events.filter(e => e.kind === k).length]), ...cameras.filter(c => events.some(e => e.camera === c.id)).map(c => ['cam:' + c.id, c.name])];
  if (!options.some(([v]) => v === filter)) filter = 'all';
  const filters = choice('Which events', options, filter, v => { filter = v; draw(); }, 'tabs'), rows = h('ul', {class: 'slab events'});
  const modes = choice('Sample mode', Object.entries(MODES).map(([v, m]) => [v, m.name, m.note]), security.mode(), v => saving(() => security.setMode(v), MODES[v].name + ' mode'));
  function draw() {
    const mode = security.mode(), shown = events.filter(e => filter === 'all' || filter === e.kind || filter === 'cam:' + e.camera).reverse();
    filters.show(filter); modes.show(mode); top.say(MODES[mode].name + ' mode, sample data');
    rows.replaceChildren(...shown.map(e => h('li', {}, h('button', {class: 'event', onclick: () => play(e)}, h('span', {class: 'thumb'}, scene(byId[e.camera].scene, e.kind)), h('span', {}, h('strong', {}, e.says), h('small', {}, clock(e.min) + ' · ' + byId[e.camera].name)), h('em', {}, security.alerts(e) ? 'Alert' : 'Quiet')))));
  }

  main.append(top.el, h('p', {class: 'note'}, h('strong', {}, 'These are drawings, not cameras.'), ' This page is not a security system. It watches nothing and warns nobody.'), cams);
  if (events.length) main.append(h('h2', {class: 'over'}, 'Sample day', h('span', {}, count(events.length, 'event'))), day.scrub, day.row, filters, rows);
  else main.append(empty('No sample events'));
  main.append(h('h2', {class: 'over'}, 'Security mode'), modes, h('p', {class: 'lead'}, 'The mode decides which sample events count as alerts under the bell. Nothing is armed.'));
  group(filters); group(modes); day.draw(); draw();
  const asked = handed && events.find(e => e.id === handed.event); if (asked) play(asked);
  return store.watch(draw);
}
