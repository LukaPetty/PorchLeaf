/* Turns an AI's answer into plain page elements: paragraphs, headings, bold, lists and code. The answer is a stranger's text,
   so nothing in it ever becomes HTML, a picture or a link you can tap. What isn't understood stays as it was written. */
const FENCE = /^ {0,3}(`{3,}|~{3,})[^`]*$/, HEADING = /^ {0,3}(#{1,6}) +(.+?) *#*$/, ITEM = /^( *)([-*+•]|\d{1,4}[.)]) +(\S.*)$/, RULE = /^ {0,3}([-*_])( *\1){2,} *$/, QUOTE = /^ {0,3}> ?(.*)$/, TABLE = /^ *\|.*\| *$/;

/* [{kind, text}] or, for a list, {kind: 'list', items: [{mark, depth, text}]} */
export function blocks(words) {
  const out = []; let open = null, fence = '';
  const add = (kind, text) => { if (open?.kind === kind) open.text += '\n' + text; else out.push(open = {kind, text}); };
  for (const line of words.replace(/\t/g, '    ').split('\n')) {
    if (fence) { const end = line.trim(); if (end.length >= fence.length && end[0] === fence[0] && end === fence[0].repeat(end.length)) { fence = ''; open = null; } else { open.text += (open.started ? '\n' : '') + line; open.started = true; } continue; }
    const short = line.length < 2000; let m;
    if (short && (m = FENCE.exec(line))) { fence = m[1]; out.push(open = {kind: 'code', text: '', started: false}); continue; }
    if (!line.trim()) { if (open?.kind === 'list') open.gap = true; else open = null; continue; }
    if (short && RULE.test(line)) { out.push({kind: 'line', text: ''}); open = null; continue; }
    if (short && (m = HEADING.exec(line))) { out.push({kind: 'heading', text: m[2]}); open = null; continue; }
    if (short && (m = ITEM.exec(line))) {
      if (open?.kind !== 'list') out.push(open = {kind: 'list', items: []});
      open.gap = false; open.items.push({mark: /\d/.test(m[2]) ? m[2].slice(0, -1) + '.' : '•', depth: Math.min(3, Math.floor(m[1].length / 2)), text: m[3]}); continue;
    }
    if (open?.kind === 'list' && (!open.gap || line.startsWith('  '))) { open.items.at(-1).text += '\n' + line.trim(); open.gap = false; continue; }
    if (open?.kind === 'list') open = null;
    if (TABLE.test(line)) add('table', line.trim()); else if (short && (m = QUOTE.exec(line))) add('quote', m[1]); else add('text', line);
  }
  return out;
}
/* [[kind, text], ...] with kind '' for plain words, 'code' or 'strong'. */
export function pieces(text) {
  const out = []; let at = 0, plain = 0; const none = {};
  const put = (kind, from, to) => { if (to > from) out.push([kind, text.slice(from, to)]); };
  while (at < text.length) {
    const mark = text[at] === '`' ? '`' : text.startsWith('**', at) ? '**' : '';
    if (!mark || none[mark]) { at++; continue; }
    const end = text.indexOf(mark, at + mark.length); if (end < 0) { none[mark] = true; continue; }
    if (end === at + mark.length || mark === '**' && (/\s/.test(text[at + 2]) || /\s/.test(text[end - 1]))) { at += mark.length; continue; }
    put('', plain, at); put(mark === '`' ? 'code' : 'strong', at + mark.length, end); at = plain = end + mark.length;
  }
  put('', plain, text.length); return out;
}
const el = (tag, cls, ...kids) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...kids); return e; };
const inline = text => pieces(text).map(([kind, words]) => kind ? el(kind, '', words) : words);
function draw(b) {
  if (b.kind === 'code' || b.kind === 'table') { const pre = el('pre', '', el('code', '', b.text)); pre.tabIndex = 0; pre.setAttribute('role', 'region'); pre.setAttribute('aria-label', b.kind === 'code' ? 'Code' : 'Table'); return pre; }
  if (b.kind === 'list') return el('ul', 'points', ...b.items.map(i => el('li', 'in' + i.depth, el('span', 'mark', i.mark), el('span', '', ...inline(i.text)))));
  if (b.kind === 'line') return el('hr', '');
  return b.kind === 'heading' ? el('h3', '', ...inline(b.text)) : el(b.kind === 'quote' ? 'blockquote' : 'p', '', ...inline(b.text));
}
/* Draws the words into an element. While an answer grows, the parts that didn't change keep their place, so a selection survives. */
export function drawWords(into, words) {
  const now = blocks(words), kept = into._blocks || [], marks = now.map(b => JSON.stringify(b)); let same = 0;
  while (same < marks.length && marks[same] === kept[same]) same++;
  while (into.childNodes.length > same) into.lastChild.remove();
  into.append(...now.slice(same).map(draw)); into._blocks = marks;
}
