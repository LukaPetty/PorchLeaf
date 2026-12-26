/* Reads what someone typed: "2 bags rice, foil" as list items, and "Call Alex tomorrow at 5pm" as a reminder.
   This is ordinary code, not AI, so the same words always give the same answer. What was understood is shown before it is saved. */
let now = () => new Date();
export const setNow = fn => { now = fn || (() => new Date()); };   // the tests use a fixed day
export const today = () => now();
export const cap = text => text ? text[0].toUpperCase() + text.slice(1) : text;

/* ---------- A list: "2 bags rice, foil" ---------- */
const NUMBERS = {two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10};
const UNITS = 'bags?|boxe?s?|lbs?|pounds?|oz|ounces?|packs?|packages?|gallons?|quarts?|cans?|jars?|bottles?|cartons?|bunch(?:es)?|loa(?:f|ves)|rolls?|dozen|heads?|cups?|tubs?|cases?';
export function readItem(raw) {
  const text = raw.trim().replace(/\s+/g, ' ');
  const m = text.match(new RegExp('^(\\d{1,3}|' + Object.keys(NUMBERS).join('|') + ')\\s+(?:x\\s+)?(?:(' + UNITS + ')\\s+)?(?:of\\s+)?(.+)$', 'i'))
    || text.match(new RegExp('^(an?)\\s+(' + UNITS + ')\\s+(?:of\\s+)?(.+)$', 'i'));
  if (!m) return {title: cap(text), quantity: '', raw: text};
  const n = /^an?$/i.test(m[1]) ? 1 : NUMBERS[m[1].toLowerCase()] || +m[1];
  return {title: cap(m[3]), quantity: (n + ' ' + (m[2] || '').toLowerCase()).trim(), raw: text};
}
/* "and" splits only when it is clearly a list: after a comma, or when either side has an amount. Things that belong
   together, like mac and cheese, stay one thing. What was understood is always shown before it is saved. */
const PAIRS = /\b(mac(?:aroni)? and cheese|peanut butter and jelly|salt and pepper|half and half|bread and butter|chips and (?:dip|salsa)|fish and chips|cookies and cream|sweet and sour|bed bath and beyond|oil and vinegar|pork and beans|franks and beans|rice and beans|shampoo and conditioner)\b/gi;
export function readItems(text, joinAnd) {
  const out = [], commas = text.replace(PAIRS, m => m.replace(/ and /i, ' \u0001 ')).split(/[,\n;]+/).map(s => s.trim()).filter(Boolean);
  commas.forEach((part, i) => {
    part = part.replace(/^and\s+/i, '');
    const bits = part.split(/\s+and\s+/i), numbered = new RegExp('^(\\d|an?\\s+(?:' + UNITS + ')\\b|' + Object.keys(NUMBERS).join('\\b|') + '\\b)', 'i');
    const list = bits.length > 1 && !joinAnd && (commas.length > 1 && i === commas.length - 1 || bits.some(b => numbered.test(b)));
    out.push(...(list ? bits : [part]));
  });
  return out.filter(Boolean).slice(0, 25).map(s => readItem(s.replace(/\u0001/g, 'and')));
}

/* ---------- Reading a time: "Call Mom tomorrow at 5pm" ---------- */
const DAYS = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'];
const MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
export const midnight = (day = 0) => { const d = now(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() + day); return d; };
export const minutesNow = () => { const d = now(); return d.getHours() * 60 + d.getMinutes(); };
export const dayOf = date => Math.round((new Date(date.getFullYear(), date.getMonth(), date.getDate(), 12) - midnight().setHours(12)) / 86400000);
export function readWhen(text) {
  let t = ' ' + text.replace(/\s+/g, ' ') + ' ', day = null, min = null, repeat = '', note = '';
  const at0 = minutesNow(), today = now().getDay();
  const cut = (re, use) => { const m = t.match(re); if (m && use(m) !== false) t = t.replace(m[0], ' '); };
  const names = DAYS.join('|');
  cut(/\s(?:every (?:other \w+|month|year|weekday|weekend|\d+ \w+)|monthly|yearly|on weekdays)(?=\s)/i, m => { note = 'Reminders can repeat daily or weekly, not “' + m[0].trim() + '”.'; });
  cut(/\s(?:every ?day|daily|every (?:morning|evening|night))(?=\s)/i, m => { repeat = 'daily'; if (/morning/i.test(m[0])) min = 540; else if (/evening|night/i.test(m[0])) min = 1200; });
  cut(new RegExp('\\s(?:every|each) (' + names + ')s?(?=\\s)', 'i'), m => { repeat = 'weekly'; day = (DAYS.indexOf(m[1].toLowerCase()) - today + 7) % 7; });
  cut(/\s(?:every week|weekly)(?=\s)/i, () => { repeat = 'weekly'; });
  cut(/\sin (?:(\d{1,3})|an?|half an) ?(min(?:ute)?s?|h(?:ou)?rs?|days?|weeks?)(?=\s)/i, m => {
    const n = m[1] ? +m[1] : /half/i.test(m[0]) ? .5 : 1, u = m[2][0].toLowerCase();
    if (u === 'd' || u === 'w') { day = n * (u === 'w' ? 7 : 1); return; }
    const v = at0 + n * (u === 'h' ? 60 : 1); day = Math.floor(v / 1440); min = Math.round(v % 1440);
  });
  cut(/\s(?:at |by |@ ?)?(\d{1,2})(?::(\d\d))? ?([ap])\.?m\.?(?=\s)/i, m => { if (+m[1] > 12 || !+m[1] || +(m[2] || 0) > 59) return false; min = (m[1] % 12 + (/p/i.test(m[3]) ? 12 : 0)) * 60 + +(m[2] || 0); });
  if (min === null) cut(/\s(?:at|by|@) ?(\d{1,2})(?::(\d\d))?(?=\s)/i, m => { let hr = +m[1]; if (hr > 23 || +(m[2] || 0) > 59) return false; if (hr && hr < 8) hr += 12; min = hr * 60 + +(m[2] || 0); });
  cut(/\s(?:at )?noon(?=\s)/i, () => { min = 720; });
  cut(/\s(?:at )?midnight(?=\s)/i, () => { min = 0; if (day === null) day = 1; });
  cut(/\stomorrow(?=\s)/i, () => { day = 1; }); cut(/\stoday(?=\s)/i, () => { day = 0; });
  cut(/\stonight(?=\s)/i, () => { day = 0; if (min === null) min = 1200; else if (min < 720 && min >= 60) min += 720; });
  cut(/\s(?:this |in the |on )?(morning|afternoon|evening)(?=\s)/i, m => { if (min === null) min = {m: 540, a: 900, e: 1080}[m[1][0].toLowerCase()]; });
  cut(new RegExp('\\s(?:on |next |this )?(' + names + ')(?=\\s)', 'i'), m => { day = (DAYS.indexOf(m[1].toLowerCase()) - today + 7) % 7 || 7; });
  const dated = (mo, d) => { const at = new Date(midnight().getFullYear(), mo, d); if (at.getMonth() !== mo) return false; if (at < midnight()) at.setFullYear(at.getFullYear() + 1); day = dayOf(at); };
  cut(new RegExp('\\s(?:on )?(' + MONTHS.join('|') + ')[a-z]* (\\d{1,2})(?:st|nd|rd|th)?(?=\\s)', 'i'), m => dated(MONTHS.indexOf(m[1].toLowerCase()), +m[2]));
  cut(/\s(?:on )?(\d{1,2})\/(\d{1,2})(?=\s)/, m => +m[1] < 13 && +m[1] ? dated(m[1] - 1, +m[2]) : false);
  if (day === 0 && repeat === 'weekly' && min !== null && min <= at0) day = 7;   // this week's has passed
  return {title: cap(t.replace(/^\s*(?:please )?remind me (?:to|about) /i, ' ').replace(/\s+/g, ' ').replace(/\s+([,.!?])/g, '$1').trim().replace(/[,\s]+$/, '')), day, min, repeat, note};
}
export const clock = m => new Date(2000, 0, 1, Math.floor(m / 60), m % 60).toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'});
export function dayName(day) {
  if (day === 0) return 'Today'; if (day === 1) return 'Tomorrow';
  return midnight(day).toLocaleDateString([], day > 0 && day < 7 ? {weekday: 'long'} : {weekday: 'short', month: 'short', day: 'numeric'});
}
export function soon() { const v = Math.ceil((minutesNow() + 30) / 15) * 15; return v > 1425 ? {day: 1, min: 540} : {day: 0, min: v}; }
/* The day and time to start from when only some of it was said. */
export function startAt(w) {
  const s = soon(), v = {min: w.min ?? (w.day ? 540 : s.min), day: w.day ?? (w.min !== null ? (w.min > minutesNow() ? 0 : 1) : s.day), repeat: w.repeat};
  if (w.min === null && w.day === 0 && s.day) v.min = 1425;
  return v;
}
export const dateOf = w => { const d = midnight(w.day); d.setHours(Math.floor(w.min / 60), w.min % 60); return d; };
