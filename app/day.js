/* The day as a line you can slide along, from one event to the next. */
import {h, slide} from './controls.js';
import {clock} from './read.js';
import {round} from './parts.js';

/* events() gives the events, oldest first. says(event) names one, play(event) opens it. */
export function dayLine({events, says, play}) {
  let id = null;   // null: the latest one, also when new ones come
  const line = h('b'), bars = h('div', {class: 'bars', 'aria-hidden': 'true'}, Array.from({length: 96}, (_, i) => h('i', {'data-i': String(i)})));
  const scrub = h('div', {class: 'scrub slide', role: 'slider', tabindex: '0', 'aria-label': 'Look back through the day', 'aria-valuemin': '1'}, line, bars);
  const at = () => { const all = events(), n = all.findIndex(e => e.id === id); return n < 0 ? all.length - 1 : n; };
  const back = round('back', 'Earlier event', () => pick(at() - 1)), next = round('fwd', 'Later event', () => pick(at() + 1)), button = h('button', {class: 'b c', onclick: () => { const e = events()[at()]; if (e) play(e); }}, 'Play');
  function pick(n) { const all = events(); if (!all.length) return; n = Math.max(0, Math.min(all.length - 1, n)); id = n === all.length - 1 ? null : all[n].id; draw(); }
  function draw() {
    const all = events(), n = at(), e = all[n]; if (!e) return;
    const words = clock(e.min) + ' · ' + says(e); if (line.textContent !== words) line.textContent = words;
    for (const [name, value] of [['valuemax', all.length], ['valuenow', n + 1], ['valuetext', words]]) scrub.setAttribute('aria-' + name, String(value));
    const has = new Set(all.map(x => Math.floor(x.min / 15))), now = Math.floor(e.min / 15);
    for (const bar of bars.children) { const i = +bar.dataset.i; bar.className = i === now ? 'now' : has.has(i) ? 'has' : ''; }
    back.disabled = !n; next.disabled = n === all.length - 1; button.textContent = n === all.length - 1 ? 'Play the latest' : 'Play';
  }
  slide(scrub, 34, at, pick, () => events().length - 1);
  bars.addEventListener('click', e => { const i = e.target.dataset.i, all = events(); if (i === undefined || !all.length) return; pick(all.reduce((best, x, n) => Math.abs(x.min / 15 - i) < Math.abs(all[best].min / 15 - i) ? n : best, 0)); });
  return {scrub, row: h('div', {class: 'row center'}, back, button, next), pick, draw, show: event => pick(events().findIndex(e => e.id === event.id))};
}
