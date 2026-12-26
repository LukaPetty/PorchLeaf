"""Two invented people use the home server at the same time, each in their own browser. Needs Python with Playwright and its browsers.
   python3 tests/home_browser.py [chromium|webkit] [folder for pictures]"""
import os, re, shutil, socket, ssl, subprocess, sys, tempfile, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True; sys.path.insert(0, str(ROOT / 'server'))
import porchleaf as leaf
from looking import FLOWS, SMALL, NAMELESS, WEAK
ENGINE = sys.argv[1] if len(sys.argv) > 1 else 'chromium'
SHOTS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
SAM, ALEX = 'green kettle on tuesday', 'three quiet umbrellas'
done, bad = 0, []
def check(name, ok, extra=''):
    global done
    done += 1
    if not ok: bad.append(name); print('FAIL', name, extra)
def until(p, what, seconds=6):
    """Waits for something to be true on the page and says how long it took."""
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        if what(): return time.monotonic() - start
        p.wait_for_timeout(100)
    return None
def text(p): return p.locator('body').inner_text()
def sound(p, name):
    for what, js in (('fits', FLOWS), ('named', NAMELESS), ('readable', WEAK), ('big enough to tap', SMALL)): found = p.evaluate(js); check(f'{name}: {what}', not found, found)
def shot(p, name):
    if SHOTS: SHOTS.mkdir(parents=True, exist_ok=True); p.screenshot(path=str(SHOTS / (name + '.png')))

folder = Path(tempfile.mkdtemp())
class Running:
    def __init__(self, port=0, address=''):
        self.house = leaf.House(leaf.Data(folder / ('https.db' if address else 'home.db')), port, address); self.port = self.house.server_port
        self.thread = threading.Thread(target=self.house.serve_forever, kwargs={'poll_interval': .05}, daemon=True); self.thread.start()
    def stop(self): self.house.shutdown(); self.house.server_close(); self.thread.join()
home = Running(); URL = f'http://127.0.0.1:{home.port}/'

def device(browser, size='phone', url=URL, **more):
    options = dict(viewport={'width': 402, 'height': 874}, device_scale_factor=2, has_touch=True, is_mobile=ENGINE == 'chromium') if size == 'phone' else dict(viewport={'width': 320, 'height': 640}) if size == 'small' else dict(viewport={'width': 1280, 'height': 860}, device_scale_factor=2)
    ctx = browser.new_context(reduced_motion='reduce', locale='en-US', timezone_id='UTC', **options, **more); p = ctx.new_page(); p.problems = []
    p.on('console', lambda m: p.problems.append(m.text) if m.type in ('error', 'warning') and 'Failed to load resource' not in m.text else None); p.on('pageerror', lambda e: p.problems.append(str(e)))
    p.on('request', lambda r: p.problems.append('outside request ' + r.url) if not r.url.startswith((url, 'data:', 'blob:')) else None)
    p.goto(url); p.wait_for_selector('main h1'); return ctx, p
def go(p, page): p.evaluate('page => { location.hash = page; }', page); p.wait_for_selector(f'body[data-page={page}] main h1'); p.wait_for_timeout(150)
def fill(p, **fields):
    for name, value in fields.items(): p.get_by_label(name.replace('_', ' '), exact=True).fill(value)
def press(p, name): p.get_by_role('button', name=name, exact=True).click(); p.wait_for_timeout(120)
def at_field(p, label, name):
    """The reason is on screen right above its field, which has the focus and points to it."""
    until(p, lambda: p.locator('.says-no:not(:empty)').count() == 1); got = p.evaluate("""() => { const no = document.querySelector('.says-no:not(:empty)'), i = document.activeElement, a = no?.getBoundingClientRect(), b = i.getBoundingClientRect();
      return no && {label: i.labels?.[0]?.textContent, linked: i.getAttribute('aria-describedby') === no.id && i.getAttribute('aria-invalid') === 'true', shown: a.top >= 0 && b.bottom <= innerHeight, near: b.top - a.bottom}; }""")
    check(name, got and got['label'] == label and got['linked'] and got['shown'] and 0 <= got['near'] < 60, got)
def look(p, name):
    """The same page in light, too."""
    sound(p, name); shot(p, 'home-dark-' + name.replace(' ', '-'))
    p.evaluate("() => { document.documentElement.dataset.theme = 'paper'; document.documentElement.style.colorScheme = 'light'; }"); p.wait_for_timeout(60); sound(p, name + ' light'); shot(p, 'home-light-' + name.replace(' ', '-')); p.evaluate("() => { document.documentElement.dataset.theme = 'oled'; document.documentElement.style.colorScheme = 'dark'; }")
def rows(p, kind='To do'): return p.locator(f'.slab[aria-label="{kind}"]>li')
def titles(p, kind='To do'): return [t.split('\n')[0] for t in p.locator(f'.slab[aria-label="{kind}"]>li .t').all_inner_texts()]
def one(p, title): return p.locator('.slab>li[data-id="%s"]' % rows(p).filter(has_text=title).first.get_attribute('data-id'))   # stays the same row when its name changes
def ids(p): return p.evaluate("[...document.querySelectorAll('.slab li')].map(e => e.dataset.id)")
def add(p, words): p.locator('.type form>input').fill(words); p.keyboard.press('Enter'); p.wait_for_timeout(200)

with sync_playwright() as pw:
    b = getattr(pw, ENGINE).launch()
    # ---------- Moving in ----------
    ctx_s, sam = device(b); check('setup: asks for the code', 'setup code' in text(sam).lower() and not sam.locator('#bar').is_visible()); look(sam, 'setup')
    press(sam, 'Make this my home'); at_field(sam, 'Setup code', 'setup: needs every field')
    fill(sam, Setup_code='AAAA-BBBB-CCCC', Your_name='Sam', Password=SAM); press(sam, 'Make this my home'); check('setup: a wrong code is refused', until(sam, lambda: 'not the setup code' in text(sam)) is not None, text(sam)); at_field(sam, 'Setup code', 'setup: the reason stands at the code')
    asked = []; sam.on('request', lambda r: asked.append(r.url) if r.url.endswith('/api/setup') else None); fill(sam, Setup_code=home.house.code, Password='7 chars'); check('setup: it counts along', '7 of 12 characters' in text(sam), text(sam)); check('setup: typing takes the reason away', 'not the setup code' not in text(sam))
    press(sam, 'Make this my home'); check('setup: a short password is refused at the field, without asking the server', 'Use at least 12 characters' in text(sam) and not asked, asked); at_field(sam, 'Password', 'setup: short password'); look(sam, 'setup refused')
    sam.set_viewport_size({'width': 402, 'height': 430}); fill(sam, Password='password1234'); check('setup: long enough', 'Long enough' in text(sam)); press(sam, 'Make this my home'); check('setup: it shows that it is working', sam.get_by_role('button', name='Working…').is_visible())
    check('setup: an easy password is refused', until(sam, lambda: 'too easy to guess' in text(sam)) is not None, text(sam)); at_field(sam, 'Password', 'setup: with little height, as above a keyboard'); shot(sam, 'home-dark-setup-keyboard'); press(sam, 'Make this my home'); check('setup: a second try gives the reason again', until(sam, lambda: 'too easy to guess' in text(sam)) is not None); sam.set_viewport_size({'width': 402, 'height': 874})
    fill(sam, Your_name='', Password=SAM); press(sam, 'Make this my home'); at_field(sam, 'Your name', 'setup: an empty name')
    fill(sam, Your_name='Sam')
    sam.get_by_label('Show the password').click(); check('setup: the password can be shown', sam.get_by_label('Password', exact=True).get_attribute('type') == 'text'); fill(sam, Password=SAM); press(sam, 'Make this my home'); sam.wait_for_selector('.tile'); check('setup: then you are home', 'Sam' in sam.locator('h1').inner_text() and 'Lists are shared' in text(sam)); shot(sam, 'home-dark-home')
    check('nothing secret is within reach of scripts', sam.evaluate('document.cookie') == '' and not [v for v in sam.evaluate('Object.values(localStorage).concat(Object.values(sessionStorage))') if any(c['value'] in v for c in ctx_s.cookies())]); check('the cookies are locked', all(c['httpOnly'] and c['sameSite'] == 'Strict' for c in ctx_s.cookies()), ctx_s.cookies())
    go(sam, 'people'); until(sam, lambda: '1 person here' in text(sam)); press(sam, 'Invite someone'); link = sam.get_by_label('Invite link').input_value(); check('invite: the secret sits behind the #', re.fullmatch(re.escape(URL) + r'#join=[\w-]{43}', link)); sam.get_by_label('Invite link').evaluate("e => e.value = 'https://home.example.net/#join=…'"); look(sam, 'invite'); press(sam, 'Close'); check('invite: listed', 'Open invite' in text(sam))
    # The solid strip for iPhone Home Screens: absent in a browser tab. With its two conditions met it is what WebKit looks for: hit 4px below the top, full width, over 10px high, one solid color.
    check('strip: not in a browser tab', not sam.locator('#top').is_visible()); only = '@media(display-mode:standalone){@supports(-webkit-touch-callout:none){'
    def as_app(route): got = route.fetch(); check('strip: its conditions', got.text().count(only) == 1); route.fulfill(response=got, body=got.text().replace(only, '@media all{@supports(color:red){'))
    sam.route('**/style/base.css', as_app); sam.reload(); sam.wait_for_selector('main h1')
    for name in ('oled', 'forest', 'paper', 'rose'):
        got = sam.evaluate('''name => { document.documentElement.dataset.theme = name; const t = document.querySelector('#top'), r = t.getBoundingClientRect(), c = getComputedStyle(t); t.style.pointerEvents = 'auto'; const hit = document.elementFromPoint(innerWidth / 2, 4) === t; t.style.pointerEvents = '';
          return [hit, r.width === innerWidth, r.height > 10, c.backgroundColor === getComputedStyle(document.body).backgroundColor, c.pointerEvents === 'none', document.querySelector('main').firstElementChild.getBoundingClientRect().top >= r.bottom]; }''', name); check('strip: ' + name, all(got), got)
    sam.unroute('**/style/base.css'); sam.reload(); sam.wait_for_selector('main h1')
    ctx_a = b.new_context(viewport={'width': 402, 'height': 874}, device_scale_factor=2, reduced_motion='reduce', locale='en-US', timezone_id='UTC', user_agent='Mozilla/5.0 (Linux; Android 15) Chrome/140'); alex = ctx_a.new_page(); alex.problems = []; asked = []; alex.on('request', lambda r: asked.append(r.url)); alex.on('pageerror', lambda e: alex.problems.append(str(e)))
    alex.goto(link); alex.wait_for_selector('main h1'); check('invite: opens the join page, and the address is clean', 'invited' in alex.locator('h1').inner_text() and '#' not in alex.url); look(alex, 'join'); fill(alex, Your_name='sam', Password=ALEX); press(alex, 'Join'); check('join: a taken name is refused', until(alex, lambda: 'already uses that name' in text(alex)) is not None); at_field(alex, 'Your name', 'join: the reason stands at the name'); fill(alex, Your_name='Alex'); press(alex, 'Join'); alex.wait_for_selector('.tile'); check('join: in', 'Alex' in alex.locator('h1').inner_text())
    secret = link.split('=')[1]; check('the invite never went out in an address', not any(secret in u.split('#')[0] for u in asked))
    ctx, p = device(b, url=URL); p.goto(link); until(p, lambda: 'invited' in text(p)); fill(p, Your_name='Eve', Password='some other long words'); press(p, 'Join'); check('invite: works once', until(p, lambda: 'already used' in text(p)) is not None, text(p)); p.goto('about:blank'); p.goto(URL); p.wait_for_selector('main h1'); check('strangers only see the sign-in', 'Welcome home' in text(p)); look(p, 'signin'); fill(p, Your_name='Sam', Password='not the password'); press(p, 'Sign in'); check('sign-in: refused', until(p, lambda: 'don’t match' in text(p)) is not None); at_field(p, 'Password', 'sign-in: the reason stands at the password'); ctx.close()
    alex.goto(link); until(alex, lambda: 'already' in text(alex) or 'signed in as' in text(alex)); check('an invite does not disturb someone who is signed in', 'signed in as Alex' in text(alex), text(alex)[:200])

    # ---------- The same list on two phones ----------
    go(sam, 'lists'); go(alex, 'lists'); check('a new home starts with empty lists', titles(sam) == [] and 'Nothing on this list' in text(sam)); add(sam, 'milk, 2 bags rice, foil'); check('add', titles(sam) == ['Milk', 'Rice', 'Foil'], titles(sam)); took = until(alex, lambda: titles(alex) == ['Milk', 'Rice', 'Foil']); check('the other phone shows it within 5 seconds', took is not None and took < 5.2, took)
    add(alex, 'jam'); sam.locator('.fl-toast button').click(); check('undo takes back only your own add', until(sam, lambda: titles(sam) == ['Jam']) is not None, titles(sam)); add(sam, 'milk, rice, foil'); until(alex, lambda: ids(alex) == ids(sam))
    # both change one row
    row = one(alex, 'Milk'); row.locator('.t').click(); note = row.get_by_label('Add a note'); note.click(); note.press_sequentially('from the', delay=20)
    mine = one(sam, 'Milk'); mine.locator('.t').click(); mine.get_by_label('Item name').fill('Oat milk'); mine.get_by_label('Item name').press('Enter'); alex.wait_for_timeout(300)
    note.press_sequentially(' farm shop', delay=20); check('typing is not wiped', note.input_value() == 'from the farm shop', note.input_value()); check('the later one is told', until(alex, lambda: 'Someone else changed this' in row.inner_text() and 'Oat milk' in row.inner_text()) is not None, row.inner_text()); alex.wait_for_timeout(4500); check('and the words are still there after a refresh', note.input_value() == 'from the farm shop'); look(alex, 'two changes')
    alex.get_by_role('button', name='Use theirs').click(); alex.wait_for_timeout(200); check('use theirs', 'Oat milk' in titles(alex) and 'farm' not in text(alex)); until(sam, lambda: False, .2)
    row = one(alex, 'Rice'); row.locator('.t').click(); note = row.get_by_label('Add a note'); note.click(); note.press_sequentially('brown', delay=10); saved = until(alex, lambda: 'Saved' in row.inner_text()); check('a note says when it is saved', saved is not None); until(sam, lambda: 'brown' in text(sam)); note.press_sequentially(' one', delay=10); rows(sam).filter(has_text='Rice').locator('.ck').click(); alex.wait_for_timeout(1800)
    note.press_sequentially(', big bag', delay=10); check('a row stays while someone types in it, even if it was just finished', note.input_value().endswith('one, big bag') or 'Someone else' in row.inner_text(), text(alex)); until(alex, lambda: 'Someone else changed this' in text(alex)); check('it says it was finished', '(done)' in text(alex), text(alex)); alex.get_by_role('button', name='Keep mine').click(); check('keep mine', until(sam, lambda: any('brown one, big bag' in t for t in rows(sam).all_inner_texts())) is not None, rows(sam).all_inner_texts())
    # ticking, trash
    alex.locator('h1').click(); alex.wait_for_timeout(1300); n = len(titles(sam)); rows(sam).filter(has_text='Foil').locator('.ck').click(); check('tick shows on the other phone', until(alex, lambda: 'Foil' not in titles(alex)) is not None); check('done list too', any('Foil' in t for t in rows(alex, 'Done').locator('.t').all_text_contents()))
    row = one(sam, 'Jam'); row.locator('.t').click(); row.get_by_role('button', name='Remove').click(); sam.wait_for_timeout(300); sam.locator('.fl-toast button').click(); check('undo remove', until(sam, lambda: 'Jam' in titles(sam)) is not None); row = one(sam, 'Jam'); row.locator('.t').click(); row.get_by_role('button', name='Remove').click(); sam.wait_for_timeout(300); press(sam, '1 in Trash'); press(sam, 'Empty Trash'); press(sam, 'Delete these for good?'); check('empty trash', until(alex, lambda: 'in Trash' not in text(alex) and 'Jam' not in titles(alex)) is not None, text(alex))
    # an answer that gets lost
    lost = []
    def lose(route): route.fetch(); lost.append(1); route.abort() if len(lost) == 1 else None
    sam.route('**/api/change', lambda route: lose(route) if not lost else route.fallback()); add(sam, 'honey'); check('a lost answer: saved once, and shown', until(sam, lambda: titles(sam).count('Honey') == 1) is not None and lost, titles(sam)); sam.unroute('**/api/change'); check('nothing doubled', until(alex, lambda: titles(alex).count('Honey') == 1) is not None)

    # ---------- Reminders ----------
    go(sam, 'reminders'); go(alex, 'reminders'); add(sam, 'Trash every tuesday at 7pm'); check('a reminder is shared', until(alex, lambda: 'Trash' in titles(alex, 'Coming up')) is not None); old = rows(alex, 'Coming up').first.locator('small').inner_text(); rows(alex, 'Coming up').first.locator('.ck').click(); check('a weekly one moves on for both', until(sam, lambda: rows(sam, 'Coming up').first.locator('small').inner_text() != old) is not None); new = rows(sam, 'Coming up').first.locator('small').inner_text()
    with sam.expect_response('**/api/change') as one, alex.expect_response('**/api/change') as two: sam.evaluate("document.querySelector('.slab .ck').click()"); alex.evaluate("document.querySelector('.slab .ck').click()")
    check('two people tick it at once: one is refused', sorted([one.value.status, two.value.status]) == [200, 409], [one.value.status, two.value.status]); until(sam, lambda: rows(sam, 'Coming up').first.locator('small').inner_text() == rows(alex, 'Coming up').first.locator('small').inner_text())
    rows(alex, 'Coming up').first.locator('.t').click(); alex.get_by_label('Reminder', exact=True).fill('Trash and glass'); rows(sam, 'Coming up').first.locator('.t').click(); sam.get_by_label('Reminder', exact=True).fill('Bins'); press(sam, 'Save'); alex.wait_for_timeout(4600); check('reminder: typing is not wiped', alex.get_by_label('Reminder', exact=True).input_value() == 'Trash and glass'); press(alex, 'Save'); check('reminder: the later one is told', until(alex, lambda: 'It now says: Bins' in text(alex)) is not None, text(alex)); sound(alex, 'reminder clash'); press(alex, 'Keep mine'); check('reminder: keep mine', until(sam, lambda: 'Trash and glass' in titles(sam, 'Coming up')) is not None, titles(sam, 'Coming up'))

    # ---------- The server goes away and comes back ----------
    go(sam, 'lists'); before = titles(sam); home.stop(); add(sam, 'while away'); check('no server: it says so', until(sam, lambda: 'may not be saved' in text(sam), 12) is not None, text(sam)); check('no server: nothing looks saved', titles(sam) == before and sam.locator('.type form>input').input_value() == 'while away', titles(sam)); check('no server: a line at the top', until(sam, lambda: 'No answer from your home server' in sam.locator('#away').inner_text(), 14) is not None); look(sam, 'no server')
    row = rows(sam).first; row.locator('.t').click(); row.get_by_label('Add a note').fill('offline note'); check('no server: a note is not called saved', until(sam, lambda: 'may not be saved' in row.inner_text(), 12) is not None and 'offline note' not in row.locator('.t').inner_text(), row.inner_text())
    home = Running(home.port); check('the server is back: the line goes', until(sam, lambda: not sam.locator('#away').is_visible(), 8) is not None); check('the note is still in its field', row.get_by_label('Add a note').input_value() == 'offline note'); row.get_by_label('Add a note').press_sequentially('!'); check('and can be saved now', until(alex, lambda: True) is not None and until(sam, lambda: 'offline note!' in row.locator('.t').inner_text()) is not None, row.inner_text())

    # ---------- People ----------
    go(alex, 'people'); until(alex, lambda: '2 people here' in text(alex)); check('a member can’t invite or remove', alex.get_by_role('button', name='Invite someone').count() == 0 and alex.get_by_role('button', name=re.compile('^Change (Sam|Alex)')).count() == 0); look(alex, 'people member')
    fill(alex, Current_password='wrong words here', New_password='seven slow bicycles'); press(alex, 'Change password'); check('password: the old one is needed', until(alex, lambda: 'not your current password' in text(alex)) is not None); fill(alex, Current_password=ALEX); press(alex, 'Change password'); check('password: changed', until(alex, lambda: 'Password changed' in text(alex)) is not None, text(alex))
    ctx, p = device(b, 'computer'); fill(p, Your_name='Alex', Password='seven slow bicycles'); p.keyboard.press('Enter'); p.wait_for_selector('.tile'); go(p, 'people'); until(p, lambda: '2 people here' in text(p)); look(p, 'people computer'); alex.reload(); until(alex, lambda: alex.get_by_role('button', name='Sign out').count() == 1); press(alex, 'Sign out'); press(alex, 'Sure?'); check('signing out another device', until(p, lambda: 'Welcome home' in text(p) and 'signed out' in text(p)) is not None, text(p)[:200]); check('and the page is empty', 'Alex' not in text(p) and not p.locator('#bar').is_visible()); ctx.close()
    go(sam, 'people'); until(sam, lambda: '2 people here' in text(sam)); look(sam, 'people'); sam.get_by_label('Change Alex').click(); look(sam, 'change person'); press(sam, 'Remove Alex'); press(sam, 'Remove for good?'); check('remove a person', until(sam, lambda: '1 person here' in text(sam)) is not None); check('their page closes within 5 seconds', until(alex, lambda: 'Welcome home' in text(alex)) is not None)
    go(sam, 'style'); look(sam, 'settings'); go(sam, 'chat'); check('chat says what leaves the page', 'go to your home server' in text(sam)); press(sam, 'Add oat milk to the list'); until(sam, lambda: 'already' in text(sam) or 'Added' in text(sam)); go(sam, 'style'); press(sam, 'Sign out'); check('sign out', until(sam, lambda: 'Welcome home' in text(sam)) is not None)
    check('no errors', not sam.problems and not alex.problems, sam.problems + alex.problems); ctx_s.close(); ctx_a.close()
    # narrow screens
    ctx, p = device(b, 'small'); sound(p, 'sign-in on a small phone'); fill(p, Your_name='Sam', Password=SAM); press(p, 'Sign in'); p.wait_for_selector('.tile')
    for page in ('people', 'lists', 'reminders', 'style', 'home'): go(p, page); p.wait_for_timeout(200); sound(p, page + ' on a small phone')
    check('small: no errors', not p.problems, p.problems); ctx.close(); home.stop()

    # ---------- Behind HTTPS, with a small stand-in for the private VPN's own HTTPS ----------
    cert = folder / 'cert.pem'; subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost', '-keyout', str(folder / 'key.pem'), '-out', str(cert)], check=True, capture_output=True)
    outside = socket.create_server(('127.0.0.1', 0)); port = outside.getsockname()[1]; address = f'https://localhost:{port}'; home = Running(address=address); tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); tls.load_cert_chain(cert, folder / 'key.pem')
    def pass_on(raw):
        """One request, one answer, then it hangs up."""
        try:
            raw.settimeout(20)
            with tls.wrap_socket(raw, server_side=True) as a, socket.create_connection(('127.0.0.1', home.port)) as c:
                sent = b''
                while b'\r\n\r\n' not in sent:
                    more = a.recv(65536)
                    if not more: return
                    sent += more
                head, _, body = sent.partition(b'\r\n\r\n'); size = re.search(rb'(?i)content-length: *(\d+)', head)
                while size and len(body) < int(size[1]): body += a.recv(65536)
                c.sendall(head + b'\r\n\r\n' + body)
                for part in iter(lambda: c.recv(65536), b''): a.sendall(part)
        except (OSError, ValueError): pass
    def listen():
        while True:
            try: raw, _ = outside.accept()
            except OSError: return
            threading.Thread(target=pass_on, args=(raw,), daemon=True).start()
    threading.Thread(target=listen, daemon=True).start()
    ctx, p = device(b, url=address + '/', ignore_https_errors=True); fill(p, Setup_code=home.house.code, Your_name='Sam', Password=SAM); press(p, 'Make this my home'); p.wait_for_selector('.tile', timeout=15000); go(p, 'lists'); add(p, 'tea'); check('https: works', titles(p) == ['Tea']); cookies = ctx.cookies(); check('https: locked cookies', len(cookies) == 2 and all(c['name'].startswith('__Host-') and c['secure'] and c['httpOnly'] for c in cookies), cookies); p.reload(); p.wait_for_selector('.slab li'); check('https: still signed in', titles(p) == ['Tea']); check('https: no errors', not p.problems, p.problems); ctx.close(); b.close(); home.stop(); outside.close()
shutil.rmtree(folder); print(f'{ENGINE}: {done - len(bad)} of {done} checks passed'); sys.exit(bool(bad))
