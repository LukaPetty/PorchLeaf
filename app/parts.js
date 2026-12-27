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
/* The one text box at the top of a page. With "lines" it takes several: it grows along, Enter sends, and Shift and Enter begin a new line. */
export function typeBox({label, hint, button, glyph = 'plus', max = 1500, submit, input, before, lines = false}) {
  const field = h(lines ? 'textarea' : 'input', {...(lines ? {rows: '1'} : {type: 'text'}), 'aria-label': label, placeholder: hint || label, autocomplete: 'off', enterkeyhint: lines ? 'send' : 'done', maxlength: String(max)});
  const send = h('button', {class: 'b r c', type: 'submit', 'aria-label': button, title: button}, icon(glyph)); send.type = 'submit';
  const form = h('form', {}, before, field, send), inside = h('div'), fold = h('div', {class: 'fold'}, inside), el = h('div', {class: 'type'}, form, fold);
  form.addEventListener('submit', e => { e.preventDefault(); submit(); });
  const fit = () => { if (lines) { field.style.height = 'auto'; field.style.height = Math.min(172, field.scrollHeight) + 'px'; el.classList.toggle('has', !!field.value.trim()); } };
  field.addEventListener('input', () => { fit(); input?.(); });
  if (lines) field.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); submit(); } });   // while someone picks a Japanese or Chinese word, Enter only picks it
  return {el, field, send, inside, open: on => fold.classList.toggle('open', on), set(words) { field.value = words; fit(); }, clear() { field.value = ''; fit(); el.classList.remove('has'); fold.classList.remove('open'); }};
}
/* A sheet: a dialog with a name and a close button. It removes itself when closed. */
export function sheet(title, ...body) {
  const name = h('h2', {id: 'sheet-name'}, title), el = h('dialog', {class: 'sheet', 'aria-labelledby': 'sheet-name'}, h('div', {class: 'sheet-head'}, name, round('x', 'Close', () => el.close())), ...body);
  el.addEventListener('close', () => el.remove()); el.addEventListener('click', e => { if (e.target === el) el.close(); });
  document.body.append(el); el.showModal(); return el;
}
/* A named text field, and one for a password with a button to see it. */
export function field(name, attrs = {}) { const input = h('input', {class: 'line', type: 'text', autocomplete: 'off', ...attrs}); return {input, el: h('label', {}, h('span', {}, name), input)}; }
export function secretField(name, autocomplete) {
  const {input, el} = field(name, {type: 'password', autocomplete, maxlength: '200', autocapitalize: 'none', spellcheck: 'false'});
  const show = h('button', {class: 'b', 'aria-label': 'Show the ' + name.toLowerCase(), 'aria-pressed': 'false', onclick: () => { const on = input.type === 'password'; input.type = on ? 'text' : 'password'; show.textContent = on ? 'Hide' : 'Show'; show.setAttribute('aria-pressed', String(on)); }}, 'Show');
  return {input, el: h('div', {class: 'secret'}, el, show)};
}
/* A new password, with a line that counts along while you type. */
const LEAST = 12, long = value => [...value.normalize('NFC')].length;
export function newSecretField(name) {
  const hint = h('p', {class: 'fine'}), made = secretField(name, 'new-password');
  const say = () => { const n = long(made.input.value); hint.textContent = !n ? 'At least ' + LEAST + ' characters. A few unrelated words work well.' : n < LEAST ? n + ' of ' + LEAST + ' characters' : 'Long enough. A few unrelated words work well.'; };
  made.input.addEventListener('input', say); say();
  return {...made, el: h('div', {class: 'new-secret'}, made.el, hint), short: () => long(made.input.value) < LEAST, clear() { made.input.value = ''; say(); }};
}
/* Why something was refused. It stands right above the field it is about, so a phone's keyboard can't hide it, and goes away once you type there. */
let boxes = 0;
export const refusal = (words = '') => h('p', {class: 'says-no', role: 'alert'}, words);
function show(box, words, from = box) { box.textContent = words; from.scrollIntoView({block: 'start', behavior: 'instant'}); replay(box, 'nudge'); }
export function refuse(field, words) {
  if (!field.no) {
    field.no = refusal(); field.no.id = 'no' + ++boxes; field.el.before(field.no);
    field.input.addEventListener('input', () => { field.no.textContent = ''; field.input.removeAttribute('aria-invalid'); field.input.removeAttribute('aria-describedby'); });
  }
  field.input.setAttribute('aria-invalid', 'true'); field.input.setAttribute('aria-describedby', field.no.id);
  field.input.focus({preventScroll: true}); show(field.no, words);
}
/* Sends a form and shows that it is busy. "about" says which field a refusal belongs to; anything else goes in the box at the button. */
export async function working(button, box, about, work) {
  const words = button.textContent, seen = new Promise(done => setTimeout(done, 400)); button.disabled = true; button.textContent = 'Working…'; box.textContent = '';
  let problem = null; try { await work(); } catch (error) { problem = error; await seen; }
  button.disabled = false; button.textContent = words; if (!problem) return;
  if (Object.hasOwn(about, problem.code)) refuse(about[problem.code], problem.message); else show(box, problem.message);
}
/* A button that asks once more before it does something. */
export function sure(words, again, cls, work) {
  let timer = 0; const button = h('button', {class: 'b ' + cls, onclick: () => { if (button.textContent === again) { clearTimeout(timer); work(); return; } button.textContent = again; timer = setTimeout(() => { button.textContent = words; }, 5000); }}, words);
  return button;
}
/* Two people changed the same thing. Says what the other one did and lets this person choose; nothing typed is lost. */
export function clash(status, {now, words, mine, theirs}) {
  status.replaceChildren(h('span', {}, !now ? 'Someone else deleted this.' : 'Someone else changed this. It now says: ' + words(now) + '.'),
    h('span', {class: 'pair'}, h('button', {class: 'bit h', onclick: mine}, now ? 'Keep mine' : 'Add mine again'), h('button', {class: 'bit', onclick: theirs}, now ? 'Use theirs' : 'Let it go')));
}
/* Is someone typing in this open row, or is something in it not saved yet? Then a refresh leaves the row where it is. */
export const inUse = li => !!li._keep || li._more.contains(document.activeElement) && document.activeElement.matches('input');
export function keepInUse(ul, rows) {
  [...ul.children].forEach((li, i) => { if (inUse(li) && !rows.some(row => row.id === li._item.id)) rows.splice(Math.min(i, rows.length), 0, li._item); });
  return rows;
}
export function empty(words) { return h('div', {class: 'empty'}, h('span', {class: 'badge'}, houseLeaf()), h('p', {}, words)); }
/* A switch or tabs: one choice out of a few. choices: [[value, name, small print]] */
export function choice(label, choices, value, pick, cls = 'tabs3') {
  const el = h('div', {class: cls, role: 'group', 'aria-label': label}, choices.map(([v, name, small]) => h('button', {'data-value': v, 'aria-pressed': String(v === value), onclick: () => pick(v)}, name, small ? h('small', {}, small) : null)));
  el.show = v => { for (const b of el.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.value === v)); };
  return el;
}
export function replay(el, name) { if (calm.matches) return; el.classList.remove(name); void el.offsetWidth; el.classList.add(name); }
