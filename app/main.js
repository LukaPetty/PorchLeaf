/* Starts the page and moves between tabs. With the home server, it first asks who is there. */
import server from './has-server.js';
import {h, icon, group, calm, toast} from './controls.js';
import {createStore, browserSource, browserStorage} from './store.js';
import {createLooks} from './looks.js';
import home from './pages/home.js';
import lists from './pages/lists.js';
import reminders from './pages/reminders.js';
import security from './pages/security.js';
import settings from './pages/settings.js';
import chat from './pages/chat.js';
import people from './pages/people.js';
import door from './pages/door.js';
import {homeSource, household, programs, frigate, days, brain} from './home-server.js';
import {createServices, sampleServices} from './services.js';
import {createCameras} from './cameras.js';
import {createDays} from './days.js';
import {createChat} from './chat.js';

const main = document.querySelector('#page'), bar = document.querySelector('#bar'), storage = browserStorage();

/* ---------- The door: only with the home server. An invite sits behind the # in the address, which browsers never send,
   and it is taken out of the address right away. ---------- */
const INVITE = '#join=', invite = server && location.hash.startsWith(INVITE) ? location.hash.slice(INVITE.length) : '';
if (invite) history.replaceState(null, '', location.pathname);
const invited = () => server && location.hash.startsWith(INVITE);
addEventListener('hashchange', () => { if (invited()) location.reload(); });   // an invite opened in this tab
let out = false;   // signed out while the page was open
function showDoor(kind, note = '') { bar.hidden = true; document.title = 'PorchLeaf'; door(main, {kind, invite, household, note, enter: () => location.reload()}); }
async function whoIsThere() {
  createLooks(storage, {});
  for (;;) try {
    const {setup, person, cameras, calendar, weather, chat} = await household.me(); if (person) return {...person, cameras: cameras === true, calendar: calendar === true, weather: weather === true, chat: chat === true};
    showDoor(setup ? 'setup' : invite ? 'join' : 'signin'); return new Promise(() => {});   // signing in loads the page again
  } catch (error) { await new Promise(again => main.replaceChildren(h('p', {class: 'lead', role: 'alert'}, error.message), h('button', {class: 'b', onclick: again}, 'Try again'))); }
}
const person = server ? await whoIsThere() : null;

/* These two files can hold your names, so the home server only gives them to people who are signed in. */
let config, sample;
try { [config, sample] = (await Promise.all([import('../config.js'), import('../sample-data.js')])).map(file => file.default); }
catch (error) { cannotStart(error); throw error; }
if (person) config = {...config, yourName: person.name};
function cannotStart(error) { console.error(error); main.replaceChildren(h('p', {class: 'lead', role: 'alert'}, 'The dashboard could not start. Check config.js and sample-data.js for a missing comma or bracket.')); }

const PAGES = {home, chat, security, lists, reminders, style: settings, people};   // the words after # in the address
const TABS = {home: ['Home', 'home'], chat: ['Chat', 'chat'], security: ['Security', 'security'], lists: ['Lists', 'lists'], settings: ['Settings', 'style']};
const looks = createLooks(storage, config);
const list = (value, allowed, fallback) => Array.isArray(value) ? value.filter((v, i) => allowed.includes(v) && value.indexOf(v) === i) : fallback;
const tabs = [...new Set(['home', ...list(config.tabs, Object.keys(TABS), Object.keys(TABS))])];
const tiles = list(config.tiles, ['calendar', 'weather', 'lists', 'reminders', 'security', 'checks', 'adblock', 'gamemode'], []);
const names = (config.lists || []).filter(l => l && /^[\w-]{1,40}$/.test(l.id) && l.name);
const cameras = (config.cameras || []).filter(c => c && typeof c.id === 'string' && c.name);   // drawings
const cams = person?.cameras ? createCameras(frigate) : null;                                     // real ones, if the home server has them
const cal = person?.calendar ? createDays({ask: days.calendar, keep: 86400}) : null, sky = person?.weather ? createDays({ask: days.weather, keep: 3600}) : null;   // the same for these two

/* Your own chat page, if you set one. Only ordinary web addresses count. */
let chatAddress = '';
try { const url = new URL(config.chatAddress); if (/^https?:$/.test(url.protocol)) chatAddress = url.href; } catch { /* none set */ }

const talk = person?.chat && !chatAddress ? createChat(brain) : null;   // your own AI, if the home server has one

const has = page => page === 'people' ? !!person : page === 'home' || page === 'reminders' ? page === 'home' || tabs.includes('lists') || tiles.includes('reminders')
  : page === 'lists' ? names.length > 0 && tabs.includes('lists') : page === 'security' ? (cams || cameras.length > 0) && tabs.includes('security') : page === 'chat' ? tabs.includes('chat') && !chatAddress : page === 'style' && tabs.includes('settings');
const wanted = () => { const page = location.hash.slice(1); return Object.hasOwn(PAGES, page) && has(page) ? page : 'home'; };

const services = server ? createServices(programs) : sampleServices(sample.checks);   // asked only while Home shows one of the extra blocks
const app = {config, services, storage, looks, tiles, chatAddress, has, handed: null,
  names, cameras, cams, cal, sky, brain: talk, person, household,
  async signOut() { try { await household.signOut(); location.reload(); } catch (error) { toast(error.message); } },
  /* Opens a page, and can hand it something: a question for Chat, an event for Security. */
  go(page, handed = null) { app.handed = handed; if (wanted() === page) show(); else location.hash = page; }
};

let now = '', leave = null;
function drawBar() {
  bar.replaceChildren(...tabs.filter(tab => tab === 'chat' && chatAddress || has(TABS[tab][1])).map(tab => {
    const [name, page] = TABS[tab], out = tab === 'chat' && chatAddress;
    return h('a', out ? {href: chatAddress, target: '_blank', rel: 'noopener noreferrer', 'data-tab': tab} : {href: '#' + page, 'data-tab': tab}, icon(tab), h('span', {}, name));
  }));
  group(bar);
}
function markBar() { for (const a of bar.querySelectorAll('a')) { const on = a.dataset.tab === (now === 'reminders' ? 'lists' : now === 'style' || now === 'people' ? 'settings' : now); if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); } }
function draw(first) {
  if (out) return;
  leave?.(); now = wanted();
  for (const open of document.querySelectorAll('dialog[open]')) open.close();
  document.body.dataset.page = now; main.replaceChildren();
  leave = PAGES[now](main, app) || null; app.handed = null; markBar();
  document.title = (now === 'home' ? '' : main.querySelector('h1')?.textContent + ' · ') + looks.assistant();
  if (!first) { scrollTo(0, 0); main.querySelector('h1')?.focus({preventScroll: true}); }
}
/* The tapped block grows into the next page where the browser can do that. Elsewhere the page just opens. */
const tileFor = page => main.querySelector('.tile[data-page="' + page + '"]');
function show() {
  if (!document.startViewTransition || calm.matches || document.hidden) return draw();
  const from = tileFor(wanted()), old = main.querySelector('.head'), was = now;
  if (from) { from.style.viewTransitionName = 'hero'; if (old) old.style.viewTransitionName = 'none'; }
  let back = null;
  const run = document.startViewTransition(() => {
    draw(); back = now === 'home' ? tileFor(was) : null;
    if (back) { back.style.viewTransitionName = 'hero'; main.querySelector('.head').style.viewTransitionName = 'none'; }
  });
  run.ready.catch(() => {});
  run.finished.catch(() => {}).then(() => { if (back?.isConnected) { back.style.viewTransitionName = ''; main.querySelector('.head').style.viewTransitionName = ''; } });
}

/* ---------- With the home server: what other people change shows up here within a few seconds. ---------- */
const EVERY = 4000;
function signedOut(words) {
  if (out) return; out = true; const stop = leave; leave = null; stop?.();
  for (const open of document.querySelectorAll('dialog[open]')) open.close();
  away(''); showDoor('signin', words);
}
const strip = h('p', {id: 'away', role: 'status', hidden: true}); if (server) main.before(strip);
function away(words) { strip.hidden = !words; if (strip.textContent !== words) strip.textContent = words; }
function follow() {
  let timer = 0, busy = false;
  const look = async () => {
    clearTimeout(timer); if (busy || out) return; busy = true;
    if (!document.hidden) try { await app.store.refresh(); away(''); } catch (error) { if (!out) away(error.message + ' This is what it last said. Changes can’t be saved right now.'); }
    busy = false; timer = setTimeout(look, EVERY);
  };
  document.addEventListener('visibilitychange', () => { if (!document.hidden) look(); }); addEventListener('online', look); timer = setTimeout(look, EVERY);
}

try {
  const local = browserSource(sample, storage);
  app.store = await createStore({source: server ? homeSource(local, signedOut) : local, lists: names, cameras, live: cams, calendar: cal, weather: !sky});
  drawBar(); draw(true);
  addEventListener('hashchange', () => { if (!invited()) show(); });
  if (server) { follow(); if (invite) toast('You are signed in as ' + person.name + '. Sign out first to use an invite.'); }
  addEventListener('storage', e => { if (e.key && !e.key.startsWith('porchleaf:')) return; looks.reload(); app.store.reload(); });   // another tab changed something
} catch (error) {
  if (!out) cannotStart(error);
}
