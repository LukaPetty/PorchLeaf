"""Opens the dashboard in a real browser and uses it like a person would. Needs Python with Playwright and its browsers.
   python3 tests/browser.py [chromium|webkit] [folder for pictures]"""
import functools, http.server, re, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
ENGINE = sys.argv[1] if len(sys.argv) > 1 else 'chromium'
SHOTS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
class Quiet(http.server.SimpleHTTPRequestHandler):
    swap = {}
    def log_message(self, *a): pass
    def do_GET(self):
        body = self.swap.get(self.path.split('?')[0])
        if body is None: return super().do_GET()
        self.send_response(200); self.send_header('Content-Type', 'text/javascript'); self.end_headers(); self.wfile.write(body.encode())
server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{server.server_port}/'
PAGES = ['home', 'chat', 'security', 'lists', 'reminders', 'style']
done, bad = 0, []
def check(name, ok, extra=''):
    global done
    done += 1
    if not ok: bad.append(name); print('FAIL', name, extra)

def open_page(browser, size='phone', page='home', **more):
    options = dict(viewport={'width': 402, 'height': 874}, device_scale_factor=2, has_touch=True, is_mobile=ENGINE == 'chromium') if size == 'phone' else dict(viewport={'width': 320, 'height': 640}) if size == 'small' else dict(viewport={'width': 1280, 'height': 860}, device_scale_factor=2)
    ctx = browser.new_context(reduced_motion=more.pop('motion', 'reduce'), locale='en-US', timezone_id='UTC', **options, **more)
    p = ctx.new_page(); p.problems = []
    p.on('console', lambda m: p.problems.append(m.text) if m.type in ('error', 'warning') else None)
    p.on('pageerror', lambda e: p.problems.append(str(e)))
    p.on('request', lambda r: p.problems.append('outside request ' + r.url) if not r.url.startswith((URL, 'data:', 'blob:')) else None)
    go(p, page); return ctx, p
def go(p, page):
    p.goto(URL + '#' + page); p.wait_for_selector('main h1'); p.evaluate('document.fonts.ready'); p.wait_for_timeout(120)
FLOWS = """() => { const w = document.documentElement.clientWidth, out = [];
  if (document.documentElement.scrollWidth > w) out.push('page is wider than the screen');
  for (const e of document.querySelectorAll('main *, nav *, dialog *')) { if (!e.checkVisibility() || e.closest('svg,.cams,.tabs,.days,.rs,.blob')) continue; const r = e.getBoundingClientRect(); if (r.width && (r.right > w + 1 || r.left < -1)) out.push(e.tagName + '.' + e.className + ' leaves the screen'); }
  for (const e of document.querySelectorAll('button, a, h1, h2, strong')) { if (e.checkVisibility() && !e.closest('.tabs,.blob,.says,.few') && e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).display !== 'inline' && getComputedStyle(e).overflow !== 'visible') out.push('cut off: ' + e.textContent.slice(0, 30)); }
  return out.slice(0, 5); }"""
SMALL = """() => [...document.querySelectorAll('button, a, input')].filter(e => e.checkVisibility()).filter(e => { const r = e.getBoundingClientRect(); return r.width < 39.5 || r.height < 39.5 }).map(e => (e.getAttribute('aria-label') || e.textContent || e.type) + ' ' + Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height)).slice(0, 6)"""
NAMELESS = """() => [...document.querySelectorAll('button, a, input')].filter(e => e.checkVisibility() && !(e.getAttribute('aria-label') || e.textContent.trim() || e.labels?.[0]?.textContent.trim())).map(e => e.outerHTML.slice(0, 90))"""
WEAK = """() => { const c = document.createElement('canvas').getContext('2d', {willReadFrequently: true}); const px = v => { c.clearRect(0,0,1,1); c.fillStyle = '#000'; c.fillStyle = v; c.fillRect(0,0,1,1); return [...c.getImageData(0,0,1,1).data]; };
  const L = ([r,g,b]) => { const f = x => (x/=255) <= .03928 ? x/12.92 : ((x+.055)/1.055)**2.4; return .2126*f(r)+.7152*f(g)+.0722*f(b); }; const out = [];
  const back = e => { for (; e; e = e.parentElement) { if (e.matches?.('.seg > [aria-pressed=true], .nav > [aria-current=page]')) { const b = e.parentElement.querySelector('.blob'); return px(getComputedStyle(b).backgroundColor); } const v = px(getComputedStyle(e).backgroundColor); if (v[3] > 250) return v; } return px(getComputedStyle(document.documentElement).backgroundColor); };
  for (const e of document.querySelectorAll('main *, nav *, dialog *')) { if (![...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()) || !e.checkVisibility() || e.closest('svg,:disabled')) continue; const a = L(px(getComputedStyle(e).color)), b = L(back(e)), k = (Math.max(a,b)+.05)/(Math.min(a,b)+.05); if (k < 4.5) out.push(e.textContent.slice(0,25) + ' ' + k.toFixed(2)); } return out.slice(0, 5); }"""
def sound(p, name, small=True):
    for what, js in [('fits', FLOWS), ('named', NAMELESS), ('readable', WEAK)] + ([('big enough to tap', SMALL)] if small else []):
        found = p.evaluate(js); check(f'{name}: {what}', not found, found)
def shot(p, name):
    if SHOTS: SHOTS.mkdir(parents=True, exist_ok=True); p.screenshot(path=str(SHOTS / (name + '.png')))
def type_in(p, text): p.locator('.type form>input').fill(text); p.wait_for_timeout(60)
def count(p, sel): return p.locator(sel).count()
def toast(p): return p.locator('.fl-toast.on span').inner_text()

with sync_playwright() as pw:
    b = getattr(pw, ENGINE).launch()
    # every page, three sizes, dark and light
    for size in ('phone', 'computer', 'small'):
        for look in ('dark', 'light'):
            ctx, p = open_page(b, size)
            p.evaluate("look => localStorage.setItem('porchleaf:looks', JSON.stringify({mode: look}))", look); p.reload()
            for page in PAGES:
                go(p, page); check(f'{size} {look} {page} opens', p.evaluate('document.body.dataset.page') == page); check(f'{size} {look} {page} has its colored head', p.evaluate("(() => { const e = document.querySelector('.head'), b = document.querySelector('.nav .blob'); return getComputedStyle(e).backgroundColor === getComputedStyle(b).backgroundColor && e.offsetHeight >= 92; })()")); sound(p, f'{size} {look} {page}'); shot(p, f'{size}-{look}-{page}')
            check(f'{size} {look}: no errors', not p.problems, p.problems); ctx.close()
    # all nine themes stay readable
    ctx, p = open_page(b)
    for i, theme in enumerate(['oled', 'slate', 'midnight', 'forest', 'terminal', 'paper', 'lavender', 'rose', 'sand']):
        p.evaluate("([t, l]) => localStorage.setItem('porchleaf:looks', JSON.stringify({mode: l, [l]: t}))", [theme, 'dark' if i < 5 else 'light']); p.reload()
        for page in PAGES: go(p, page); check(f'{theme} {page} readable', not p.evaluate(WEAK), p.evaluate(WEAK))
        check(theme + ' is on', p.evaluate('document.documentElement.dataset.theme') == theme)
    ctx.close()

    # Lists
    ctx, p = open_page(b, page='lists'); rows = '.slab[aria-label="To do"]>li'
    n = count(p, rows); type_in(p, '2 bags rice, foil and mac and cheese'); check('lists: shows what it understood', p.locator('.bits .bit').all_inner_texts()[:2] == ['Rice2 bags', 'Foil'] or 'Rice' in p.locator('.bits').inner_text(), p.locator('.bits').inner_text()); shot(p, 'x-lists-typing')
    p.keyboard.press('Enter'); p.wait_for_timeout(150); check('lists: adds', count(p, rows) == n + 3, count(p, rows)); p.locator('.fl-toast button').click(); p.wait_for_timeout(150); check('lists: undo add', count(p, rows) == n)
    p.locator(rows).first.locator('.ck').click(); p.wait_for_timeout(200); check('lists: finish', count(p, rows) == n - 1 and 'done' in toast(p)); p.reload(); p.wait_for_selector(rows); check('lists: finish survives a reload', count(p, rows) == n - 1)
    p.get_by_role('button', name=re.compile('^2 done')).click(); p.locator('.slab[aria-label=Done] .ck').first.click(); p.wait_for_timeout(200); check('lists: put back', count(p, rows) == n)
    row = p.locator(rows).nth(1); row.locator('.t').click(); row.get_by_label('More', exact=True).click(); row.get_by_label('Add a note').fill('<b>bold</b><img src=x onerror="window.hacked=1">'); p.wait_for_timeout(900)
    check('lists: note is only text', '<b>bold</b>' in row.locator('.t small').inner_text() and p.evaluate('window.hacked') is None and count(p, 'main img, main .t b') == 0); sound(p, 'lists open row'); shot(p, 'x-lists-open'); p.reload(); p.wait_for_selector(rows); check('lists: note survives a reload', '<b>bold</b>' in p.locator(rows).nth(1).inner_text())
    row = p.locator(rows).nth(1); row.locator('.t').click(); row.get_by_role('button', name='Remove').click(); p.wait_for_timeout(200); check('lists: remove', count(p, rows) == n - 1); p.locator('.fl-toast button').click(); p.wait_for_timeout(150); check('lists: undo remove', count(p, rows) == n)
    box = p.locator(rows).first.locator('.t').bounding_box(); y = box['y'] + 30; p.mouse.move(120, y); p.mouse.down(); p.mouse.move(200, y, steps=4); p.mouse.move(330, y, steps=6); p.mouse.up(); p.wait_for_timeout(300); check('lists: swipe finishes', count(p, rows) == n - 1, count(p, rows))
    p.get_by_role('button', name='Errands').click(); p.wait_for_timeout(100); check('lists: other list', count(p, rows) == 2)
    p.locator(rows).first.locator('.t').click(); p.locator(rows).first.get_by_role('button', name='Remove').click(); p.wait_for_timeout(200); p.get_by_role('button', name='1 in Trash').click(); p.get_by_role('button', name='Empty Trash').click(); p.get_by_role('button', name='Delete these for good?').click(); p.wait_for_timeout(150); check('lists: empty trash asks, then empties', not p.get_by_role('button', name='1 in Trash').is_visible())
    type_in(p, 'x' * 1500); p.keyboard.press('Enter'); check('lists: too long is refused', 'too long' in toast(p)); check('lists: long text fits', not p.evaluate(FLOWS), p.evaluate(FLOWS))
    type_in(p, 'w' * 200); p.keyboard.press('Enter'); p.wait_for_timeout(150); check('lists: a 200-letter word fits', not p.evaluate(FLOWS), p.evaluate(FLOWS)); check('lists: no errors', not p.problems, p.problems); ctx.close()

    # Reminders
    ctx, p = open_page(b, page='reminders'); rows = '.slab[aria-label="Coming up"]>li'; n = count(p, rows)
    type_in(p, 'Call <i>Alex</i> tomorrow at 5pm'); check('reminders: understood', 'Tomorrow, 5:00' in p.locator('.type .bit.h').inner_text(), p.locator('.type').inner_text()); sound(p, 'reminders typing'); shot(p, 'x-reminders-typing')
    p.keyboard.press('Enter'); p.wait_for_timeout(150); check('reminders: added as text', count(p, rows) == n + 1 and 'Call <i>Alex</i>' in p.locator('main').inner_text() and count(p, 'main .t i') == 0); p.reload(); p.wait_for_selector(rows); check('reminders: survives a reload', count(p, rows) == n + 1)
    row = p.locator(rows, has_text='Alex'); row.locator('.t').click(); row.locator('.days .b').nth(3).click(); row.get_by_label('Time', exact=True).fill('08:30'); row.get_by_role('button', name='Save').click(); p.wait_for_timeout(200); check('reminders: new time saved', '8:30' in p.locator(rows, has_text='Alex').locator('.t').inner_text(), p.locator(rows, has_text='Alex').locator('.t').inner_text())
    old = p.locator(rows, has_text='Trash to').locator('small').inner_text(); p.locator(rows, has_text='Trash to').locator('.ck').click(); p.wait_for_timeout(250); check('reminders: a weekly one moves on', count(p, rows) == n + 1 and p.locator(rows, has_text='Trash to').locator('small').inner_text() != old)
    p.locator(rows, has_text='Water').locator('.ck').click(); p.wait_for_timeout(250); check('reminders: finish', count(p, rows) == n); p.locator('.fl-toast button').click(); p.wait_for_timeout(150); check('reminders: undo', count(p, rows) == n + 1)
    type_in(p, 'Old thing today at 12:01am'); p.keyboard.press('Enter'); p.wait_for_timeout(100); check('reminders: a past time is refused', 'passed' in p.locator('body').inner_text()); check('reminders: no errors', not p.problems, p.problems); ctx.close()

    # Home
    ctx, p = open_page(b); tick = p.locator('.tick').first; tick.click(); p.wait_for_timeout(120); check('home: tick stays in place', p.locator('.tick').first.get_attribute('aria-pressed') == 'true'); p.locator('.tick').first.click(); p.wait_for_timeout(120); check('home: untick', p.locator('.tick').first.get_attribute('aria-pressed') == 'false')
    first = p.locator('.tile[data-kind=calendar]').inner_text(); p.get_by_label('Next day').click(); check('home: next day', p.locator('.tile[data-kind=calendar]').inner_text() != first); temp = p.locator('.temp .n').inner_text(); p.get_by_label('Next hour').click(); check('home: next hour', p.locator('.temp .n').inner_text() != temp)
    for label in ('Open the week', 'Open the hours'): p.locator(f'[aria-label^="{label}"]').click(position={'x': 40, 'y': 90}); check('home: ' + label, p.locator('dialog').is_visible()); sound(p, 'home ' + label); shot(p, 'x-home-' + label[-5:].strip()); p.keyboard.press('Escape'); p.wait_for_timeout(80)
    check('home: bell counts', p.locator('.bell-count').is_visible()); p.locator('.bell').click(); sound(p, 'home alerts'); shot(p, 'x-home-alerts'); check('home: alerts listed', count(p, '.result') >= 3); p.keyboard.press('Escape'); p.wait_for_timeout(100); check('home: read alerts stay read', not p.locator('.bell-count').is_visible()); p.reload(); p.wait_for_selector('.tile'); check('home: also after a reload', not p.locator('.bell-count').is_visible())
    name = p.locator('.camera-labels .pill').first.inner_text(); p.get_by_label('Show the next picture').click(position={'x': 60, 'y': 60}); check('home: next picture', p.locator('.camera-labels .pill').first.inner_text() != name)
    type_in(p, '3 lemons and honey'); shot(p, 'x-home-typing'); sound(p, 'home typing'); p.get_by_role('button', name='Add to list').click(); p.wait_for_timeout(80); sound(p, 'home adding'); p.get_by_role('button', name='Add to Shopping').click(); p.wait_for_timeout(120); check('home: adds to the list', '2 things added' in toast(p), toast(p))
    type_in(p, 'Stretch tomorrow at 7am'); p.get_by_role('button', name='Remind me').click(); p.wait_for_timeout(80); sound(p, 'home remind'); shot(p, 'x-home-remind'); p.get_by_role('button', name='Set reminder').click(); p.wait_for_timeout(120); check('home: sets a reminder', 'Stretch' in toast(p) and '7:00' in toast(p), toast(p))
    type_in(p, 'lemons'); p.get_by_role('button', name='Find').click(); check('home: finds', 'Lemons' in p.locator('.results').inner_text()); p.locator('button.result').first.click(); p.wait_for_timeout(200); check('home: opens what it found', p.url.endswith('#lists') and 'Lemons' in p.locator('main').inner_text())
    go(p, 'home'); p.locator('.tile[data-kind=reminders] .b').click(); p.wait_for_timeout(120); check('home: reminder done', 'done' in toast(p)); type_in(p, 'What are my reminders?'); p.keyboard.press('Enter'); p.wait_for_timeout(200); check('home: asking opens the demo chat', p.url.endswith('#chat') and 'coming up' in p.locator('main').inner_text())
    p.go_back(); p.wait_for_timeout(150); check('the Back button works', p.evaluate('document.body.dataset.page') == 'home'); check('home: no errors', not p.problems, p.problems); ctx.close()

    # Chat
    ctx, p = open_page(b, page='chat'); check('chat says it is a demo', 'No AI is connected' in p.locator('main').inner_text())
    for q, want in [('What’s next today?', 'Next up'), ('What’s the weather?', '55'), ('Add oat milk to the list', 'Added to Shopping'), ('add oat milk to the list', 'already'), ('Remind me to call Alex tomorrow at 5pm', 'Reminder set'), ('what is on my errands list', 'Errands'), ('anyone at the gate?', 'drawing'), ('<img src=x onerror="window.hacked=1">', 'only knows a few')]:
        type_in(p, q); p.keyboard.press('Enter'); p.wait_for_timeout(150); check('chat: ' + q, want in p.locator('.talk section').first.inner_text(), p.locator('.talk section').first.inner_text())
    check('chat: HTML stays text', p.evaluate('window.hacked') is None and count(p, 'main img') == 0); sound(p, 'chat talking'); shot(p, 'x-chat-talking'); p.get_by_label('Start over').click(); check('chat: start over', count(p, '.talk section') == 0); check('chat: no errors', not p.problems, p.problems); ctx.close()

    # Security
    ctx, p = open_page(b, page='security'); check('security says it is not real', 'not a security system' in p.locator('main').inner_text()); p.locator('.cam').first.click(); sound(p, 'security camera'); title = p.locator('dialog .lead').inner_text(); p.get_by_label('Next camera').click(); check('security: next camera', p.locator('dialog .lead').inner_text() != title); p.get_by_label('Close').click(); p.wait_for_timeout(60)
    p.get_by_role('button', name='Play the latest').click(); check('security: plays', '6:49' in p.locator('dialog').inner_text()); sound(p, 'security event'); shot(p, 'x-security-event'); p.get_by_label('Earlier event').last.click(); check('security: earlier event', '4:22' in p.locator('dialog').inner_text()); p.keyboard.press('Escape'); p.wait_for_timeout(80)
    p.locator('.scrub').focus(); p.keyboard.press('ArrowLeft'); check('security: arrow keys move', '1:05' in p.locator('.scrub b').inner_text(), p.locator('.scrub b').inner_text()); p.get_by_role('button', name='Animals 1').click(); check('security: filter', count(p, '.event') == 1); p.get_by_role('button', name='All', exact=True).click()
    p.get_by_role('button', name=re.compile('^Away')).click(); p.wait_for_timeout(120); check('security: mode changes the alerts', p.locator('.event em').all_inner_texts() == ['Alert'] * 5 and 'Away' in p.locator('.head').inner_text()); p.reload(); p.wait_for_selector('.event'); check('security: mode survives a reload', 'Away' in p.locator('.head').inner_text()); check('security: no errors', not p.problems, p.problems); ctx.close()

    # Settings
    ctx, p = open_page(b, page='style'); p.locator('.dot[aria-label=Pine]').click(); p.locator('.theme[data-id=sand]').click(); p.get_by_role('button', name='Sharp').click(); p.get_by_label('Your name').fill('<u>Alex</u>'); p.get_by_label('Your name').press('Enter'); p.get_by_label('Assistant’s name').fill('Fern'); p.get_by_label('Assistant’s name').press('Enter'); p.wait_for_timeout(100); sound(p, 'settings changed'); shot(p, 'x-settings-changed')
    p.reload(); go(p, 'home'); check('settings: looks and names survive a reload', p.evaluate("[document.documentElement.dataset.theme, document.documentElement.dataset.corners, getComputedStyle(document.documentElement).getPropertyValue('--bar')]") == ['sand', 'sharp', '#1f4a36'] and '<u>Alex</u>' in p.locator('h1').inner_text() and p.title() == 'Fern'); sound(p, 'home with a dark bar on a light page'); shot(p, 'x-home-changed')
    for color in ('#ffffff', '#000000', '#808080', '#ff0000'): p.evaluate("c => localStorage.setItem('porchleaf:looks', JSON.stringify({bar: c, logo: c}))", color); p.reload(); p.wait_for_selector('.tile'); check('bar color ' + color + ' readable', not p.evaluate(WEAK), p.evaluate(WEAK))
    go(p, 'lists'); type_in(p, 'zebra'); p.keyboard.press('Enter'); p.wait_for_timeout(100); go(p, 'style'); p.get_by_role('button', name='Start over').click(); sound(p, 'start over'); p.get_by_role('button', name='Data and looks').click(); p.wait_for_timeout(200); check('settings: start over', p.evaluate('document.documentElement.dataset.theme') == 'oled' and p.evaluate("Object.keys(localStorage).length") == 0); go(p, 'lists'); check('settings: sample is back', 'Zebra' not in p.locator('main').inner_text()); check('settings: no errors', not p.problems, p.problems)
    # two tabs at once
    q = ctx.new_page(); q.goto(URL + '#lists'); q.wait_for_selector('.type'); type_in(q, 'from the other tab'); q.keyboard.press('Enter'); p.wait_for_timeout(300); check('another tab’s change shows here', 'From the other tab' in p.locator('main').inner_text()); type_in(p, 'and from this one'); p.keyboard.press('Enter'); q.wait_for_timeout(300); check('neither tab loses a change', all(t in q.locator('main').inner_text() for t in ('From the other tab', 'rom this one')), q.locator('main').inner_text()); ctx.close()

    # with movement on, and the keyboard only
    ctx, p = open_page(b, motion='no-preference')
    for tab in ('Lists', 'Security', 'Chat', 'Settings', 'Home', 'Lists', 'Home'): p.locator('.nav a', has_text=tab).click(); p.wait_for_timeout(700)
    check('movement: tabs work', p.evaluate('document.body.dataset.page') == 'home'); p.locator('.tile[data-kind=lists] .hit').click(position={'x': 120, 'y': 12}); p.wait_for_timeout(700); check('movement: a tile opens its page', p.url.endswith('#lists')); p.locator('.slab .ck').first.click(); p.wait_for_timeout(1500); check('movement: finish', 'Milk' not in p.locator('.slab').first.inner_text()); check('movement: no errors', not p.problems, p.problems); ctx.close()
    ctx, p = open_page(b, 'computer'); seen = set()
    for _ in range(40): p.keyboard.press('Tab'); seen.add(p.evaluate("document.activeElement.getAttribute('aria-label') || document.activeElement.textContent"))
    check('keyboard reaches everything on Home', {'Alerts', 'Next day', 'Open lists', 'Lists', 'Done'} <= seen or len(seen) > 14, seen); ctx.close()

    # the settings file
    base = (ROOT / 'config.js').read_text()
    def with_config(*pairs):
        text = base
        for old, new in pairs: assert old in text, old; text = text.replace(old, new)
        Quiet.swap['/config.js'] = text
    with_config(("chatAddress: ''", "chatAddress: 'http://localhost:3000'"), ("assistantName: 'PorchLeaf'", "assistantName: 'Fern'")); ctx, p = open_page(b); a = p.locator('.nav a', has_text='Chat'); check('config: your own chat', a.get_attribute('href') == 'http://localhost:3000/' and a.get_attribute('target') == '_blank'); type_in(p, 'milk'); check('config: no demo chat then', 'Ask' not in p.locator('.type').inner_text()); check('config: name', p.title() == 'Fern'); ctx.close()
    with_config(("chatAddress: ''", "chatAddress: 'javascript:alert(1)'")); ctx, p = open_page(b); check('config: a script is not an address', p.locator('.nav a', has_text='Chat').get_attribute('href') == '#chat'); ctx.close()
    with_config(("['home', 'chat', 'security', 'lists', 'settings']", "['home', 'settings']"), ("['calendar', 'weather', 'lists', 'reminders', 'security']", "['security', 'weather', 'lists']")); ctx, p = open_page(b); check('config: fewer tabs and tiles', [t.strip() for t in p.locator('.nav a').all_inner_texts()] == ['Home', 'Settings'] and count(p, '.tile') == 3 and count(p, '.tile a') == 0, [p.locator('.nav a').all_inner_texts(), count(p, '.tile'), count(p, '.tile a')]); go(p, 'security'); check('config: a hidden page stays closed', p.evaluate('document.body.dataset.page') == 'home'); type_in(p, 'milk'); p.locator('.bell').click(); check('config: alerts do not lead to hidden pages', count(p, 'button.result') == 0); check('config: no errors', not p.problems, p.problems); ctx.close()
    Quiet.swap['/config.js'] = 'export default {};'; ctx, p = open_page(b); check('config: an empty file still opens', count(p, 'h1') == 1 and not p.problems, p.problems); ctx.close(); Quiet.swap.clear()
    # opened as a plain file it can't start, but it says what to do
    ctx = b.new_context(); p = ctx.new_page(); p.goto((ROOT / 'index.html').as_uri()); p.wait_for_timeout(2000); check('as a file: it says how to start', p.locator('main p').is_visible() and 'README' in p.locator('main').inner_text()); ctx.close()
    b.close()
print(f'{ENGINE}: {done - len(bad)} of {done} checks passed'); sys.exit(bool(bad))
