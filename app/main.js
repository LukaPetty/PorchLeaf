/* Starts the page and moves between tabs. */
import config from '../config.js';
import sample from '../sample-data.js';
import {h, icon, group, calm} from './controls.js';
import {createStore, browserSource, browserStorage} from './store.js';
import {createLooks} from './looks.js';
import home from './pages/home.js';
import lists from './pages/lists.js';
import reminders from './pages/reminders.js';
import security from './pages/security.js';
import settings from './pages/settings.js';
import chat from './pages/chat.js';

const PAGES = {home, chat, security, lists, reminders, style: settings};   // the words after # in the address
const TABS = {home: ['Home', 'home'], chat: ['Chat', 'chat'], security: ['Security', 'security'], lists: ['Lists', 'lists'], settings: ['Settings', 'style']};
const main = document.querySelector('#page'), bar = document.querySelector('#bar');
const storage = browserStorage(), looks = createLooks(storage, config);
const list = (value, allowed, fallback) => Array.isArray(value) ? value.filter((v, i) => allowed.includes(v) && value.indexOf(v) === i) : fallback;
const tabs = [...new Set(['home', ...list(config.tabs, Object.keys(TABS), Object.keys(TABS))])];
const tiles = list(config.tiles, ['calendar', 'weather', 'lists', 'reminders', 'security'], []);
const names = (config.lists || []).filter(l => l && /^[\w-]{1,40}$/.test(l.id) && l.name);
const cameras = (config.cameras || []).filter(c => c && typeof c.id === 'string' && c.name);

/* Your own chat page, if you set one. Only ordinary web addresses count. */
let chatAddress = '';
try { const url = new URL(config.chatAddress); if (/^https?:$/.test(url.protocol)) chatAddress = url.href; } catch { /* none set */ }

const has = page => page === 'home' || page === 'reminders' ? page === 'home' || tabs.includes('lists') || tiles.includes('reminders')
  : page === 'lists' ? names.length > 0 && tabs.includes('lists') : page === 'security' ? cameras.length > 0 && tabs.includes('security') : page === 'chat' ? tabs.includes('chat') && !chatAddress : page === 'style' && tabs.includes('settings');
const wanted = () => { const page = location.hash.slice(1); return Object.hasOwn(PAGES, page) && has(page) ? page : 'home'; };

const app = {config, storage, looks, tiles, chatAddress, has, handed: null,
  names, cameras,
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
function markBar() { for (const a of bar.querySelectorAll('a')) { const on = a.dataset.tab === (now === 'reminders' ? 'lists' : now === 'style' ? 'settings' : now); if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); } }
function draw(first) {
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

try {
  app.store = await createStore({source: browserSource(sample, storage), lists: names, cameras});
  drawBar(); draw(true);
  addEventListener('hashchange', show);
  addEventListener('storage', e => { if (e.key && !e.key.startsWith('porchleaf:')) return; looks.reload(); app.store.reload(); });   // another tab changed something
} catch (error) {
  console.error(error);
  main.replaceChildren(h('p', {class: 'lead', role: 'alert'}, 'The dashboard could not start. Check config.js and sample-data.js for a missing comma or bracket.'));
}
