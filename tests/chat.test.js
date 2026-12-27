import {test} from 'node:test';
import assert from 'node:assert/strict';
import {blocks, pieces, drawWords} from '../app/words.js';
import {createChat} from '../app/chat.js';

const settle = (time = 5) => new Promise(done => setTimeout(done, time)), kinds = words => blocks(words).map(b => b.kind);
globalThis.document = {hidden: false, addEventListener(_, fn) { this.back = fn; }, removeEventListener() { this.back = null; }};

test('paragraphs, headings, lines and quotes', () => {
  assert.deepEqual(blocks('One\ntwo\n\nThree'), [{kind: 'text', text: 'One\ntwo'}, {kind: 'text', text: 'Three'}]);
  assert.deepEqual(blocks('## Title ##\ntext\n---\n> said\n> so'), [{kind: 'heading', text: 'Title'}, {kind: 'text', text: 'text'}, {kind: 'line', text: ''}, {kind: 'quote', text: 'said\nso'}]);
  assert.deepEqual(kinds('#tag\n5 > 3\n**bold** start'), ['text']); assert.deepEqual(blocks(''), []);
});
test('lists', () => {
  const [list, after] = blocks('- one\n- two\n  - deeper\n\n1. first\n   more of it\n2) second\n\nAfter');
  assert.deepEqual(list.items, [{mark: '•', depth: 0, text: 'one'}, {mark: '•', depth: 0, text: 'two'}, {mark: '•', depth: 1, text: 'deeper'}, {mark: '1.', depth: 0, text: 'first\nmore of it'}, {mark: '2.', depth: 0, text: 'second'}]); assert.equal(after.text, 'After');
  assert.deepEqual(kinds('-5 degrees\n2026. was\n3.14 is pi'), ['text', 'list']);
});
test('code keeps every space, also while it is still being written', () => {
  assert.equal(blocks('```js\nif (a) {\n\n  b;\n}\n```\nDone')[0].text, 'if (a) {\n\n  b;\n}'); assert.equal(blocks('```js\nif (a) {\n\n  b;\n}\n```\nDone')[1].text, 'Done');
  assert.equal(blocks('```\nhalf')[0].text, 'half'); assert.equal(blocks('````\n```\n````')[0].text, '```'); assert.equal(blocks('~~~\n# no title\n~~~')[0].text, '# no title'); assert.equal(blocks('| a | b |\n|---|---|')[0].kind, 'table');
});
test('bold and code inside a line', () => {
  assert.deepEqual(pieces('a **b** `c**` d'), [['', 'a '], ['strong', 'b'], ['', ' '], ['code', 'c**'], ['', ' d']]);
  for (const words of ['2 ** 3 ** 4', '**open', '`open', '****', '``', '<b>no</b>', '[a link](https://example.com)', '![a picture](https://example.com/x.png)']) assert.deepEqual(pieces(words).map(p => p[1]).join(''), words), assert.ok(pieces(words).every(p => !p[0]), words);
});
test('no answer can make it slow', () => {
  for (const words of ['`'.repeat(60000), '**a'.repeat(20000), '** '.repeat(20000), ('- ' + 'x'.repeat(10) + '\n').repeat(5000), '#'.repeat(60000), ' '.repeat(60000) + 'x', '- '.repeat(30000), '* * '.repeat(15000) + 'x', '> '.repeat(30000), '|'.repeat(60000), '\t'.repeat(60000), '# a' + ' #'.repeat(900) + 'x', '`a'.repeat(30000) + '**']) {
    const from = performance.now(); for (const b of blocks(words)) for (const t of b.items ? b.items.map(i => i.text) : [b.text]) pieces(t); assert.ok(performance.now() - from < 400, words.slice(0, 9) + ' ' + (performance.now() - from));
  }
});

/* A stand-in for the home server with one chat. */
function server() {
  const s = {asked: [], all: [], chats: [], fail: null, cloud: false};
  const view = (id, since = 0, size = 0) => ({id, title: 'Tea', ids: s.all.map(m => m.id), messages: s.all.filter(m => m.id >= since).map(m => { const letters = [...m.text], at = m.id === since ? Math.min(size, letters.length) : 0; return {...m, text: letters.slice(at).join(''), from: at}; })});
  const call = (name, work) => async (...a) => { s.asked.push([name, ...a]); const fail = s.fail?.(name, ...a); if (fail) throw Object.assign(new Error(fail), {code: fail}); return structuredClone(await work(...a)); };
  s.chat = createChat({list: call('list', () => ({chats: s.chats, cloud: s.cloud})), see: call('see', view), newOp: () => 'op' + s.asked.length, now: () => 10000000,
    ask: call('ask', ({text}) => { const n = s.all.length; s.all.push({id: n + 1, who: 'you', text, state: '', left_out: 0}, {id: n + 2, who: 'ai', text: '', state: 'going', left_out: 0}); return view('a'); }),
    again: call('again', () => { Object.assign(s.all.at(-1), {id: s.all.at(-1).id + 1, text: '', state: 'going'}); return view('a'); }), stop: call('stop', () => { s.all.at(-1).state = 'stopped'; return view('a'); }), remove: call('remove', () => ({})), clear: call('clear', () => ({}))});
  s.end = s.chat.watch(() => {}); return s;
}
test('it follows an answer until the end, and gets only what is new', async t => {
  const s = server(); t.after(s.end); await s.chat.send('Hi'); const last = s.all.at(-1); assert.equal(s.chat.get().going, true);
  last.text = 'One 🙂'; document.back(); await settle(); assert.equal(s.chat.get().messages.at(-1).text, 'One 🙂'); last.text += ' two'; last.state = 'done'; document.back(); await settle();
  assert.deepEqual(s.asked.at(-1), ['see', 'a', 2, 5]); assert.equal(s.chat.get().messages.at(-1).text, 'One 🙂 two'); assert.equal(s.chat.get().going, false); assert.equal(s.chat.get().messages.length, 2);
});
test('a hidden page asks nothing, and catches up when it is back', async t => {
  const s = server(); t.after(() => { document.hidden = false; s.end(); }); await s.chat.send('Hi'); await settle(); document.hidden = true; const asked = s.asked.length; s.all.at(-1).text = 'Later'; s.all.at(-1).state = 'done'; await settle(700); assert.equal(s.asked.length, asked);
  document.hidden = false; document.back(); await settle(); assert.equal(s.chat.get().messages.at(-1).text, 'Later');
});
test('a lost answer is asked for again as the same question, and one the server refused is not', async t => {
  const s = server(); t.after(s.end); let left = 1; s.fail = name => name === 'ask' && left-- > 0 ? 'no-answer' : ''; await s.chat.send('Hi'); const asks = () => s.asked.filter(a => a[0] === 'ask').map(a => a[1].op); assert.equal(asks().length, 2); assert.equal(asks()[0], asks()[1]);
  s.fail = name => name === 'ask' && 'no-answer'; await assert.rejects(s.chat.send('More')); s.fail = null; await s.chat.send('More'); assert.equal(new Set(asks().slice(2)).size, 1); s.all.at(-1).state = 'done';
  s.fail = name => name === 'ask' && 'busy'; await assert.rejects(s.chat.send('Third')); assert.equal(asks().length, 6); s.fail = null; await s.chat.send('Third'); assert.notEqual(asks().at(-1), asks().at(-2)); assert.equal(s.chat.get().sending, false);
});
test('a chat deleted elsewhere is gone, and one that can’t be read stays with a word', async t => {
  const s = server(); t.after(s.end); await s.chat.send('Hi'); await settle(); s.fail = () => 'no-answer'; document.back(); await settle(); assert.equal(s.chat.get().lost, 'no-answer'); assert.equal(s.chat.get().messages.length, 2);
  s.fail = () => 'missing'; document.back(); await settle(); assert.deepEqual([s.chat.get().gone, s.chat.get().id, s.chat.get().messages.length], [true, null, 0]); s.chat.fresh(); assert.equal(s.chat.get().gone, false);
});
test('what it opens first', async t => {
  const one = async (chats, before) => { const s = server(); t.after(s.end); s.chats = chats; s.cloud = true; before?.(s); await s.chat.start(); assert.equal(s.chat.get().cloud, true); return s.asked.filter(a => a[0] === 'see').map(a => a[1])[0] || null; };
  assert.equal(await one([{id: 'new', changed: 9999999}, {id: 'going', changed: 1, going: true}]), 'going'); assert.equal(await one([{id: 'new', changed: 9999999}]), 'new'); assert.equal(await one([{id: 'old', changed: 1}]), null); assert.equal(await one([{id: 'new', changed: 9999999}], s => s.chat.fresh()), null);
});
test('a late answer never replaces a newer chat', async t => {
  const s = server(); t.after(s.end); let go; const wait = new Promise(done => { go = done; }), see = s.chat.open('a').catch(() => {}); s.chat.fresh(); go(); await wait; await see; assert.equal(s.chat.get().id, null);
});
test('while an answer grows, finished parts keep their place on the page', () => {
  const node = tag => ({tag, childNodes: [], append(...kids) { for (const k of kids) { if (typeof k === 'object') k.up = this; this.childNodes.push(k); } }, get lastChild() { return this.childNodes.at(-1); }, remove() { this.up.childNodes.splice(this.up.childNodes.indexOf(this), 1); }, setAttribute() {}});
  document.createElement = node; const into = node('div'); drawWords(into, 'One\n\nTw'); const [first] = into.childNodes; drawWords(into, 'One\n\nTwo\n\n- three'); assert.equal(into.childNodes[0], first); assert.deepEqual(into.childNodes.map(n => n.tag), ['p', 'p', 'ul']); assert.equal(into.childNodes[1].childNodes[0], 'Two'); drawWords(into, ''); assert.equal(into.childNodes.length, 0);
});
