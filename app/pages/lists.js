import {h, icon, toast, slab, open as openRow, leave, pause, fold, dial, group} from '../controls.js';
import {cap, readItem, readItems} from '../read.js';
import {head, typeBox, saving, empty, clash, keepInUse} from '../parts.js';

let current = '';   // the list you had open stays open when you come back
export default function (main, {store, names}) {
  if (!names.some(l => l.id === current)) current = names[0].id;
  const top = head('Lists'), plain = new Set(); let joinAnd = false;

  /* ---------- The text box: finds as you type, and shows what it understood before you add it ---------- */
  const bits = h('div', {class: 'bits', role: 'group', 'aria-label': 'What will be added'});
  const box = typeBox({label: 'Add or find', button: 'Add', submit: add, input: () => { understood(); draw(); }});
  box.inside.append(bits);
  const typed = () => readItems(box.field.value, joinAnd).map((item, i) => plain.has(i + item.raw) ? {...item, title: cap(item.raw), quantity: ''} : item);
  const again = () => { understood(); draw(); };
  function understood() {
    const words = box.field.value, has = !!words.trim(); box.open(has);
    if (!has) { joinAnd = false; plain.clear(); return; }
    const chips = typed().map((item, i) => {
      const parts = [item.title, item.quantity ? h('b', {}, item.quantity) : null], key = i + item.raw;
      return readItem(item.raw).quantity ? h('button', {class: 'bit', 'aria-label': item.title + (item.quantity ? ', ' + item.quantity : '') + '. Tap to ' + (item.quantity ? 'keep it as typed' : 'read the amount'), onclick: () => { if (!plain.delete(key)) plain.add(key); again(); }}, parts) : h('span', {class: 'bit'}, parts);
    });
    if (/\s+and\s+/i.test(words) && readItems(words, false).length > readItems(words, true).length) chips.push(h('button', {class: 'bit', onclick: () => { joinAnd = !joinAnd; plain.clear(); again(); }}, joinAnd ? 'Split at “and”' : 'Keep “and” together'));
    bits.replaceChildren(...chips);
  }
  async function add() {
    const items = typed(), list = current; if (!items.length || box.send.disabled) { box.field.focus(); return; }
    if (items.some(item => item.title.length > 200)) { toast('That is too long for one thing. Use commas to split it.'); return; }
    box.send.disabled = true;
    try {
      const {added, already, undo} = await store.lists.add(list, items);
      const words = [added.length > 1 ? added.length + ' things added' : added.length ? added[0].title + ' added' : '', already.length ? (already.length > 1 ? already.length + ' were' : already[0] + ' was') + ' already there' : ''].filter(Boolean).join('. ');
      plain.clear(); joinAnd = false; box.clear(); draw();
      toast(words, added.length ? () => saving(undo) : null);
    } catch (error) { toast(error.message); }
    finally { box.send.disabled = false; }
  }

  /* ---------- Rows ---------- */
  const pending = new Map();   // edits typed into an open row, saved a moment later
  const flush = li => { const p = pending.get(li); if (!p) return Promise.resolve(true); clearTimeout(p.timer); pending.delete(li); return p.save(); };
  async function move(li, work, words) {
    if (li.classList.contains('busy')) return false;
    li.classList.add('busy');
    try { if (await flush(li) === false || li._keep) { if (store.shared) toast('Open it first. It has a change that isn’t saved yet.'); return false; } const seen = li._item.stamp; await leave(li); return await saving(() => work(seen), words); }
    finally { li.classList.remove('busy'); draw(); }
  }
  const finish = async (li, swiped) => {
    const {id, title, done} = li._item, list = current;
    if (!swiped) { li.classList.toggle('dn', !done); await pause(330); }
    return move(li, seen => store.lists.finish(list, id, !done, seen), title + (done ? ' is back on the list' : ' done'));
  };
  const remove = li => { const list = current; return move(li, seen => store.lists.trash(list, li._item.id, true, seen), li._item.title + ' moved to Trash'); };
  const restore = li => { const list = current; return move(li, seen => store.lists.trash(list, li._item.id, false, seen), li._item.title + ' is back'); };
  function details(more, item, li) {
    if (item.deleted) { more.append(h('button', {class: 'b c', onclick: () => restore(li)}, icon('undo'), 'Put back')); return; }
    const list = current, draft = {title: item.title, quantity: item.quantity, notes: item.notes}, status = h('p', {class: 'fine', role: 'status'});
    let seen = item.stamp, turn = 0, queue = Promise.resolve();
    const save = () => queue = queue.then(async () => {
      if (!draft.title.trim()) { status.textContent = 'Give it a name to save it.'; return false; }
      const mine = turn;
      try { await store.lists.edit(list, item.id, draft, seen); seen = store.lists.get(list, item.id)?.stamp; status.textContent = 'Saved'; if (mine === turn) li._keep = false; return true; }
      catch (error) {
        if (store.shared && ['changed', 'gone'].includes(error.code)) clash(status, {now: store.lists.get(list, item.id), words: i => [i.title, i.quantity, i.notes].filter(Boolean).join(', ') + (i.deleted ? ' (in Trash)' : i.done ? ' (done)' : ''), mine: keepMine, theirs: useTheirs});
        else status.textContent = error.message;
        if (!status.isConnected || !li.classList.contains('open')) toast(error.message); return false;
      }
    });
    const useTheirs = () => { li._keep = false; li._stamp = null; li._title.focus(); draw(); };
    const keepMine = async () => {
      const now = store.lists.get(list, item.id);
      if (!now) { if (await saving(() => store.lists.add(list, [draft]), 'Added again')) useTheirs(); return; }
      if (now.done || now.deleted) try { if (now.deleted) await store.lists.trash(list, item.id, false, now.stamp); if (now.done) await store.lists.finish(list, item.id, false, store.lists.get(list, item.id)?.stamp); } catch (error) { toast(error.message); return save(); }
      seen = store.lists.get(list, item.id)?.stamp; if (await save()) draw();
    };
    const touch = () => { turn++; if (store.shared) li._keep = true; clearTimeout(pending.get(li)?.timer); status.textContent = ''; pending.set(li, {save, timer: setTimeout(() => flush(li), 700)}); };
    const line = (key, label, max) => { const input = h('input', {class: 'line', type: 'text', 'aria-label': label, placeholder: label, maxlength: String(max), autocomplete: 'off', enterkeyhint: 'done', value: draft[key]}); input.addEventListener('input', () => { draft[key] = input.value; touch(); }); input.addEventListener('change', () => flush(li)); input.addEventListener('keydown', e => { if (e.key === 'Enter') input.blur(); }); return input; };
    more.append(dial(item.quantity, value => { draft.quantity = value; touch(); }), h('button', {class: 'b', onclick: () => remove(li)}, icon('trash'), 'Remove'), line('title', 'Item name', 200), line('notes', 'Add a note', 500), status);
  }
  const act = {more: details, tick: li => finish(li)};
  const view = item => { const back = item.done || item.deleted; return {id: item.id, title: item.title, sub: item.notes, qty: item.quantity, done: item.done && !item.deleted, stamp: String(item.stamp),
    tick: item.deleted ? '' : (item.done ? 'Put back ' : 'Finish ') + item.title,
    right: {icon: back ? 'undo' : 'check', label: back ? 'Put back' : 'Done', run: li => item.deleted ? restore(li) : finish(li, true)},
    left: item.deleted ? null : {icon: 'trash', label: 'Remove', run: remove}}; };

  /* ---------- The page ---------- */
  const tabs = h('div', {class: 'tabs', role: 'group', 'aria-label': 'Lists'}, names.map(l => h('button', {'data-list': l.id, onclick: () => {
    if (current === l.id) return; for (const li of [...pending.keys()]) flush(li);
    current = l.id; for (const ul of [todo, done, trash]) { ul.replaceChildren(); delete ul.dataset.drawn; } draw();
  }}, l.name)));
  const [todo, done, trash] = ['To do', 'Done', 'Trash'].map(name => h('ul', {class: 'slab', 'aria-label': name}));
  const none = h('div'), doneButton = h('button', {class: 'b plain'}), trashButton = h('button', {class: 'b plain'});
  const clear = h('button', {class: 'b', onclick: async () => { if (clear.dataset.sure) { delete clear.dataset.sure; await saving(() => store.lists.emptyTrash(current), 'Trash emptied'); } else { clear.dataset.sure = '1'; clear.textContent = 'Delete these for good?'; } }});
  const doneBox = h('div', {}, h('div', {}, done)), trashBox = h('div', {}, h('div', {}, trash, clear));
  fold(doneButton, doneBox); fold(trashButton, trashBox, () => { delete clear.dataset.sure; draw(); });
  main.append(top.el, box.el, h('div', {class: 'tabs-row'}, tabs, h('a', {class: 'b plain', href: '#reminders'}, icon('bell'), 'Reminders')), todo, none, doneButton, doneBox, trashButton, trashBox);
  group(tabs);

  function draw() {
    const words = box.field.value.split(/[,\n;]+/).pop().trim(), term = words.length < 2 ? '' : readItem(words).title.toLowerCase();
    const hits = rows => { const found = term ? rows.filter(i => (i.title + ' ' + i.notes).toLowerCase().includes(term)) : []; return found.length ? found : rows; };
    const rows = {todo: store.lists.items(current), done: store.lists.items(current, 'done'), trash: store.lists.items(current, 'trash')};
    slab(todo, store.shared ? keepInUse(todo, [...hits(rows.todo)]) : hits(rows.todo), view, act); slab(done, store.shared ? keepInUse(done, [...hits(rows.done)]) : hits(rows.done), view, act); slab(trash, rows.trash, view, act);
    for (const b of tabs.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.list === current));
    top.say(rows.todo.length ? rows.todo.length + ' to do' : 'All done');
    if (rows.todo.length) none.replaceChildren(); else if (!none.firstChild) none.append(empty('Nothing on this list'));
    doneButton.hidden = doneBox.hidden = !rows.done.length; doneButton.textContent = rows.done.length + ' done';
    trashButton.hidden = trashBox.hidden = !rows.trash.length; trashButton.textContent = rows.trash.length + ' in Trash';
    if (!clear.dataset.sure) clear.textContent = 'Empty Trash';
  }
  if (store.shared) for (const ul of [todo, done]) ul.addEventListener('focusout', () => setTimeout(() => { if (ul.isConnected) draw(); }, 1000));   // a row that was only kept for typing can go now
  draw(); const stop = store.watch(draw);
  return () => { stop(); for (const li of [...pending.keys()]) flush(li); };
}
