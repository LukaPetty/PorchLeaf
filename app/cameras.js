/* Real cameras, for the Security page and Home. The home server asks Frigate; this only gets names, checked words and times.
   An old answer never counts: without a fresh one there is no picture and there are no events, only the reason why. */
const EVERY = 5000, SOON = 1000, OLD = 20000;
export const KINDS = {person: ['Person', 'People'], animal: ['Animal', 'Animals'], package: ['Package', 'Packages']};
const words = event => event.says || (/^[aeiou]/.test(event.what) ? 'An ' : 'A ') + event.what;

export function createCameras({ask, change, picture, still, clip, now = () => Date.now()}) {
  let got = null, at = 0, lost = '', timer = 0, turn = 0, running = 0; const watchers = new Set();
  const tell = () => { for (const watcher of [...watchers]) watcher(); };
  const take = all => { got = {...all, events: all.events.map(event => ({...event, says: words(event)}))}; at = now(); lost = ''; };
  async function refresh() {
    const mine = ++turn;
    try { const all = await ask(); if (mine < running) return; take(all); }   // an answer from before a change is too old to show
    catch (error) { if (mine < running) return; lost = error.message; }
    tell();
  }
  async function look() { clearTimeout(timer); if (!document.hidden) await refresh(); if (watchers.size) { clearTimeout(timer); timer = setTimeout(look, got?.state === 'waiting' ? SOON : EVERY); } }
  const seen = () => { if (!document.hidden) { tell(); look(); } };
  return {
    picture, still, clip,
    /* {state: 'waiting' | 'unknown' | 'read', why, cameras, events, more, paused, feed, version} */
    get() {
      if (!got) return {state: lost ? 'unknown' : 'waiting', why: lost, cameras: [], events: [], paused: 0, feed: null, version: -1};
      const old = now() - at > OLD; if (!lost && !old) return got;
      return {...got, state: lost ? 'unknown' : 'waiting', why: lost, cameras: got.cameras.map(camera => ({...camera, live: false})), events: []};
    },
    camera(id) { return this.get().cameras.find(camera => camera.id === id); },
    /* what: {do: 'pause', minutes} or {do: 'muted' | 'private', camera, on}. It counts only for what this page shows right now. */
    async change(what) {
      try { take(await change({...what, version: got ? got.version : 0})); }
      catch (error) { if (error.now) take(error.now); throw error; }
      finally { running = ++turn; tell(); }
    },
    /* Asks again every few seconds, but only while a page that shows it is open. */
    watch(fn) {
      watchers.add(fn); if (watchers.size === 1) { document.addEventListener('visibilitychange', seen); look(); }
      return () => { watchers.delete(fn); if (!watchers.size) { clearTimeout(timer); document.removeEventListener('visibilitychange', seen); } };
    }
  };
}

/* ---------- The words ---------- */
/* Every time here is the home's time, like the events, also on a phone in another time zone. "clock" comes from the home server:
   [[since when, minutes ahead of UTC], ...]. The date it gives is only good for its UTC parts. */
export const there = (at, clock) => { const step = (clock || []).filter(([from]) => from <= at).pop() || clock?.[0]; return new Date(at + (step ? step[1] : -new Date(at).getTimezoneOffset()) * 60000); };
export const homeTime = (at, clock, seconds = false) => there(at, clock).toLocaleTimeString([], {hour: 'numeric', minute: '2-digit', ...(seconds ? {second: '2-digit'} : {}), timeZone: 'UTC'});
export const homeDay = (at, clock) => Math.floor(there(at, clock).getTime() / 86400000);
export function sayDark(camera, view, last = 0, now = Date.now()) {
  if (camera?.private) return ['Private', ''];
  if (view.state === 'waiting') return ['Looking…', ''];
  const since = Math.max(last, camera?.since || 0); if (!since) return ['No picture', 'yet'];
  const days = homeDay(now, view.clock) - homeDay(since, view.clock), day = days === 1 ? 'yesterday, ' : days > 1 ? there(since, view.clock).toLocaleDateString([], {month: 'short', day: 'numeric', timeZone: 'UTC'}) + ', ' : '';
  return ['No picture', 'since ' + day + homeTime(since, view.clock)];
}
export function sayAlerts(view, own, now = Date.now()) {
  if (!view.feed) return {big: 'Not connected', line: 'PorchLeaf can’t pause phone alerts until TwoKnock is connected.' + (own ? ' The README shows how.' : '')};
  const ago = view.feed.asked, heard = ago === null ? 'TwoKnock hasn’t asked for this yet, so it may not count.' : ago > 90 ? 'TwoKnock last asked ' + Math.round(ago / 60) + ' min ago. It may not be running.' : 'TwoKnock knows this within a few seconds.';
  const day = homeDay(view.paused, view.clock) === homeDay(now, view.clock) ? '' : 'tomorrow, ';
  return {big: view.paused < 0 ? 'Paused until ' + (own ? 'you turn' : 'the owner turns') + ' them on' : view.paused > now ? 'Paused until ' + day + homeTime(view.paused, view.clock) : 'On', line: heard};
}
