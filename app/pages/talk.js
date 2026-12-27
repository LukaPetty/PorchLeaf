/* The Chat page with your own AI. chat.js follows the answer; words.js draws it without ever trusting it. */
import {h, icon, toast} from '../controls.js';
import {typeBox, round, sheet, sure, when, count, saving} from '../parts.js';
import {houseLeaf} from '../drawings.js';
import {drawWords} from '../words.js';

const MOST = 8000;
export default function (main, app) {
  const {looks, brain, handed} = app, name = looks.assistant(), you = looks.you(); let alive = true, drawn = null, sections = new Map(), was = false;
  const fact = h('p', {class: 'fact'}), status = h('p', {class: 'hush', role: 'status'});
  const top = h('header', {class: 'head chat-head'}, h('span', {class: 'badge small'}, houseLeaf()), h('div', {class: 'head-text'}, h('h1', {tabindex: '-1'}, 'Chat'), fact), round('later', 'Your chats', chats), round('plus', 'New chat', () => { brain.fresh(); box.field.focus(); }));
  const box = typeBox({label: 'Message ' + name, button: 'Send', glyph: 'up', max: MOST, lines: true, submit: () => send(box.field.value.trim())});
  const note = h('p', {class: 'note', role: 'alert', hidden: true}), log = h('div', {class: 'talk'});
  main.append(top, box.el, note, status, log);

  async function send(text) {
    if (!text) return box.field.focus(); const now = brain.get(); if (now.sending) return;
    if (now.going) return toast('Wait for the answer, or stop it first.');
    try { await brain.send(text); if (alive && box.field.value.trim() === text) box.clear(); if (alive) scrollTo({top: 0}); }
    catch (error) { if (alive && !box.field.value) box.set(text); toast(error.message); }   // what you typed stays
  }
  /* One question with its answer. The newest is at the top, right under the box, where a phone's keyboard can't hide it. */
  function section(question) {
    const said = h('p', {class: 'said'}, question?.text || ''), reply = h('div', {class: 'reply words'}), state = h('p', {class: 'fine'}), left = h('p', {class: 'fine'}), row = h('div', {class: 'row start'}), el = h('section', {}, question ? said : null, left, reply, state, row);
    return {el, draw(answer, now, last) {
      if (reply._text !== answer?.text) { reply._text = answer?.text; drawWords(reply, answer?.text || ''); }
      const going = answer?.state === 'going', key = [answer?.id, answer?.state, last, now.sending].join();
      state.textContent = !answer ? '' : going ? (answer.thinking ? 'Thinking…' : answer.text ? 'Writing…' : 'Waiting for the AI…') : answer.note || '';
      left.textContent = answer?.left_out ? 'This chat is long. The AI no longer gets the oldest ' + count(answer.left_out, 'message') + '.' : '';
      if (row._key === key) return; row._key = key;
      row.replaceChildren(...(going ? [h('button', {class: 'b', onclick: () => saving(() => brain.stop())}, 'Stop')] : last && answer && answer.state !== 'done' ? [h('button', {class: 'b', disabled: now.sending, onclick: () => saving(() => brain.again())}, 'Try again')] : []));
    }};
  }
  function draw() {
    const now = brain.get(), pairs = []; fact.textContent = (now.cloud ? 'Cloud model' + (now.title ? ' · ' : '') : now.title ? '' : 'Your own AI') + now.title; box.send.disabled = now.sending;
    const words = now.gone ? 'This chat was deleted on another device.' : now.lost ? now.lost + ' This is what it last said.' : ''; note.hidden = !words; if (note.textContent !== words) note.textContent = words;
    if (was && !now.going && now.id === drawn) status.textContent = 'The answer has ended.'; if (now.going && !was) status.textContent = 'The AI is answering.'; was = now.going;
    for (const m of now.messages) if (m.who === 'you' || !pairs.length || pairs.at(-1).answer) pairs.push(m.who === 'you' ? {question: m} : {answer: m}); else pairs.at(-1).answer = m;
    if (now.id !== drawn) { sections = new Map(); drawn = now.id; log.replaceChildren(); }
    if (!pairs.length) { if (!log.querySelector('.hello')) log.replaceChildren(hello()); log.querySelector('.cloud').hidden = !now.cloud; return; }
    const wanted = pairs.map((pair, i) => { const key = (pair.question || pair.answer).id; if (!sections.has(key)) sections.set(key, section(pair.question)); const one = sections.get(key); one.draw(pair.answer, now, i === pairs.length - 1); return one.el; }).reverse();
    if (wanted.length !== log.children.length || wanted.some((el, i) => log.children[i] !== el)) log.replaceChildren(...wanted);
  }
  function hello() {
    const big = houseLeaf(); big.classList.add('grow');
    return h('div', {class: 'hello'}, big, h('p', {}, 'Hello' + (you ? ', ' + you : '')), h('p', {class: 'lead cloud', hidden: true}, 'This looks like a cloud model, so what you type may leave your home.'),
      h('p', {class: 'lead'}, 'Ask your AI anything. It can be wrong, so check what matters. It doesn’t see your lists, reminders, calendar or cameras, and it can’t change anything.'),
      h('p', {class: 'lead'}, 'Only you see your chats here. They are kept on the home server, where the person who runs it could read the file.'));
  }
  async function chats() {
    const rows = h('div', {class: 'results'}), all = h('div', {class: 'row start'}), el = sheet('Your chats', rows, all);
    const fill = async () => {
      let list; try { list = await brain.list(); } catch (error) { rows.replaceChildren(h('p', {class: 'lead'}, error.message)); return; }
      const here = brain.get().id;
      rows.replaceChildren(...(list.length ? list.map(c => h('div', {class: 'result person'}, h('button', {class: 'opens', 'aria-current': c.id === here ? 'true' : null, onclick: async () => { if (await saving(() => brain.open(c.id).then(() => null))) el.close(); }}, h('strong', {}, c.title), h('small', {}, c.going ? 'Being answered' : when(c.changed))), sure('Delete', 'Really?', '', () => saving(() => brain.remove(c.id).then(fill).then(() => null))))) : [h('p', {class: 'lead'}, 'No chats yet.')]));
      all.replaceChildren(...(list.length > 1 ? [sure('Delete all', 'Delete all ' + list.length + ' for good?', 'danger', () => saving(() => brain.clear().then(fill).then(() => null), 'Your chats are deleted'))] : []));
    };
    rows.append(h('p', {class: 'lead'}, 'Looking…')); await fill();
  }
  const stop = brain.watch(draw); draw();
  if (handed?.ask) { brain.fresh(); send(handed.ask); }   // from the box on Home: a new chat
  brain.start().catch(error => { if (alive) { note.hidden = false; note.textContent = error.message; } });
  return () => { alive = false; stop(); };
}
