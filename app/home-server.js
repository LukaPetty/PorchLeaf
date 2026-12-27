/* Talks to the home server in server/porchleaf.py. Only main.js uses this file; the pages never see addresses or tokens.
   The sign-in itself is a cookie that scripts can't read. */
const WAIT = 8000, NO_ANSWER = 'No answer from your home server.';
export class Problem extends Error { constructor(words, code, state, now) { super(words); this.code = code; this.state = state; this.now = now; } }

async function ask(path, body, wait = WAIT) {
  const stop = new AbortController(), timer = setTimeout(() => stop.abort(), wait);
  try {
    let reply, answer;
    try {
      reply = await fetch('/api/' + path, body === undefined ? {signal: stop.signal, cache: 'no-store'} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body), signal: stop.signal});
      answer = await reply.json();
    } catch { throw new Problem(NO_ANSWER, 'no-answer'); }
    if (reply.ok) return answer;
    throw new Problem(answer?.error || NO_ANSWER, answer?.code || 'no-answer', answer?.state, answer?.now);
  } finally { clearTimeout(timer); }
}
const newOp = () => [...crypto.getRandomValues(new Uint8Array(16))].map(n => n.toString(16).padStart(2, '0')).join('');

/* Lists and reminders come from the server. What you have read and the sample mode stay on this device ("local"). */
export function homeSource(local, signedOut) {
  let boot = '', rev = 0, unsure = null;
  const keep = state => { if (!state || state.boot === boot && state.rev < rev) return null; boot = state.boot; rev = state.rev; return state; };   // a late answer never brings back something old
  const guard = async work => { try { return await work(); } catch (error) { if (error.code === 'signed-out') signedOut(error.message); throw error; } };
  return {
    load: part => local.load(part), save: (part, value) => local.save(part, value),
    /* Everything on the server, or null when nothing is new. */
    latest: () => guard(async () => { const asked = unsure, now = await ask('state' + (boot ? '?since=' + boot + '.' + rev : '')); if (unsure === asked) unsure = null; return now.same ? null : keep(now); }),
    /* Sends one change. Without an answer it asks once more, marked as the same change, so nothing is ever done twice. */
    change: what => guard(async () => {
      const body = what.do === 'empty' ? {...what, boot, seen: rev} : what, words = JSON.stringify(body), op = unsure?.words === words ? unsure.op : newOp();
      for (let turn = 0; ; turn++) {
        try { const {result, state} = await ask('change', {op, ...body}); unsure = null; return {result, state: keep(state)}; }
        catch (error) {
          if (error.code !== 'no-answer' && error.code !== 'data') { error.state = keep(error.state); throw error; }
          if (turn < 1) { await new Promise(done => setTimeout(done, 700)); continue; }
          unsure = {words, op}; if (error.code === 'data') throw error; throw new Problem(NO_ANSWER + ' This may not be saved. Check it once you are connected again.', 'no-answer');
        }
      }
    })
  };
}

/* The programs behind the extra blocks. A change can take a while, so it gets more time. */
export const programs = {ask: () => ask('services'), change: (kind, what) => ask(kind, what, 15000)};

/* The cameras behind the Security page. The pictures and clips are ordinary addresses on the home server, which checks the sign-in each time.
   "t" is new for every picture, so a browser never shows an older one again. */
let turn = Date.now();
const with_ = (path, values) => '/api/cameras/' + path + '?' + new URLSearchParams(values);
export const frigate = {
  ask: () => ask('cameras'), change: what => ask('cameras/change', what),
  picture: (camera, size) => with_('picture', {camera, size, t: ++turn}), still: (id, size) => with_('event', {id, size}), clip: id => with_('clip', {id})
};

/* The calendar and the weather on Home. The server reads them from the internet; this page never goes there. */
export const days = {calendar: () => ask('calendar'), weather: () => ask('weather')};

/* The chat with your own AI. The server talks to it; this page never does. */
export const brain = {
  list: () => ask('chats'), see: (id, since, size) => ask('chat?' + new URLSearchParams({id, since, size})), newOp,
  ask: what => ask('chat/ask', what), again: what => ask('chat/again', what), stop: what => ask('chat/stop', what), remove: what => ask('chat/remove', what), clear: what => ask('chat/clear', what)
};

export const household = {
  me: () => ask('me'), people: () => ask('people'),
  setup: (code, name, password) => ask('setup', {code, name, password}), join: (invite, name, password) => ask('join', {invite, name, password}),
  signIn: (name, password) => ask('signin', {name, password}), signOut: () => ask('signout', {}),
  changePassword: (current, next) => ask('password', {current, new: next}), signOutDevice: id => ask('device/signout', {id}),
  invite: async () => location.origin + '/#join=' + (await ask('invite', {})).secret, cancelInvite: id => ask('invite/cancel', {id}),
  signOutPerson: id => ask('person/signout', {id}), removePerson: id => ask('person/remove', {id})
};
