/* Follows one chat on the home server. The server asks the AI and keeps the answer; this only shows how far it is, so a locked
   phone, a reload or a second device all see the same. */
const SOON = 500, LATER = 5000, RECENT = 3600000;

export function createChat({list, see, ask, again, stop, remove, clear, now = () => Date.now(), newOp}) {
  let id = null, title = '', messages = [], lost = '', gone = false, timer = 0, turn = 0, unsure = null, first = true, known = false, cloud = false, sending = false; const watchers = new Set();
  const tell = () => { for (const watcher of [...watchers]) watcher(); };
  const last = () => messages.at(-1), going = () => last()?.state === 'going';
  /* Puts what the server said together with what is here. It sends only the new end of an answer. */
  function take(got) {
    const kept = new Map(got.id === id ? messages.map(m => [m.id, m]) : []); id = got.id; title = got.title;
    for (const m of got.messages) { const had = kept.get(m.id); kept.set(m.id, {...m, text: m.from ? [...(had?.text || '')].slice(0, m.from).join('') + m.text : m.text}); }
    messages = got.ids.filter(n => kept.has(n)).map(n => kept.get(n)); lost = ''; gone = false; return messages.length === got.ids.length;
  }
  function empty() { turn++; id = null; title = ''; messages = []; lost = ''; gone = false; }
  /* Runs one request. An answer that comes after something newer was opened is dropped. */
  async function run(work) { const mine = ++turn, got = await work(); if (mine !== turn) return false; take(got); return true; }
  async function look() {
    clearTimeout(timer); const which = id, mine = turn;
    if (which && !document.hidden && !sending) {
      const m = last();
      try { const got = await see(which, m?.id || 0, m ? [...m.text].length : 0); if (mine === turn && !take(got)) take(await see(which, 0, 0)); }
      catch (error) { if (mine === turn) { if (error.code === 'missing') { empty(); gone = true; } else lost = error.message; } }
      if (mine === turn || gone) tell();
    }
    clearTimeout(timer); if (watchers.size) timer = setTimeout(look, going() && !lost ? SOON : LATER);
  }
  const seen = () => { if (!document.hidden) look(); };
  const doing = async work => { sending = true; tell(); try { return await work(); } finally { sending = false; tell(); look(); } };
  return {
    get: () => ({id, title, messages, going: going(), lost, gone, cloud, sending}),
    /* The first time, it opens the chat that is still being answered, or one from the last hour. */
    async start() {
      if (known) return; const got = await list(), stay = !first; known = true; first = false; cloud = got.cloud; if (stay || id || sending) return tell();
      const open = got.chats.find(c => c.going) || got.chats.find(c => now() - c.changed < RECENT); if (open) await run(() => see(open.id, 0, 0)).catch(() => {}); tell(); look();
    },
    list: async () => (await list()).chats,
    open: which => run(() => see(which, 0, 0)).then(() => { tell(); look(); }),
    fresh() { empty(); unsure = null; first = false; tell(); },
    /* Asks. Without an answer from the server it asks once more, marked as the same question, so nothing is ever asked twice. */
    send: text => doing(async () => {
      first = false; const chat = id, op = unsure?.text === text && unsure.chat === chat ? unsure.op : newOp(); unsure = {text, chat, op};
      for (let t = 0; ; t++) try { await run(() => ask({op, chat, text})); unsure = null; return; }
      catch (error) { if (error.code === 'no-answer' && t < 1) { await new Promise(done => setTimeout(done, 700)); continue; } if (error.code !== 'no-answer') unsure = null; if (error.code === 'missing') empty(); throw error; }
    }),
    again: () => doing(() => run(() => again({chat: id, message: last().id}))),
    stop: () => run(() => stop({chat: id})).finally(() => { tell(); look(); }),
    async remove(which) { await remove({chat: which}); if (which === id) { empty(); tell(); } },
    async clear() { await clear({}); empty(); tell(); },
    watch(fn) { watchers.add(fn); if (watchers.size === 1) { document.addEventListener('visibilitychange', seen); look(); } return () => { watchers.delete(fn); if (!watchers.size) { clearTimeout(timer); document.removeEventListener('visibilitychange', seen); } }; }
  };
}
