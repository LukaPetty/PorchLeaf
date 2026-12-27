import {h, icon, toast, group} from '../controls.js';
import {head, choice, sheet} from '../parts.js';
import {houseLeaf} from '../drawings.js';
import {THEMES, COLORS, inkOn} from '../looks.js';
import {forget} from '../store.js';

export default function (main, {store, storage, looks, config, person, brain, signOut}) {
  const top = head('Settings'); let part = 'bar';
  const change = (fields, words) => {
    const before = {...looks.get()};
    try { looks.change(fields); draw(); if (words) toast(words, () => { try { looks.change(before); draw(); } catch { toast('That could not be saved.'); } }); }
    catch { toast('That could not be saved. This browser may be out of room.'); }
  };
  /* ---------- Colors ---------- */
  const name = h('b'), note = h('p', {role: 'status'}), any = h('input', {type: 'color', 'aria-label': 'Any color', onchange: () => change({[part]: any.value})});
  const anyBox = h('label', {class: 'dot any', title: 'Any color'}, icon('plus'), any);
  const dots = h('div', {class: 'dots', role: 'group', 'aria-label': 'Color'}, COLORS.map(([label, hex]) => { const b = h('button', {class: 'dot', 'data-hex': hex, 'aria-label': label, title: label, onclick: () => change({[part]: hex})}, icon('check')); b.style.setProperty('--dot', hex); b.style.setProperty('--dot-ink', inkOn(hex)); return b; }), anyBox);
  const parts = choice('What to color', [['bar', 'Bar'], ['logo', 'Logo']], part, v => { part = v; draw(); });
  const reset = h('button', {class: 'b', onclick: () => change({bar: null, logo: null}, 'Colors back to normal')}, 'Reset');
  /* ---------- Themes ---------- */
  const mode = choice('Look', [['auto', 'Auto', 'By device'], ['dark', 'Dark'], ['light', 'Light']], '', v => change({mode: v}));
  const cards = dark => h('div', {class: 'themes', role: 'group', 'aria-label': dark ? 'Dark themes' : 'Light themes'}, Object.entries(THEMES).filter(([, t]) => !!t.dark === dark).map(([id, t]) =>
    h('button', {class: 'theme', 'data-id': id, onclick: () => change({[dark ? 'dark' : 'light']: id, mode: looks.get().mode === 'auto' ? 'auto' : dark ? 'dark' : 'light'})}, h('span', {class: 'art', 'data-theme': id}, h('i'), h('u', {}, h('s'))), h('strong', {}, t.name), h('small', {}, t.note))));
  const dark = cards(true), light = cards(false);
  const corners = choice('Corners', [['rounded', 'Rounded'], ['sharp', 'Sharp']], '', v => change({corners: v}));
  /* ---------- Names ---------- */
  const field = (key, label, from) => { const input = h('input', {class: 'line', type: 'text', maxlength: '40', autocomplete: 'off', enterkeyhint: 'done', placeholder: config[from] || ''}); input.value = looks.get()[key] || ''; input.addEventListener('change', () => { if (input.value.trim() !== looks.get()[key]) change({[key]: input.value}, 'Saved'); input.value = looks.get()[key]; document.title = 'Settings · ' + looks.assistant(); }); input.addEventListener('keydown', e => { if (e.key === 'Enter') input.blur(); }); return {input, key, el: h('label', {}, h('span', {}, label), input)}; };
  const fields = [field('yourName', 'Your name', 'yourName'), field('assistantName', 'Assistant’s name', 'assistantName')];
  /* ---------- Start over ---------- */
  function startOver() {
    const go = (all, words) => { forget(storage, all); store.reload().then(() => { looks.reload(); draw(); toast(words); }); ask.close(); };
    const ask = sheet('Start over?', h('p', {class: 'lead'}, person ? 'Alerts you have read and the sample mode start fresh on this device. Shared lists and reminders stay as they are.' : 'Your lists, reminders and alerts in this browser are replaced by the sample data. This can’t be undone.'), h('div', {class: 'row'}, h('button', {class: 'b danger', onclick: () => go(false, person ? 'Alerts and mode start fresh' : 'Sample data is back')}, person ? 'Alerts and mode' : 'Replace my data'), h('button', {class: 'b danger', onclick: () => go(true, 'Everything is back to the start')}, person ? 'Those and my looks' : 'Data and looks')));
  }
  const over = words => h('h2', {class: 'over'}, words);
  const account = person ? [over('People'), h('section', {class: 'card'}, h('p', {}, 'You are signed in as ' + person.name + '.'), h('div', {class: 'row start'}, h('a', {class: 'b', href: '#people'}, icon('person'), 'People and devices'), h('button', {class: 'b', onclick: signOut}, 'Sign out')))] : [];
  main.append(top.el, ...account, over('Colors'), h('section', {class: 'colors'}, h('div', {class: 'show', 'aria-hidden': 'true'}, houseLeaf(), name), parts, dots, h('div', {class: 'row'}, note, reset)),
    over('Look'), mode, h('h3', {}, 'Dark themes'), dark, h('h3', {}, 'Light themes'), light, over('Corners'), corners,
    over('Names'), h('section', {class: 'card names'}, fields.map(f => f.el)),
    over('Your data'), h('section', {class: 'card'}, h('p', {}, person ? 'Lists and reminders are on your home server and shared with everyone who can sign in. ' + (brain ? 'Your chats with the AI are there too, and only you see them here. ' : '') + (storage.keeps ? 'Looks, names, alerts you have read and the sample mode stay on this device.' : 'This browser doesn’t allow saving, so your looks last until you close the page.') : storage.keeps ? 'Lists, reminders and looks are saved in this browser only. Clearing the browser’s data removes them.' : 'This browser doesn’t allow saving, so your changes last until you close the page.'), h('button', {class: 'b', onclick: startOver}, 'Start over')));
  group(parts); group(mode); group(corners);
  function draw() {
    const now = looks.get(); top.say(storage.keeps ? 'Saved ' + (person ? 'on this device' : 'in this browser') : 'Not saved'); name.textContent = looks.assistant();
    parts.show(part); mode.show(now.mode); corners.show(now.corners); let known = '';
    for (const dot of dots.querySelectorAll('button')) { const on = now[part] ? dot.dataset.hex === now[part] : part === 'bar' && dot.dataset.hex === '#ffc4d9'; dot.setAttribute('aria-pressed', String(on)); if (on) known = dot.title; }
    anyBox.classList.toggle('on', !!now[part] && !known); any.value = now[part] || '#ffc4d9';
    note.textContent = known || (now[part] ? now[part] : 'Same as the text'); reset.disabled = !now.bar && !now.logo;
    for (const card of main.querySelectorAll('.theme')) card.setAttribute('aria-pressed', String(card.dataset.id === (THEMES[card.dataset.id].dark ? now.dark : now.light)));
    for (const f of fields) if (document.activeElement !== f.input) f.input.value = now[f.key];
  }
  draw(); return store.watch(draw);
}
