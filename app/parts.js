/* Small pieces several pages use. */
import {h, icon, toast, calm} from './controls.js';
import {houseLeaf} from './drawings.js';
import {clock, dayName, dayOf} from './read.js';

export const when = at => { const d = new Date(at); return dayName(dayOf(d)) + ', ' + clock(d.getHours() * 60 + d.getMinutes()); };
export const count = (n, one, many = one + 's') => n + ' ' + (n === 1 ? one : many);
export const round = (name, label, onclick, cls = '') => h('button', {class: 'b r ' + cls, 'aria-label': label, title: label, onclick}, icon(name));

/* The colored block at the top of a page. say() changes the line under the name. */
export function head(title, ...end) {
  const line = h('p', {class: 'fact'}), el = h('header', {class: 'head'}, h('div', {class: 'head-text'}, h('h1', {tabindex: '-1'}, title), line), ...end);
  return {el, say: text => { if (line.textContent !== text) line.textContent = text; }};
}
/* Runs a save. Shows what happened, with Undo when there is one; a failed save says so and gives back false. */
export async function saving(work, words) {
  try {
    const undo = await work();
    if (words) toast(words, typeof undo === 'function' ? () => saving(undo) : null);
    return true;
  } catch (error) { toast(error.message || 'That did not work.'); return false; }
}
/* The one text box at the top of a page. */
export function typeBox({label, hint, button, glyph = 'plus', max = 1500, submit, input, before}) {
  const field = h('input', {type: 'text', 'aria-label': label, placeholder: hint || label, autocomplete: 'off', enterkeyhint: 'done', maxlength: String(max)});
  const send = h('button', {class: 'b r c', type: 'submit', 'aria-label': button, title: button}, icon(glyph)); send.type = 'submit';
  const form = h('form', {}, before, field, send), inside = h('div'), fold = h('div', {class: 'fold'}, inside), el = h('div', {class: 'type'}, form, fold);
  form.addEventListener('submit', e => { e.preventDefault(); submit(); });
  field.addEventListener('input', () => input?.());
  return {el, field, send, inside, open: on => fold.classList.toggle('open', on), clear() { field.value = ''; el.classList.remove('has'); fold.classList.remove('open'); }};
}
/* A sheet: a dialog with a name and a close button. It removes itself when closed. */
export function sheet(title, ...body) {
  const name = h('h2', {id: 'sheet-name'}, title), el = h('dialog', {class: 'sheet', 'aria-labelledby': 'sheet-name'}, h('div', {class: 'sheet-head'}, name, round('x', 'Close', () => el.close())), ...body);
  el.addEventListener('close', () => el.remove()); el.addEventListener('click', e => { if (e.target === el) el.close(); });
  document.body.append(el); el.showModal(); return el;
}
export function empty(words) { return h('div', {class: 'empty'}, h('span', {class: 'badge'}, houseLeaf()), h('p', {}, words)); }
/* A switch or tabs: one choice out of a few. choices: [[value, name, small print]] */
export function choice(label, choices, value, pick, cls = 'tabs3') {
  const el = h('div', {class: cls, role: 'group', 'aria-label': label}, choices.map(([v, name, small]) => h('button', {'data-value': v, 'aria-pressed': String(v === value), onclick: () => pick(v)}, name, small ? h('small', {}, small) : null)));
  el.show = v => { for (const b of el.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.value === v)); };
  return el;
}
export function replay(el, name) { if (calm.matches) return; el.classList.remove(name); void el.offsetWidth; el.classList.add(name); }
