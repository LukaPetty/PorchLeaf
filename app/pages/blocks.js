/* The extra blocks on Home: service checks, ad blocking and Game Mode. They show up only when config.js lists them. */
import {h, toast} from '../controls.js';
import {sheet} from '../parts.js';
import {sayChecks, sayAdBlock, sayGameMode} from '../services.js';

export default function ({services, person}, redraw) {
  const own = !person || person.owner, sample = services.sample ? 'Sample data. Nothing is really connected.' : '';
  const put = (el, words) => { if (el.textContent !== words) el.textContent = words; };
  let busy = '';   // the block that is being changed right now
  async function change(kind, what, done) {
    if (busy) return false; busy = kind; draw();
    try { await services.change(kind, what); toast(done); return true; } catch (error) { toast(error.message); return false; } finally { busy = ''; draw(); }
  }
  const draw = () => { for (const part of redraw) part(); };

  /* One block: a name, the state in big words, what it means, and maybe a button. The rest opens in a sheet. */
  function tile(kind, name, words, open, button) {
    const big = h('strong', {class: 'what'}), line = h('span'), small = h('small');
    const el = h('section', {class: 'tile', 'data-kind': kind}, h('button', {class: 'hit', 'aria-label': 'Open ' + name, onclick: open}), h('div', {class: 'label'}, h('h2', {}, name), big), h('div', {class: 'says'}, line, small), button);
    redraw.push(() => { const it = services.get(kind), say = words(it, own); put(big, say.big); put(line, say.line); put(small, [services.sample ? 'Sample' : '', say.small].filter(Boolean).join(' · ')); });
    return el;
  }
  /* A sheet that stays up to date while it is open. */
  function live(title, fill, ...body) {
    const box = sheet(title, ...body), part = () => { if (box.isConnected) fill(box); };
    redraw.push(part); box.addEventListener('close', () => { const at = redraw.indexOf(part); if (at >= 0) redraw.splice(at, 1); }); part(); return box;
  }
  const state = () => ({big: h('strong', {class: 'what'}), line: h('p', {}), small: h('p', {})});
  const card = s => h('div', {class: 'card state', role: 'status'}, s.big, s.line, s.small);
  const show = (s, say) => { put(s.big, say.big); put(s.line, say.line); put(s.small, say.small); };
  const usual = it => !['waiting', 'unset', 'unknown'].includes(it.state);
  const notOwner = () => own ? null : h('p', {class: 'lead'}, 'Only the owner can change this.');
  const footnote = words => h('p', {class: 'lead'}, sample ? sample + ' ' + words : words);

  function checks() {
    function open() {
      const s = state(), rows = h('div', {class: 'results'}); let last = '';
      live('Service checks', () => {
        const say = sayChecks(services.get('checks'), own), key = JSON.stringify(say.rows); show(s, say);
        if (key !== last) { last = key; rows.replaceChildren(...say.rows.map(r => h('div', {class: 'result check'}, h('strong', {}, r.name), h('small', {}, r.words + (r.when ? ' · ' + r.when : ''))))); }
      }, card(s), rows, footnote('This comes from your Uptime Kuma status page and can be a minute or two behind. A paused check shows as not checked lately.'));
    }
    return tile('checks', 'Service checks', sayChecks, open);
  }

  function adblock() {
    const pause = minutes => change('adblock', {minutes, seen: 'on'}, 'Ad blocking is paused for ' + minutes + ' min');
    const resume = () => change('adblock', {minutes: 0, seen: services.get('adblock').state}, 'Ad blocking is on');
    const label = it => it.state === 'brief' ? 'Keep it on' : 'Turn on';
    function open() {
      const s = state(), five = h('button', {class: 'b', onclick: () => pause(5)}, 'Pause 5 min'), thirty = h('button', {class: 'b', onclick: () => pause(30)}, 'Pause 30 min'), on = h('button', {class: 'b c', onclick: resume});
      live('Ad blocking', () => {
        const it = services.get('adblock'); show(s, sayAdBlock(it, own)); put(on, busy === 'adblock' ? 'Working…' : label(it));
        five.hidden = thirty.hidden = !own || it.state !== 'on'; on.hidden = !own || !['paused', 'off', 'brief'].includes(it.state); for (const b of [five, thirty, on]) b.disabled = !!busy;
      }, card(s), h('div', {class: 'row start'}, five, thirty, on), notOwner(), footnote('A pause counts for everyone who uses this Pi-hole. Pi-hole turns blocking back on by itself. Some ads and pages can take a moment to change.'));
    }
    const button = own ? h('button', {class: 'b', onclick: () => services.get('adblock').state === 'on' ? open() : resume()}) : null;
    if (button) redraw.push(() => { const it = services.get('adblock'); button.hidden = !usual(it); button.disabled = !!busy; put(button, busy === 'adblock' ? 'Working…' : it.state === 'on' ? 'Pause' : label(it)); });
    return tile('adblock', 'Ad blocking', sayAdBlock, open, button);
  }

  function gamemode() {
    const give = async games => change('gamemode', {games, seen: services.get('gamemode').state}, games ? 'The AI models are paused' : 'The AI models may load again');
    function open() {
      const s = state(), warn = h('p', {class: 'lead'}, 'This stops the AI right away. An answer that is being written breaks off.');
      const games = h('button', {class: 'b danger', onclick: () => give(true)}), ai = h('button', {class: 'b c', onclick: () => give(false)});
      live('Game Mode', () => {
        const it = services.get('gamemode'), working = busy === 'gamemode'; show(s, sayGameMode(it, own)); put(games, working ? 'Working…' : 'Pause the AI for games'); put(ai, working ? 'Working…' : 'Let the AI back');
        warn.hidden = games.hidden = !own || it.state !== 'ai'; ai.hidden = !own || !['games', 'moving'].includes(it.state); games.disabled = ai.disabled = !!busy;
      }, card(s), warn, h('div', {class: 'row start'}, games, ai), notOwner(), footnote('This only pauses the models that llama-swap runs. Another program that uses the graphics card keeps its memory.'));
    }
    const button = own ? h('button', {class: 'b', onclick: () => services.get('gamemode').state === 'ai' ? open() : give(false)}) : null;
    if (button) redraw.push(() => { const it = services.get('gamemode'); button.hidden = !usual(it); button.disabled = !!busy; put(button, busy === 'gamemode' ? 'Working…' : it.state === 'ai' ? 'Play a game' : 'Let the AI back'); });
    return tile('gamemode', 'Game Mode', sayGameMode, open, button);
  }
  return {checks, adblock, gamemode};
}
