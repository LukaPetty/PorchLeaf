/* The controls every page shares: buttons and tabs that stretch, rows that open and swipe, an amount dial, a time ruler,
   one message at the bottom with Undo, and room for the phone keyboard. Nothing here knows what the data is. */
import {clock, dayName, dayOf, today} from './read.js';

export const calm = matchMedia('(prefers-reduced-motion: reduce)');
const SOFT = 'cubic-bezier(.2,1.2,.3,1)';
const SPRING = 'linear(0,.009,.035 2.1%,.141,.281 6.7%,.723 12.9%,.938 16.7%,1.017,1.077,1.121,1.149 24.3%,1.159,1.163,1.161,1.154 29.9%,1.129 32.8%,1.051 39.6%,1.017 43.1%,.991,.977 51%,.974 53.8%,.975 57.1%,.997 69.8%,1.003 76.9%,1.004 83.8%,1)';
const SVG = 'http://www.w3.org/2000/svg';
const PATHS = {
  plus: 'M12 5v14M5 12h14', check: 'M5 13l4 4L19 7', x: 'M6 6l12 12M18 6L6 18', go: 'M5 12h14M13 6l6 6-6 6', up: 'M12 19V5M6 11l6-6 6 6',
  search: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14ZM16 16l5 5', fwd: 'M9 5l7 7-7 7', back: 'M15 5l-7 7 7 7',
  trash: 'M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13', bell: 'M6 16V10a6 6 0 0 1 12 0v6l2 2H4ZM10 21h4',
  person: 'M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM4 20a8 6 0 0 1 16 0',
  later: 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16ZM12 8v4l3 2', undo: 'M9 7L4 12l5 5M4 12h11a5 5 0 0 1 0 10h-2',
  home: 'M4 11l8-7 8 7v9h-5v-6H9v6H4Z', chat: 'M4 5h16v11H10l-5 4v-4H4Z', security: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6Z',
  lists: 'M3 6l2 2 3-4M3 13l2 2 3-4M12 6h9M12 13h9M12 20h9M4 20h2', settings: 'M4 7h8M18 7h2M4 17h2M12 17h8M15 4a3 3 0 1 0 0 6 3 3 0 0 0 0-6ZM9 14a3 3 0 1 0 0 6 3 3 0 0 0 0-6Z'
};
export function icon(name) {
  const svg = document.createElementNS(SVG, 'svg'), path = document.createElementNS(SVG, 'path');
  svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('class', 'ic'); svg.setAttribute('aria-hidden', 'true');
  path.setAttribute('d', PATHS[name] || ''); svg.append(path); return svg;
}
export function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  if (tag === 'button') el.type = 'button';
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else if (key in el && !key.startsWith('aria') && typeof value !== 'string') el[key] = value;
    else el.setAttribute(key, value === true ? '' : value);
  }
  el.append(...kids.flat().filter(k => k !== null && k !== undefined && k !== false));
  return el;
}
export function anim(el, frames, duration, easing = SPRING) {
  if (calm.matches || document.hidden || !el.animate) return Promise.resolve();
  let run;
  try { run = el.animate(frames, {duration, easing}); }
  catch { run = el.animate(frames, {duration, easing: SOFT}); }   // Safari before 17.2 has no linear() springs
  return run.finished.catch(() => {});
}
export const pause = ms => new Promise(done => setTimeout(done, calm.matches ? 0 : ms));
/* ---------- One toast. Undo is offered only when the page passes a real undo. ---------- */
let toastEl = null, toastTimer = 0;
export function hideToast() { clearTimeout(toastTimer); if (toastEl) { toastEl.classList.remove('on'); toastEl.lastChild.onclick = null; } }
export function toast(text, undo, label = 'Undo') {
  if (!toastEl) {
    toastEl = h('div', {class: 'fl-toast', role: 'status'}, h('span'), h('button', {class: 'b'}));
    toastEl.addEventListener('focusin', () => clearTimeout(toastTimer));
    toastEl.addEventListener('focusout', () => { toastTimer = setTimeout(hideToast, 3000); });
  }
  const host = [...document.querySelectorAll('dialog[open]')].pop() || document.body;
  if (toastEl.parentNode !== host) host.append(toastEl);
  const [words, button] = toastEl.children;
  words.textContent = text; button.hidden = !undo; button.textContent = undo ? label : '';
  button.onclick = undo ? () => { hideToast(); undo(); } : null;
  void toastEl.offsetWidth; toastEl.classList.add('on');
  clearTimeout(toastTimer); toastTimer = setTimeout(hideToast, undo ? 8000 : Math.max(2600, text.length * 60));
}

/* ---------- Tabs, bar, switches: one shape that stretches to where you tap. Works on any group of buttons that
   already marks its choice, so the page scripts did not have to change. ---------- */
const ON = '[aria-selected=true],[aria-pressed=true],[aria-checked=true],[aria-current=page],.selected';
const groups = new WeakMap();
const sizes = new ResizeObserver(entries => { for (const e of entries) { const el = e.target; if (groups.has(el)) place(el, true); else if (groups.has(el.parentNode)) place(el.parentNode, true); } });
function place(el, still) {
  const st = groups.get(el); if (!st) return;
  const on = [...el.children].find(b => b !== st.blob && b.matches(ON) && b.offsetWidth);
  if (!on) { st.blob.style.opacity = 0; st.at = null; return; }
  const left = on.offsetLeft, right = el.scrollWidth - left - on.offsetWidth, top = on.offsetTop;
  if (st.at && st.at.left === left && st.at.right === right && st.at.top === top && st.at.h === on.offsetHeight) return;
  const jump = still || !st.at || calm.matches || st.at.top !== top, ahead = st.at && left > st.at.left;
  const quick = '.22s cubic-bezier(.3,.8,.4,1)', slow = '.55s var(--spring)';
  const s = st.blob.style;
  s.transition = jump ? 'none' : ahead ? 'right ' + quick + ',left ' + slow : 'left ' + quick + ',right ' + slow;
  s.left = left + 'px'; s.right = (el.clientWidth - left - on.offsetWidth) + 'px'; s.top = top + 'px'; s.height = on.offsetHeight + 'px'; s.opacity = 1;
  st.at = {left, right, top, h: on.offsetHeight};
  if (el.scrollWidth > el.clientWidth + 2) el.scrollTo({left: left - (el.clientWidth - on.offsetWidth) / 2, behavior: still || calm.matches ? 'auto' : 'smooth'});
}
export function group(el) {
  if (!el || groups.has(el)) return el;
  const blob = document.createElement('i'); blob.className = 'blob'; blob.setAttribute('aria-hidden', 'true');
  el.classList.add('seg'); el.prepend(blob); groups.set(el, {blob, at: null});
  new MutationObserver(() => { if (blob.parentNode !== el) el.prepend(blob); place(el); })
    .observe(el, {subtree: true, childList: true, attributes: true, attributeFilter: ['aria-selected', 'aria-pressed', 'aria-checked', 'aria-current', 'class', 'hidden']});
  sizes.observe(el);
  place(el, true); document.fonts?.ready.then(() => { if (el.isConnected) place(el, true); });
  return el;
}

/* ---------- Sideways swipe on a row. The screen's own edges are left alone: that is the phone's Back gesture. ---------- */
const EDGE = 26;
function swipe(li, face, sides) {
  let x0 = 0, y0 = 0, dx = 0, on = false, moved = false, id = 0;
  const under = li.querySelector('.under');
  const far = () => Math.min(110, face.offsetWidth * .34);
  face.addEventListener('pointerdown', e => {
    if (e.button || !e.isPrimary || li.classList.contains('busy') || e.clientX < EDGE || e.clientX > innerWidth - EDGE && e.pointerType === 'touch') return;
    if (e.target.closest('input,textarea,select')) return;
    on = true; moved = false; dx = 0; x0 = e.clientX; y0 = e.clientY; id = e.pointerId;
  });
  face.addEventListener('pointermove', e => {
    if (!on || e.pointerId !== id) return;
    dx = e.clientX - x0;
    if (!moved) {
      if (Math.abs(e.clientY - y0) > 10 && Math.abs(e.clientY - y0) > Math.abs(dx)) { on = false; return; }
      if (Math.abs(dx) < 10) return;
      moved = true; li.classList.add('sw'); li._moved = true; try { face.setPointerCapture(id); } catch { /* gone */ }
    }
    const side = dx > 0 ? sides.right() : sides.left();
    if (!side || side.blocked) dx /= 5;   // pulls a little, then springs back
    under.classList.toggle('l', dx < 0); under.classList.toggle('danger', !!side?.danger);
    under.classList.toggle('go', Math.abs(dx) > far());
    under.replaceChildren(h('span', {}, side ? icon(side.icon) : '', side ? side.label : ''));
    face.style.transform = 'translateX(' + dx + 'px)';
  });
  async function end(e) {
    if (!on || e.pointerId !== id) return;
    on = false; if (!moved) return;
    setTimeout(() => { li._moved = false; }, 60);
    const side = dx > 0 ? sides.right() : sides.left(), full = e.type === 'pointerup' && Math.abs(dx) > far() && side && !side.blocked;
    if (full) {
      const out = 'translateX(' + (dx > 0 ? 108 : -108) + '%)';
      await anim(face, [{transform: 'translateX(' + dx + 'px)'}, {transform: out}], 170, 'ease-out');
      face.style.transform = out;
      const kept = await side.run(li);      // the page saves; false or an error brings the row back
      if (kept !== false) { settle(); return; }
    }
    face.style.transform = '';
    await anim(face, [{transform: 'translateX(' + (full ? (dx > 0 ? 300 : -300) : dx) + 'px)'}, {transform: 'none'}], 650);
    settle();
    if (e.type === 'pointerup' && side?.blocked && Math.abs(dx) > 14) side.run(li);
  }
  function settle() { if (!on) { li.classList.remove('sw'); face.style.transform = ''; } }
  face.addEventListener('pointerup', end); face.addEventListener('pointercancel', end);
  face.addEventListener('click', e => { if (li._moved) { e.preventDefault(); e.stopPropagation(); } }, true);
}

/* ---------- A slab of rows. Rows that stay keep their element, so an open row, the keyboard and focus survive a refresh.
   A page sets li._keep while something typed in the open part is not saved yet. That part is then left alone.
   view(item) => {id, title, sub, qty, done, tick, right, left, stamp, cls}; more(box, item, li) fills the opened part. ---------- */
export function slab(ul, items, view, act) {
  const was = new Map([...ul.children].map(li => [li.dataset.id, li])), tops = new Map([...was].map(([id, li]) => [id, li.offsetTop]));
  const first = !ul.dataset.drawn; ul.dataset.drawn = '1';
  const rows = items.map(item => {
    const v = view(item); let li = was.get(String(v.id));
    if (!li) li = makeRow(ul, String(v.id), act);
    li._item = item; li._view = v; drawRow(li, act);
    return li;
  });
  const focus = document.activeElement;
  for (const li of [...ul.children]) if (!rows.includes(li)) li.remove();
  rows.forEach((li, i) => { if (ul.children[i] !== li) ul.insertBefore(li, ul.children[i] || null); });
  if (focus && focus !== document.activeElement && ul.contains(focus)) focus.focus({preventScroll: true});
  if (!first) for (const li of rows) {
    const from = tops.get(li.dataset.id);
    if (from === undefined) anim(li, [{transform: 'scale(.86)', opacity: 0}, {transform: 'none', opacity: 1}], 520);
    else if (Math.abs(from - li.offsetTop) > 2 && !li.classList.contains('open')) anim(li, [{transform: 'translateY(' + (from - li.offsetTop) + 'px)'}, {transform: 'none'}], 520);
  }
}
function makeRow(ul, id, act) {
  const title = h('button', {class: 't', 'aria-expanded': 'false'}), qty = h('span', {class: 'qty'});
  const tick = h('button', {class: 'ck'}, h('i', {}, icon('check')));
  const face = h('div', {class: 'face'}, tick, title, qty), more = h('div', {class: 'more'});
  const li = h('li', {'data-id': id, class: act.cls || ''}, h('div', {class: 'under', 'aria-hidden': 'true'}), face, h('div', {class: 'fold'}, h('div', {}, more)));
  Object.assign(li, {_title: title, _qty: qty, _tick: tick, _more: more, _face: face});
  tick.addEventListener('click', () => act.tick?.(li));
  title.addEventListener('click', () => { if (act.more) open(li, !li.classList.contains('open'), act); });
  swipe(li, face, {right: () => li._view.right, left: () => li._view.left});
  return li;
}
export function open(li, on, act = li._act) {
  li._act = act;
  for (const other of li.parentNode.querySelectorAll('li.open')) if (other !== li) open(other, false);
  if (on && !li._keep) { li._more.replaceChildren(); act.more(li._more, li._item, li); li._stamp = li._view.stamp; }
  li.classList.toggle('open', on); li._title.setAttribute('aria-expanded', String(on));
}
function drawRow(li, act) {
  const v = li._view;
  li.classList.toggle('dn', !!v.done);
  li._title.replaceChildren(v.title, v.sub ? h('small', {}, v.sub) : '');
  li._qty.textContent = v.qty || ''; li._tick.hidden = !v.tick; if (v.tick) li._tick.setAttribute('aria-label', v.tick);
  if (li.classList.contains('open') && li._stamp !== v.stamp && !li._keep && !li._more.contains(document.activeElement)) { li._more.replaceChildren(); act.more(li._more, li._item, li); li._stamp = v.stamp; }
}
export async function leave(li) {   // the gap closes before the list is redrawn
  if (!li?.isConnected) return;
  await anim(li, [{height: li.offsetHeight + 'px', opacity: 1}, {height: '0px', opacity: .3, marginTop: '0px', marginBottom: '0px'}], 220, 'cubic-bezier(.3,.7,.3,1)');
}
function wobble(li) { return anim(li._face, [{transform: 'none'}, {transform: 'translateX(14px)'}, {transform: 'translateX(-8px)'}, {transform: 'none'}], 380, 'ease-out'); }

/* A fold: a button that opens a part of the page in place. */
export function fold(button, box, change) {
  box.classList.add('fold');
  const set = on => { box.classList.toggle('open', on); button.setAttribute('aria-expanded', String(on)); };
  button.addEventListener('click', () => { const on = !box.classList.contains('open'); set(on); change?.(on); });
  set(false); return set;
}

/* ---------- Amount dial: − and +, or slide a finger along it, or type any words in the middle. ---------- */
const amount = text => { const m = String(text).trim().match(/^(\d{1,3})(?![\d./,-])\s*(.*)$/); return m ? [+m[1], m[2]] : String(text).trim() ? null : [1, '']; };
export function dial(value, change) {
  const less = h('button', {'aria-label': 'Less'}, '−'), plus = h('button', {'aria-label': 'More'}, '+');
  const box = h('input', {'aria-label': 'Amount', maxlength: '80', autocomplete: 'off', placeholder: '1'}); box.value = value;
  const el = h('div', {class: 'dial', role: 'group', 'aria-label': 'Amount'}, less, box, plus);
  const fit = () => { box.size = Math.max(2, Math.min(12, box.value.length)); const a = amount(box.value); less.disabled = !a || a[0] <= 1; plus.disabled = !a || a[0] >= 999; };
  const set = n => { const a = amount(box.value); if (!a) return; n = Math.max(1, Math.min(999, n)); box.value = n === 1 && !a[1] ? '' : (n + ' ' + a[1]).trim(); fit(); change(box.value); };
  const step = d => { const a = amount(box.value); if (a) set(a[0] + d); };
  let x = null, n0 = 1, moved = false;
  less.onclick = () => moved || step(-1); plus.onclick = () => moved || step(1);
  box.addEventListener('input', () => { fit(); change(box.value); });
  el.addEventListener('pointerdown', e => { const a = amount(box.value); if (!a || document.activeElement === box) return; x = e.clientX; n0 = a[0]; moved = false; });
  el.addEventListener('pointermove', e => {
    if (x === null) return; const k = Math.round((e.clientX - x) / 16);
    if (k && !moved) { moved = true; try { el.setPointerCapture(e.pointerId); } catch { /* gone */ } }
    if (moved) set(n0 + k);
  });
  for (const type of ['pointerup', 'pointercancel']) el.addEventListener(type, () => { x = null; setTimeout(() => { moved = false; }, 40); });
  fit(); return el;
}

/* ---------- Slide a finger across a tile to step through it. Arrow keys on its link do the same. ---------- */
export function slide(el, px, get, set, max) {
  let x = 0, y = 0, from = 0, on = false, moved = false;
  const go = n => { n = Math.max(0, Math.min(max(), n)); if (n !== get()) set(n); };
  el.addEventListener('pointerdown', e => { if (e.button || e.target.closest('button:not(.hit)') || e.clientX < EDGE && e.pointerType === 'touch') return; on = true; moved = false; x = e.clientX; y = e.clientY; from = get(); });
  el.addEventListener('pointermove', e => {
    if (!on) return; const d = e.clientX - x;
    if (!moved) { if (Math.abs(e.clientY - y) > 12 && Math.abs(e.clientY - y) > Math.abs(d)) { on = false; return; } if (Math.abs(d) < 8) return; moved = true; try { el.setPointerCapture(e.pointerId); } catch { /* gone */ } }
    go(from + Math.round(d / px));
  });
  for (const type of ['pointerup', 'pointercancel']) el.addEventListener(type, () => { on = false; if (moved) { el._slid = Date.now(); } });
  el.addEventListener('click', e => { if (Date.now() - (el._slid || 0) < 350) { e.preventDefault(); e.stopPropagation(); } }, true);
  el.addEventListener('dragstart', e => e.preventDefault());
  el.addEventListener('keydown', e => { const d = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (d) { e.preventDefault(); go(get() + d); } });
}

/* ---------- Time ruler and day chips. The big time is a real time field, so tapping it opens the phone's own picker. ---------- */
const TICK = 14;
export function when(start, change, {repeat = true} = {}) {
  const w = {...start, touched: false};
  const big = h('input', {type: 'time', class: 'big', 'aria-label': 'Time', required: true});
  const strip = h('div', {class: 'rs'}, Array.from({length: 96}, (_, i) => h('i', i % 4 ? {} : {class: 'h', 'data-h': (i / 4 % 12 || 12) + (i < 48 ? 'a' : 'p')})));
  const rule = h('div', {class: 'rule', role: 'slider', tabindex: '0', 'aria-label': 'Time, slide sideways', 'aria-valuemin': '0', 'aria-valuemax': '1435'}, strip);
  const days = h('div', {class: 'days', role: 'group', 'aria-label': 'Day'}, Array.from({length: 7}, (_, d) => h('button', {class: 'b', 'data-d': String(d), onclick: () => { w.day = d; own(); }}, d < 2 ? dayName(d) : dayName(d).slice(0, 3))));
  const pick = h('input', {type: 'date', 'aria-label': 'Another day'});
  const other = h('label', {class: 'b pickday'}, h('span', {}, 'Other day'), pick);
  days.append(other);
  const again = h('button', {class: 'bit', onclick: () => { w.repeat = {'': 'daily', daily: 'weekly', weekly: ''}[w.repeat]; own(); }});
  const el = h('div', {class: 'when'}, big, rule, days, repeat ? h('div', {class: 'bits'}, again) : null);
  let sliding = false;
  function own() { w.touched = true; paint(); change(w); }
  pick.addEventListener('change', () => { if (!pick.value) return; const [y, m, d] = pick.value.split('-'); w.day = Math.max(0, dayOf(new Date(y, m - 1, d))); own(); });
  big.addEventListener('input', () => { if (!big.value) return; const [a, b] = big.value.split(':'); w.min = a * 60 + +b; sliding = false; w.touched = true; paint(true, true); change(w); });
  for (const type of ['pointerdown', 'wheel']) strip.addEventListener(type, () => { sliding = true; }, {passive: true});
  strip.addEventListener('scroll', () => { if (!sliding) return; const v = Math.max(0, Math.min(95, Math.round(strip.scrollLeft / TICK - .5))) * 15; if (v !== w.min) { w.min = v; w.touched = true; paint(false); change(w); } }, {passive: true});
  rule.addEventListener('keydown', e => { const d = {ArrowLeft: -15, ArrowDown: -15, ArrowRight: 15, ArrowUp: 15, PageUp: 60, PageDown: -60}[e.key]; if (!d) return; e.preventDefault(); sliding = false; w.min = Math.max(0, Math.min(1425, w.min + d)); own(); });
  function paint(move = true, typing = false) {
    const [a, b] = [Math.floor(w.min / 60), w.min % 60].map(n => String(n).padStart(2, '0'));
    if (!typing) big.value = a + ':' + b;
    rule.setAttribute('aria-valuenow', w.min); rule.setAttribute('aria-valuetext', clock(w.min));
    for (const chip of days.querySelectorAll('[data-d]')) chip.setAttribute('aria-pressed', String(+chip.dataset.d === w.day));
    other.classList.toggle('on', w.day > 6); other.firstChild.textContent = w.day > 6 ? dayName(w.day) : 'Other day';
    again.textContent = {'': 'Just once', daily: 'Every day', weekly: 'Every week'}[w.repeat || ''];
    again.setAttribute('aria-label', again.textContent + ', tap to change');
    if (move && !sliding) requestAnimationFrame(() => { strip.scrollLeft = (w.min / 15 + .5) * TICK; });
  }
  paint();
  return {el, value: w, set(v) { Object.assign(w, v); sliding = false; paint(); }, show: () => paint()};
}

/* ---------- The phone keyboard. ----------
   An iPhone lays its keyboard over the page without resizing it, and inside a framed page nothing says so at all. So on a
   touch screen, a focused text field is taken to mean the bottom 45% of the screen is covered. If the browser does report
   the keyboard, the real size is used instead. Date and time fields open the
   phone's own picker beside the field, so they get the same room but the page is not moved under the picker. */
const FIELD = 'textarea,[contenteditable=true],input:not([type=checkbox],[type=radio],[type=range],[type=file],[type=color],[type=button],[type=submit],[type=date],[type=time],[type=datetime-local])';
const PICKER = 'input:is([type=date],[type=time],[type=datetime-local])';
const finger = matchMedia('(pointer: coarse)'), root = document.documentElement;
let wide = innerWidth, tall = innerHeight, leaving = 0;
const typingIn = () => { const e = document.activeElement; return finger.matches && e?.matches?.(FIELD + ',' + PICKER) && !e.readOnly && !e.disabled ? e : null; };
function visible() {
  if (innerWidth !== wide) { wide = innerWidth; tall = innerHeight; }
  tall = Math.max(tall, innerHeight);
  const vv = window.visualViewport, flat = vv && vv.scale < 1.05, seen = flat ? Math.min(innerHeight, vv.height) : innerHeight;
  const [short, long] = [screen.width, screen.height].sort((a, b) => a - b), upright = matchMedia('(orientation: portrait)').matches || innerHeight > innerWidth;
  const framed = parent !== window, tallest = framed && short < 500 ? Math.max(long, short * 2.17) : long;   // in a frame, some browsers give the frame's height as the screen's
  const guess = Math.max(200, innerHeight - (upright ? tallest * .45 : short * .55) + (framed ? 55 : 0));   // and the app around it keeps some of the bottom
  return {top: flat ? Math.max(0, vv.offsetTop) : 0, height: tall - seen > 120 ? seen : guess};
}
function room(on) {   // space under the page, so its last field can still be scrolled clear
  if (on) { root.classList.add('fl-room'); return; }
  if (typingIn() || !root.classList.contains('fl-room')) return;
  const spare = parseFloat(getComputedStyle(root).paddingBottom) || 0;
  if (scrollY + innerHeight <= root.scrollHeight - spare + 1) root.classList.remove('fl-room');   // never pulls the page from under a finger
}
/* Bring the field, its name and its main button above the keyboard together, moving only as far as needed. */
function reveal(el) {
  const v = visible(), sheet = el.closest('dialog[open]'), box = el.closest('.type'), at = x => x.getBoundingClientRect(), shown = x => x && x.offsetWidth;
  let low = v.top + v.height - 8, high = v.top + 8;
  if (sheet) { high = Math.max(high, at(sheet).top + 8); low = Math.min(low, at(sheet).bottom - 8); }
  else for (const t of document.querySelectorAll('.type')) if (t !== box && shown(t) && getComputedStyle(t).position === 'sticky') { const r = at(t); if (r.top < high + 60 && r.bottom > high) high = r.bottom + 14; }
  let a, z;
  if (box) { a = at(box).top; z = a + 12 + el.closest('form').offsetHeight + (box.querySelector('.fold')?.classList.contains('open') || box.classList.contains('open') ? box.querySelector('.fold>*').scrollHeight : 0); }
  else {
    const label = el.labels?.[0], form = el.closest('form'), go = form && [...form.querySelectorAll('button')].filter(b => b.type === 'submit' && shown(b)).pop();
    a = Math.min(at(el).top, shown(label) ? at(label).top : Infinity) - 4; z = Math.max(at(el).bottom, go ? at(go).bottom : 0) + 4;
    if (z - a > low - high) z = Math.min(at(el).bottom + 4, a + low - high);
  }
  const by = a < high ? a - high : z > low ? Math.min(z - low, a - high) : 0;
  if (Math.abs(by) > 1) (sheet || window).scrollBy({top: by, behavior: 'instant'});
}
function keyboard(move) {
  const el = typingIn(); if (!el) return;
  clearTimeout(leaving);
  const v = visible(), set = (k, n) => root.style.setProperty(k, Math.round(n) + 'px');
  set('--fl-view', v.height); set('--fl-top', v.top); set('--fl-kb', Math.max(0, innerHeight - v.top - v.height));
  root.classList.add('fl-typing'); room(true);
  if (move && !el.matches(PICKER)) reveal(el);
}
document.addEventListener('focusin', () => {
  if (!typingIn()) return;
  keyboard(true); const el = typingIn();
  if (!el.matches(PICKER)) for (const wait of [120, 480]) setTimeout(() => { if (typingIn() === el) reveal(el); }, wait);   // after a fold opens and after iOS has moved the page itself
});
document.addEventListener('focusout', () => { clearTimeout(leaving); leaving = setTimeout(() => {
  if (typingIn()) return; root.classList.remove('fl-typing'); root.style.setProperty('--fl-top', '0px'); room(false);
}, 500); });
addEventListener('scroll', () => { if (!root.classList.contains('fl-typing')) room(false); }, {passive: true});
window.visualViewport?.addEventListener('resize', () => keyboard(true));
window.visualViewport?.addEventListener('scroll', () => keyboard(false));
addEventListener('resize', () => keyboard(true));

document.addEventListener('input', e => { if (e.target.matches?.('.type form>input')) e.target.closest('.type').classList.toggle('has', !!e.target.value.trim()); });
addEventListener('pagehide', hideToast);
document.addEventListener('visibilitychange', () => { if (document.hidden) hideToast(); });
