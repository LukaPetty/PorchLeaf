/* Themes, the bar and logo colors, corners and names. Saved in this browser only. */
export const THEMES = {
  oled: {name: 'OLED', note: 'True black', dark: true, bg: '#000000'}, slate: {name: 'Slate', note: 'Cool gray', dark: true, bg: '#0f141a'},
  midnight: {name: 'Midnight', note: 'Deep blue', dark: true, bg: '#0b1020'}, forest: {name: 'Forest', note: 'Dark green', dark: true, bg: '#0c1411'},
  terminal: {name: 'Terminal', note: 'Warm amber', dark: true, bg: '#121008'},
  paper: {name: 'Paper', note: 'Clean white', bg: '#f7f7f5'}, lavender: {name: 'Lavender', note: 'Soft violet', bg: '#f6f4fa'},
  rose: {name: 'Rose', note: 'Light pink', bg: '#faf5f6'}, sand: {name: 'Sand', note: 'Warm beige', bg: '#f8f4ec'}
};
export const COLORS = [['Pink', '#ffc4d9'], ['Coral', '#ff7d61'], ['Yellow', '#ffd23f'], ['Green', '#88de90'], ['Sky', '#78c8ff'], ['Violet', '#a992ff'],
  ['Cream', '#f2e0c4'], ['White', '#f6f5f0'], ['Pine', '#1f4a36'], ['Navy', '#24366e'], ['Charcoal', '#3a3a40']];
const DEFAULTS = {mode: 'dark', dark: 'oled', light: 'paper', bar: null, logo: null, corners: 'rounded', assistantName: '', yourName: ''};
const HEX = /^#[0-9a-f]{6}$/, oneOf = (value, list, fallback) => list.includes(value) ? value : fallback;
export function cleanLooks(raw) {
  const r = raw && typeof raw === 'object' ? raw : {}, hex = v => typeof v === 'string' && HEX.test(v.toLowerCase()) ? v.toLowerCase() : null, name = v => typeof v === 'string' ? v.trim().slice(0, 40) : '';
  const themes = dark => Object.keys(THEMES).filter(id => !!THEMES[id].dark === dark);
  return {mode: oneOf(r.mode, ['auto', 'dark', 'light'], 'dark'), dark: oneOf(r.dark, themes(true), 'oled'), light: oneOf(r.light, themes(false), 'paper'),
    bar: hex(r.bar), logo: hex(r.logo), corners: oneOf(r.corners, ['sharp', 'rounded'], 'rounded'), assistantName: name(r.assistantName), yourName: name(r.yourName)};
}
/* How bright a color is, and which text color reads best on it (the WCAG contrast rule). */
function bright(hex) {
  const n = parseInt(hex.slice(1), 16), [r, g, b] = [n >> 16 & 255, n >> 8 & 255, n & 255].map(x => (x /= 255) <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4);
  return .2126 * r + .7152 * g + .0722 * b;
}
export function contrast(a, b) { const x = bright(a), y = bright(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); }
export function inkOn(hex) { const dark = contrast(hex, '#17130a'); return dark >= 4.5 ? '#17130a' : contrast(hex, '#ffffff') >= contrast(hex, '#000000') ? '#ffffff' : '#000000'; }

export function createLooks(storage, config) {
  let now = DEFAULTS; const system = matchMedia('(prefers-color-scheme: dark)'), root = document.documentElement;
  const read = () => { try { now = cleanLooks(JSON.parse(storage.get('looks') || '{}')); } catch { now = DEFAULTS; } };
  const theme = () => now.mode === 'light' || now.mode === 'auto' && !system.matches ? now.light : now.dark;
  const set = (name, value) => value ? root.style.setProperty(name, value) : root.style.removeProperty(name);
  const looks = {
    get: () => now, theme,
    assistant: () => now.assistantName || config.assistantName || 'PorchLeaf', you: () => now.yourName || config.yourName || '',
    apply() {
      const id = theme(), bg = THEMES[id].bg;
      root.dataset.theme = id; root.dataset.corners = now.corners; root.style.colorScheme = THEMES[id].dark ? 'dark' : 'light';
      const ink = now.bar && inkOn(now.bar);
      set('--bar', now.bar); set('--bar-ink', ink); set('--bar-inv', ink && (ink === '#ffffff' ? '#17130a' : '#ffffff'));
      /* a bar close to the page color gets a thin edge, so buttons and the current tab keep their shape */
      set('--bar-line', now.bar && contrast(now.bar, bg) < (THEMES[id].dark ? 2.2 : 1.3) ? 'color-mix(in srgb,' + ink + ' 45%,transparent)' : null);
      set('--logo', now.logo); set('--logo-page', now.logo && contrast(now.logo, bg) >= 2 ? now.logo : null);
      document.querySelector('meta[name=theme-color]')?.setAttribute('content', bg);
    },
    change(fields) { const next = cleanLooks({...now, ...fields}); storage.set('looks', JSON.stringify(next)); now = next; looks.apply(); },
    reload() { read(); looks.apply(); }
  };
  system.addEventListener('change', () => looks.apply());
  looks.reload(); return looks;
}
