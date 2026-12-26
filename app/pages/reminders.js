import {h, icon, toast, slab, leave, pause, fold, when as ruler} from '../controls.js';
import {readWhen, startAt, dateOf, dayOf, dayName, clock, today} from '../read.js';
import {head, typeBox, saving, empty, when, clash, keepInUse} from '../parts.js';

const REPEAT = {daily: ', every day', weekly: ', every week'};
export default function (main, {store}) {
  const top = head('Reminders'); let picker = null, own = false;
  const box = typeBox({label: 'New reminder', hint: 'Call Alex tomorrow at 5pm', button: 'Add reminder', max: 300, submit: add, input: understood});
  const chip = h('span', {class: 'bit h'}), note = h('p', {class: 'fine', role: 'status'}), place = h('div');
  box.inside.append(h('div', {class: 'bits'}, chip), note, place);
  const value = () => { const read = readWhen(box.field.value); return {title: read.title, note: read.note, ...(own ? picker.value : startAt(read))}; };
  function understood() {
    const words = box.field.value.trim(); box.open(!!words); if (!words) { own = false; return; }
    if (!picker) { picker = ruler(startAt(readWhen(words)), () => { own = true; say(); }); place.append(picker.el); }
    if (!own) picker.set({...startAt(readWhen(words)), touched: false}); say();
  }
  function say() { const v = value(), at = dateOf(v); chip.textContent = (v.title || 'What should it say?') + ' · ' + dayName(v.day) + ', ' + clock(v.min) + (REPEAT[v.repeat] || ''); note.textContent = v.note || (at < today() ? 'That time has already passed. Pick another one.' : ''); }
  async function add() {
    if (!box.field.value.trim()) { box.field.focus(); return; }
    const v = value(), at = dateOf(v); if (!v.title) { toast('What should it remind you of?'); return; }
    if (at < today()) { toast('That time has already passed.'); return; }
    try { const {undo} = await store.reminders.add({title: v.title, at: at.getTime(), repeat: v.repeat}); own = false; box.clear(); toast(v.title + ' · ' + when(at), () => saving(undo)); }
    catch (error) { toast(error.message); }
  }

  async function move(li, work, words) { if (li.classList.contains('busy')) return false; li.classList.add('busy'); try { if (!li._item.repeat) await leave(li); return await saving(work, words); } finally { li.classList.remove('busy', 'dn'); draw(); } }
  const finish = async (li, swiped) => {
    const r = li._item; if (!swiped) { li.classList.toggle('dn', !r.done); await pause(330); }
    return move(li, () => r.done ? store.reminders.reopen(r.id, r.stamp) : store.reminders.finish(r.id, r.stamp), r.done ? r.title + ' is back' : r.repeat ? r.title + ' done. It comes back ' + (r.repeat === 'daily' ? 'every day' : 'every week') : r.title + ' done');
  };
  const remove = li => { const {id, stamp} = li._item; return move(li, () => store.reminders.remove(id, stamp), li._item.title + ' removed'); };
  function details(more, r, li) {
    if (r.done) { more.append(h('button', {class: 'b', onclick: () => remove(li)}, icon('trash'), 'Remove')); return; }
    const at = new Date(r.at), title = h('input', {class: 'line', type: 'text', 'aria-label': 'Reminder', maxlength: '200', autocomplete: 'off', enterkeyhint: 'done', value: r.title}), status = h('p', {class: 'fine', role: 'status'}), touch = () => { status.textContent = ''; if (store.shared) li._keep = true; };
    let seen = r.stamp; title.addEventListener('input', touch);
    const pick = ruler({min: at.getHours() * 60 + at.getMinutes(), day: dayOf(at), repeat: r.repeat}, touch);
    const useTheirs = () => { li._keep = false; li._stamp = null; li._title.focus(); draw(); };
    const save = h('button', {class: 'b c', onclick: () => keep()}, 'Save');
    async function keep() {
      if (!title.value.trim()) { status.textContent = 'Give it a name to save it.'; return; }
      const next = pick.value.touched ? dateOf(pick.value) : at; if (pick.value.touched && next < today()) { status.textContent = 'That time has already passed. Pick another one.'; return; }
      const fields = {title: title.value, at: next.getTime(), repeat: pick.value.repeat};
      if (!store.shared) { if (await saving(() => store.reminders.edit(r.id, fields), 'Saved')) li._title.focus(); return; }
      try { const undo = await store.reminders.edit(r.id, fields, seen); toast('Saved', () => saving(undo)); useTheirs(); }
      catch (error) {
        if (!['changed', 'gone'].includes(error.code)) { status.textContent = error.message; return; }
        clash(status, {now: store.reminders.get(r.id), words: n => n.title + ', ' + when(n.at) + (REPEAT[n.repeat] || '') + (n.done ? ' (done)' : ''), theirs: useTheirs, mine: async () => {
          const now = store.reminders.get(r.id);
          if (!now) { if (await saving(() => store.reminders.add(fields), 'Added again')) useTheirs(); return; }
          if (now.done) try { await store.reminders.reopen(r.id, now.stamp); } catch (error) { toast(error.message); return; }
          seen = store.reminders.get(r.id)?.stamp; keep();
        }});
      }
    }
    more.append(title, pick.el, save, h('button', {class: 'b', onclick: () => remove(li)}, icon('trash'), 'Remove'), status); pick.show();
  }
  const act = {more: details, tick: li => finish(li)};
  const view = r => ({id: r.id, title: r.title, sub: (!r.done && r.at < today() ? 'Due since ' : '') + when(r.at) + (REPEAT[r.repeat] || ''), done: r.done, stamp: String(r.stamp), tick: (r.done ? 'Put back ' : 'Finish ') + r.title,
    right: {icon: r.done ? 'undo' : 'check', label: r.done ? 'Put back' : 'Done', run: li => finish(li, true)}, left: {icon: 'trash', label: 'Remove', run: remove}});

  const waiting = h('ul', {class: 'slab', 'aria-label': 'Coming up'}), done = h('ul', {class: 'slab', 'aria-label': 'Done'}), none = h('div'), doneButton = h('button', {class: 'b plain'}), doneBox = h('div', {}, h('div', {}, done));
  fold(doneButton, doneBox);
  main.append(top.el, box.el, waiting, none, doneButton, doneBox, h('p', {class: 'lead'}, 'This starter shows reminders on this page and under the bell. It doesn’t send anything to your phone.'));
  function draw() {
    const rows = store.reminders.waiting(), old = store.reminders.done();
    slab(waiting, store.shared ? keepInUse(waiting, [...rows]) : rows, view, act); slab(done, old, view, act);
    top.say(!rows.length ? 'Nothing coming up' : rows[0].at < today() ? 'Due now: ' + rows[0].title : 'Next ' + when(rows[0].at).replace(/^T/, 't'));
    if (rows.length) none.replaceChildren(); else if (!none.firstChild) none.append(empty('No reminders'));
    doneButton.hidden = doneBox.hidden = !old.length; doneButton.textContent = old.length + ' done';
  }
  if (store.shared) waiting.addEventListener('focusout', () => setTimeout(() => { if (waiting.isConnected) draw(); }, 1000));
  draw(); const stop = store.watch(draw), timer = setInterval(draw, 30000);
  return () => { stop(); clearInterval(timer); };
}
