import {h, icon, toast} from '../controls.js';
import {typeBox, round, saving} from '../parts.js';
import {houseLeaf} from '../drawings.js';
import {IDEAS, answer} from '../demo-chat.js';
import talkPage from './talk.js';

let talk = [];   // this visit only; nothing you type here is saved or sent
export default function (main, app) {
  if (app.brain) return talkPage(main, app);   // your own AI is connected
  const stays = app.store.shared ? 'Things you add to a list and reminders go to your home server. Nothing else you type leaves this page.' : 'Nothing you type leaves this page.';
  const {looks, has, handed} = app, name = looks.assistant(), you = looks.you(); let alive = true, busy = false;
  const top = h('header', {class: 'head chat-head'}, h('span', {class: 'badge small'}, houseLeaf()), h('div', {class: 'head-text'}, h('h1', {tabindex: '-1'}, 'Demo chat'), h('p', {class: 'fact'}, 'No AI is connected')), round('plus', 'Start over', () => { talk = []; draw(); box.field.focus(); }));
  const box = typeBox({label: 'Message ' + name, button: 'Send', glyph: 'up', max: 1000, submit: () => { const words = box.field.value.trim(); if (words) { box.clear(); ask(words); } }});
  const log = h('div', {class: 'talk', 'aria-live': 'polite'});
  main.append(top, box.el, log);
  const ideas = () => h('div', {class: 'bits ideas'}, IDEAS.map(text => h('button', {class: 'bit', onclick: () => ask(text)}, text)));
  async function ask(words) {
    if (busy) return; busy = true; let reply;
    try { reply = await answer(words, app); } catch (error) { reply = {text: error.message}; }
    busy = false; talk.unshift({words, reply}); talk = talk.slice(0, 50); if (!alive) return;
    draw(); scrollTo({top: 0}); if (reply.undo) toast('Saved', () => saving(reply.undo));
  }
  function draw() {
    if (!talk.length) { const big = houseLeaf(); big.classList.add('grow'); log.replaceChildren(h('div', {class: 'hello'}, big, h('p', {}, 'Hello' + (you ? ', ' + you : '')), ideas(), h('p', {class: 'lead'}, 'This is a demo with a few fixed answers from the sample data. ' + stays))); return; }
    log.replaceChildren(...talk.map(({words, reply}) => h('section', {}, h('p', {class: 'said'}, words), h('p', {class: 'reply'}, reply.text),
      reply.rows?.length ? h('ul', {class: 'slab'}, reply.rows.map(r => h('li', {}, h('div', {class: 'plain-row'}, h('span', {}, h('strong', {}, r.title), r.sub ? h('small', {}, r.sub) : null), r.side ? h('b', {}, r.side) : null)))) : null,
      reply.link && has(reply.link[0]) ? h('a', {class: 'b plain', href: '#' + reply.link[0]}, reply.link[1], icon('go')) : null, reply.ideas ? ideas() : null)));
  }
  draw(); if (handed?.ask) ask(handed.ask);
  return () => { alive = false; };
}
