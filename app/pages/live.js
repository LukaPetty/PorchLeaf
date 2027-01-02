/* The Security page with real cameras. Every picture, event and clip comes through the home server. */
import {h, group, toast} from '../controls.js';
import {clock} from '../read.js';
import {head, sheet, round, choice, count, empty} from '../parts.js';
import {KINDS, sayDark, sayAlerts, homeTime} from '../cameras.js';
import {dayLine} from '../day.js';

/* A picture that renews itself while someone can see it. "which" gives the camera's id. When no new picture comes, the last
   one goes away and the words say since when, so an old picture never looks like a new one. */
export function livePicture(cams, which, size, every) {
  const words = h('span', {class: 'dark'}), stamp = h('span', {class: 'tag', 'aria-hidden': 'true'}), el = h('span', {class: 'live'}, words, stamp), last = {};
  let shown = null, of = '', asked = 0, busy = null, stopped = false;
  function clear() { shown?.remove(); shown = null; el.classList.remove('on'); }
  function ask() {
    const id = which(), next = new Image(); busy = next; asked = Date.now(); next.alt = ''; next.decoding = 'async';
    next.onload = () => { if (busy !== next || stopped) return; busy = null; if (which() !== id || !cams.camera(id)?.live) return; shown?.remove(); shown = next; of = id; last[id] = Date.now(); el.prepend(next); el.classList.add('on'); draw(); };
    next.onerror = () => { if (busy === next) busy = null; };
    next.src = cams.picture(id, size);
  }
  function draw() {
    if (stopped) return; const id = which(), camera = cams.camera(id), now = Date.now();
    if (shown && (of !== id || !camera?.live || now - last[id] > every * 2 + 1000)) clear();
    if (busy && now - asked > 12000) { busy.src = ''; busy = null; }
    if (camera?.live && !document.hidden && el.isConnected && (!busy || of !== id && !shown) && (!shown || now - asked >= every)) if (!busy || now - asked > 1000) ask();
    const says = sayDark(camera, cams.get(), last[id]).join(' ').trim(); if (words.textContent !== says) words.textContent = says;
    stamp.textContent = shown ? homeTime(last[id], cams.get().clock, true) : '';
  }
  const timer = setInterval(draw, 500), stop = () => { stopped = true; clearInterval(timer); if (busy) busy.src = ''; clear(); };
  return {el, draw, stop};
}

const FIRST = 8;   // more rows only on a tap, so the owner's buttons are never far down
let filter = 'all';
export default function (main, {cams, handed, person}) {
  const own = !!person?.owner, top = head('Security'), nameOf = id => cams.camera(id)?.name || 'Camera', events = () => cams.get().events;
  const put = (el, words) => { if (el.textContent !== words) el.textContent = words; };
  let opened = null;   // redraws the open sheet

  /* ---------- Cameras ---------- */
  const strip = h('div', {class: 'cams'}), tiles = new Map();
  function drawCameras() {
    const view = cams.get();
    for (const [id, tile] of tiles) if (!view.cameras.some(c => c.id === id)) { tile.stop(); tile.el.remove(); tiles.delete(id); }
    for (const c of view.cameras) {
      if (!tiles.has(c.id)) {
        const picture = livePicture(cams, () => c.id, 'small', 4000), name = h('span'), small = h('small'), el = h('button', {class: 'cam', onclick: () => full(c.id)}, picture.el, h('span', {class: 'cam-name'}, name, small));
        tiles.set(c.id, {el, stop: picture.stop, draw(c, n) { put(name, c.name); small.hidden = !c.private && cams.get().state !== 'read'; put(small, c.private ? 'Private' : cams.get().state !== 'read' ? '' : (n ? count(n, 'event') : 'Nothing seen today') + (c.muted ? ' · muted' : '')); el.setAttribute('aria-label', 'Open ' + c.name); picture.draw(); }}); strip.append(el);
      }
      tiles.get(c.id).draw(c, view.events.filter(e => e.camera === c.id).length);
    }
  }
  function full(id) {
    const picture = livePicture(cams, () => id, 'big', 3000), name = h('p', {class: 'lead', 'aria-live': 'polite'}); picture.el.classList.add('full');
    const move = by => { const all = cams.get().cameras, n = all.findIndex(c => c.id === id); if (all.length) id = all[(n + by + all.length) % all.length].id; show(); picture.draw(); };
    const show = () => { const all = cams.get().cameras; put(name, nameOf(id) + ' · ' + (all.findIndex(c => c.id === id) + 1) + ' of ' + all.length); };
    show(); const box = sheet('Camera', picture.el, h('div', {class: 'row'}, name, cams.get().cameras.length > 1 ? h('span', {class: 'row'}, round('back', 'Previous camera', () => move(-1)), round('fwd', 'Next camera', () => move(1))) : null));
    box.classList.add('wide'); opened = show; picture.draw(); box.addEventListener('close', () => { picture.stop(); if (opened === show) opened = null; });
  }

  /* ---------- One event: its clip, or a picture when there is none ---------- */
  function play(event) {
    let id = event.id, state = '', video = null; const view = h('div', {class: 'full clip'}), words = h('p', {class: 'lead', 'aria-live': 'polite'}), status = h('p', {class: 'fine', role: 'status'});
    const quit = () => { if (video) { video.onerror = video.onloadeddata = null; video.pause(); video.removeAttribute('src'); video.load(); video = null; } };   // also ends the download
    const still = () => { const picture = h('img', {alt: '', src: cams.still(id, 'big')}); picture.addEventListener('error', () => { picture.remove(); if (!status.textContent) status.textContent = 'There is no picture of this event.'; }); return picture; };
    const move = by => { const all = events(), n = all.findIndex(e => e.id === id) + by; if (all[n]) { id = all[n].id; state = ''; show(); } };
    const back = round('back', 'Earlier event', () => move(-1)), next = round('fwd', 'Later event', () => move(1));
    const box = sheet('Event', view, words, status, h('div', {class: 'row'}, back, next)); box.classList.add('wide');
    function show() {
      const read = cams.get(), all = events(), n = all.findIndex(e => e.id === id), e = all[n];
      if (!e) {
        if (read.state === 'read') { box.close(); toast('This event is no longer shown.'); }   // its camera became private, or a new day began
        return;
      }
      put(words, clock(e.min) + ', ' + nameOf(e.camera) + '. ' + e.says); back.disabled = !n; next.disabled = n === all.length - 1; if (state === e.clip) return;
      state = e.clip; quit(); day.show(e); put(status, state === 'yes' ? 'Getting the clip…' : state === 'soon' ? 'The clip is ready a moment after the event ends.' : 'There is no clip of this event.');
      if (state !== 'yes') return view.replaceChildren(still());
      video = h('video', {controls: true, playsinline: true, preload: 'auto', 'aria-label': 'Clip of this event', poster: cams.still(id, 'big')});
      video.onloadeddata = () => put(status, ''); video.onerror = () => { quit(); put(status, 'This clip can’t be played. Frigate may not have it any more, too many clips may be open, or this browser doesn’t know its format.'); view.replaceChildren(still()); };
      video.src = cams.clip(id); view.replaceChildren(video); video.play().catch(() => {});   // where a browser wants a tap first, its own button is there
    }
    opened = show; box.addEventListener('close', () => { quit(); if (opened === show) opened = null; }); show();
  }

  /* ---------- Today's events ---------- */
  const day = dayLine({events, says: e => KINDS[e.kind][0] + ' · ' + nameOf(e.camera), play});
  const total = h('span'), rows = h('ul', {class: 'slab events'}), none = h('div'), much = h('p', {class: 'lead'}), known = new Map(); let filters = h('div'), offered = '', long = false;
  const more = h('button', {class: 'b', onclick: () => { long = !long; drawEvents(); }}), moreRow = h('div', {class: 'row center'}, more);
  const today = h('div', {}, day.scrub, day.row, filters, rows, moreRow, much);
  function row(e) {
    const thumb = h('img', {alt: '', loading: 'lazy', src: cams.still(e.id, 'small')}); thumb.addEventListener('error', () => thumb.remove());
    return h('li', {}, h('button', {class: 'event', onclick: () => play(e)}, h('span', {class: 'thumb'}, thumb), h('span', {}, h('strong', {}, e.says), h('small', {}, clock(e.min) + ' · ' + nameOf(e.camera))), h('em', {}, e.going ? 'Now' : e.clip === 'yes' ? 'Clip' : '')));
  }
  function drawEvents() {
    const view = cams.get(), all = view.events; put(total, all.length ? count(all.length, 'event') : ''); today.hidden = !all.length; none.hidden = !!all.length;
    const says = view.state === 'unknown' ? view.why : view.state === 'waiting' ? 'Looking…' : 'Nothing seen today'; if (!all.length && none.dataset.says !== says) { none.dataset.says = says; none.replaceChildren(empty(says)); }
    if (!all.length) { rows.replaceChildren(); known.clear(); return; }
    const options = [['all', 'All'], ...Object.keys(KINDS).filter(k => all.some(e => e.kind === k)).map(k => [k, KINDS[k][1] + ' ' + all.filter(e => e.kind === k).length]), ...view.cameras.filter(c => all.some(e => e.camera === c.id)).map(c => ['cam:' + c.id, c.name])];
    if (!options.some(([v]) => v === filter)) filter = 'all';
    if (JSON.stringify(options) !== offered) { offered = JSON.stringify(options); const next = choice('Which events', options, filter, v => { filter = v; long = false; drawEvents(); }, 'tabs'), left = filters.scrollLeft, focus = document.activeElement?.closest?.('.tabs') === filters && document.activeElement.dataset.value; filters.replaceWith(next); filters = next; group(next); next.scrollLeft = left; if (focus) [...next.children].find(b => b.dataset.value === focus)?.focus(); }
    filters.show(filter); day.draw();
    const wanted = all.filter(e => filter === 'all' || filter === e.kind || filter === 'cam:' + e.camera).reverse(), shown = long ? wanted : wanted.slice(0, FIRST), focus = document.activeElement?.closest?.('.events li')?.dataset.id;
    for (const id of known.keys()) if (!all.some(e => e.id === id)) known.delete(id);
    moreRow.hidden = wanted.length <= FIRST; put(more, long ? 'Show fewer' : 'Show all ' + wanted.length);
    const list = shown.map(e => { const key = JSON.stringify([e, nameOf(e.camera)]), old = known.get(e.id); if (old?.key === key) return old.li; const li = row(e); li.dataset.id = e.id; known.set(e.id, {key, li}); return li; });
    if (list.length !== rows.children.length || list.some((li, i) => rows.children[i] !== li)) { rows.replaceChildren(...list); if (focus) list.find(li => li.dataset.id === focus)?.querySelector('button').focus({preventScroll: true}); }
    much.hidden = !view.more || !long && wanted.length > FIRST; put(much, 'Only the newest ' + all.length + ' are shown here. The rest is in Frigate.');
  }

  /* ---------- TwoKnock (the phone alerts) and privacy: everyone sees the state, only the owner has the buttons ---------- */
  let busy = false;
  async function change(what, done) { if (busy) return; busy = true; draw(); try { await cams.change(what); toast(done); } catch (error) { toast(error.message); } finally { busy = false; draw(); } }
  const big = h('strong', {class: 'what'}), line = h('p'), pause = (minutes, name, done) => h('button', {class: 'b', onclick: () => change({do: 'pause', minutes}, done)}, name);
  const pauses = [pause(30, '30 min', 'Alerts are paused for 30 minutes'), pause(60, '1 hour', 'Alerts are paused for 1 hour'), pause(null, 'Until I turn them on', 'Alerts are paused')], on = h('button', {class: 'b c', onclick: () => change({do: 'pause', minutes: 0}, 'Alerts are on')}, 'Turn alerts on'), ask = h('span', {class: 'ask'}, 'Pause for');
  const alerts = h('div', {class: 'card state'}, big, line, own ? h('div', {class: 'row start'}, ask, pauses, on) : null), each = h('div', {class: 'each'}), cards = new Map();
  function drawControls() {
    const view = cams.get(), say = sayAlerts(view, own), paused = view.paused !== 0 && (view.paused < 0 || view.paused > Date.now()); put(big, view.version < 0 ? 'Looking…' : say.big); put(line, view.version < 0 ? '' : say.line);
    for (const b of [...pauses, ask]) { b.hidden = !view.feed || paused; b.disabled = busy; } on.hidden = !view.feed || !paused; on.disabled = busy;
    for (const [id, card] of cards) if (!view.cameras.some(c => c.id === id)) { card.el.remove(); cards.delete(id); }
    for (const c of view.cameras) {
      if (!cards.has(c.id)) {
        const name = h('strong'), small = h('small'), now = () => cams.camera(c.id);
        const mute = h('button', {class: 'b', onclick: () => { const {muted, name} = now(); change({do: 'muted', camera: c.id, on: !muted}, muted ? name + ' sends alerts again' : name + ' is muted'); }}), hide = h('button', {class: 'b', onclick: () => { const {private: hidden, name} = now(); change({do: 'private', camera: c.id, on: !hidden}, hidden ? name + ' is shown again' : name + ' is private'); }});
        cards.set(c.id, {name, small, mute, hide, el: h('div', {class: 'card camera-card', 'data-id': c.id}, h('div', {}, name, small), own ? h('div', {class: 'row start'}, mute, hide) : null)}); each.append(cards.get(c.id).el);
      }
      const card = cards.get(c.id); put(card.name, c.name); put(card.mute, c.muted ? 'Unmute alerts' : 'Mute alerts'); put(card.hide, c.private ? 'Show again' : 'Make private'); card.mute.hidden = !view.feed; card.mute.disabled = card.hide.disabled = busy;
      put(card.small, c.private ? 'Private: hidden from everyone here' + (view.feed ? ', and no alerts' : '') + '. Frigate keeps recording.' : (view.feed ? c.muted ? 'Muted: no alerts. ' : 'Sends alerts. ' : '') + (own ? 'Private hides it here, but Frigate keeps recording.' : ''));
    }
  }

  function draw() {
    const view = cams.get(), many = view.cameras.length;
    top.say(view.state === 'unknown' ? 'No answer right now' : view.state === 'waiting' ? 'Looking…' : count(many, 'camera') + (view.cameras.some(c => c.private) ? ', ' + view.cameras.filter(c => c.private).length + ' private' : ''));
    drawCameras(); drawEvents(); drawControls(); opened?.();
    if (handed && view.state === 'read') { const e = view.events.find(x => x.id === handed.event); handed = null; if (e) play(e); }
  }
  main.append(top.el, h('p', {class: 'note'}, h('strong', {}, 'This page is not a security system.'), ' It shows what Frigate saw, and it can miss things.'), strip, h('h2', {class: 'over'}, 'Today', total), none, today,
    h('h2', {class: 'over'}, 'TwoKnock'), h('p', {class: 'lead'}, 'TwoKnock sends the camera alerts to your phone.'), alerts, h('h2', {class: 'over'}, 'Each camera'), each, h('p', {class: 'lead'}, own ? 'What happened while a camera was private stays hidden here, also after you show it again.' : 'Only the owner can change this.'));
  draw(); const stop = cams.watch(draw), timer = setInterval(drawControls, 15000);
  return () => { stop(); clearInterval(timer); for (const tile of tiles.values()) tile.stop(); };
}
