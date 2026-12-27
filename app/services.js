/* What the three extra blocks show: service checks, ad blocking and Game Mode. The home server asks the programs; this only
   gets a few checked words. Without the home server it is a sample that lives in this tab and touches nothing. */
const EVERY = 5000, SOON = 1000, KINDS = ['checks', 'adblock', 'gamemode'];

/* ask() gives {checks, adblock, gamemode}, with only the ones that are set up. change(kind, what) gives the new state of one. */
export function createServices({ask, change, sample = false, now = () => Date.now()}) {
  const got = {}, watchers = new Set(), newest = {}; let loaded = false, lost = '', timer = 0, turn = 0, running = 0;
  const tell = () => { for (const watcher of [...watchers]) watcher(); };
  const take = (kind, state) => { got[kind] = state ? {...state, at: now()} : null; };
  async function refresh() {
    const mine = ++turn;
    try {
      const all = await ask(); if (mine < running) return;   // an answer from before a change is too old to show
      for (const kind of KINDS) take(kind, all[kind]); loaded = true; lost = '';
    } catch (error) { if (mine < running) return; lost = error.message; }
    tell();
  }
  async function look() { clearTimeout(timer); if (!document.hidden) await refresh(); if (watchers.size) { clearTimeout(timer); timer = setTimeout(look, KINDS.some(kind => got[kind]?.state === 'waiting') ? SOON : EVERY); } }
  const seen = () => { if (!document.hidden) look(); };
  return {
    sample,
    /* {state: 'waiting' | 'unset' | 'unknown' | what the program said}. "past" is how many seconds ago this page heard it. */
    get(kind) {
      if (lost) return {state: 'unknown', why: lost, past: 0};
      if (!loaded) return {state: 'waiting', past: 0};
      const it = got[kind]; if (!it) return {state: 'unset', past: 0};
      const past = Math.max(0, (now() - it.at) / 1000); return past > 60 ? {state: 'waiting', past: 0} : {...it, past};
    },
    live: kind => !sample && !!got[kind],
    async change(kind, what) {
      try { take(kind, await change(kind, what)); lost = ''; }
      catch (error) { if (error.now) take(kind, error.now); throw error; }
      finally { running = ++turn; tell(); }
    },
    /* Asks again every few seconds, but only while a page that shows it is open. */
    watch(fn) {
      watchers.add(fn); if (watchers.size === 1) { document.addEventListener('visibilitychange', seen); look(); }
      return () => { watchers.delete(fn); if (!watchers.size) { clearTimeout(timer); document.removeEventListener('visibilitychange', seen); } };
    }
  };
}

export function sampleServices(sample) {
  let until = 0, games = false; const checks = Array.isArray(sample) ? sample : [];
  const ask = async () => {
    const left = Math.ceil((until - Date.now()) / 1000);
    return {checks: {state: 'read', checks, age: 0}, adblock: left > 0 ? {state: 'paused', left, share: 24.6, age: 0} : {state: 'on', share: 24.6, age: 0}, gamemode: {state: games ? 'games' : 'ai', loaded: games ? 0 : 1, held: 0, age: 0}};
  };
  return createServices({
    sample: true, ask,
    async change(kind, what) {
      if (kind === 'adblock') until = what.minutes ? Date.now() + what.minutes * 60000 : 0; else games = what.games;
      return (await ask())[kind];
    }
  });
}

/* ---------- The words. big: the state in a few words. line and small: what it means. ---------- */
const MIN = 60, HOUR = 3600, DAY = 86400;
export const ago = s => s < MIN ? 'just now' : s < HOUR ? Math.floor(s / MIN) + ' min ago' : s < DAY ? Math.floor(s / HOUR) + ' h ago' : Math.floor(s / DAY) + (s < 2 * DAY ? ' day ago' : ' days ago');
const left = s => s <= 0 ? 'any moment now' : s < MIN ? 'in less than a minute' : 'in ' + Math.ceil(s / MIN) + ' min';
const count = (n, one, many) => n + ' ' + (n === 1 ? one : many);
const CHECK = {up: 'Up', down: 'Down', pending: 'Failed, checking again', care: 'In maintenance', old: 'Not checked lately', never: 'Never checked'};
function none(it, own) {
  if (it.state === 'waiting') return {big: 'Looking…', line: '', small: ''};
  if (it.state === 'unset') return {big: 'Not set up', line: own ? 'The README shows how to connect it.' : 'The owner can connect it.', small: ''};
  return it.state === 'unknown' ? {big: 'Unknown', line: it.why, small: it.age === undefined ? '' : 'Last answer ' + ago(it.age + it.past)} : null;
}
export function sayChecks(it, own) {
  const no = none(it, own); if (no) return {...no, rows: []};
  const rows = it.checks.map(c => ({name: c.name, is: c.is, words: CHECK[c.is] || 'Unknown', when: c.ago === undefined ? '' : ago(c.ago + it.past)})), of = (...kinds) => rows.filter(r => kinds.includes(r.is));
  const down = of('down'), up = of('up'), care = of('care'), unsure = rows.filter(r => !['down', 'up', 'care'].includes(r.is));
  const fresh = it.checks.filter(c => c.ago !== undefined && c.is !== 'old').map(c => c.ago + it.past), names = list => list.slice(0, 2).map(r => r.name).join(', ') + (list.length > 2 ? ' +' + (list.length - 2) + ' more' : '');
  const big = !rows.length ? 'No checks' : down.length ? down.length + ' down' : unsure.length ? up.length + ' of ' + rows.length + ' up' : !up.length ? 'In maintenance' : care.length ? up.length + ' up' : 'All up';
  const line = !rows.length ? 'The status page is empty.' : down.length ? names(down) : unsure.length ? 'Not sure: ' + names(unsure) : care.length ? 'In maintenance: ' + names(care) : count(rows.length, 'check', 'checks');
  const order = ['down', 'pending', 'old', 'never', 'care', 'up'];
  return {big, line, small: fresh.length ? 'Checked ' + ago(Math.min(...fresh)) : rows.length ? 'No recent check' : '', rows: rows.sort((a, b) => order.indexOf(a.is) - order.indexOf(b.is))};
}
export function sayAdBlock(it, own) {
  const no = none(it, own); if (no) return no;
  const share = it.share === undefined ? 'No lookups in the last 24 hours' : it.share + '% blocked in the last 24 hours', rest = (it.left || 0) - it.past;
  return {on: {big: 'On', line: share, small: ''}, paused: {big: 'Paused', line: 'Back on ' + left(rest), small: ''},
    off: {big: 'Off', line: 'No timer, so it stays off', small: ''}, brief: {big: 'On for now', line: 'Turns off ' + left(rest), small: 'Set in Pi-hole'}}[it.state] || {big: 'Unknown', line: '', small: ''};
}
export function sayGameMode(it, own) {
  const no = none(it, own); if (no) return no;
  const held = it.held ? count(it.held, 'model is', 'models are') + ' paused separately' : '';
  return {games: {big: 'Games have the card', line: 'The AI models are paused', small: ''}, moving: {big: 'Making room…', line: 'The AI models are stopping', small: ''},
    ai: it.loaded ? {big: 'AI has the card', line: count(it.loaded, 'model', 'models') + ' loaded', small: held} : {big: 'AI may use the card', line: 'No model is loaded right now', small: held}}[it.state] || {big: 'Unknown', line: '', small: ''};
}
