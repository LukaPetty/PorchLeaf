"""Uses the three extra blocks in a real browser: as a sample, and with the home server and stand-ins for the programs.
   python3 tests/blocks_browser.py [chromium|webkit] [folder for pictures]"""
import functools, http.server, re, sys, tempfile, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True; sys.path.insert(0, str(ROOT / 'server'))
import porchleaf as leaf, services as programs
from fakes import Kuma, Hole, Swap
from looking import FLOWS, SMALL, NAMELESS, WEAK
ENGINE = sys.argv[1] if len(sys.argv) > 1 else 'chromium'
SHOTS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
SAM, ALEX = 'green kettle on tuesday', 'three quiet umbrellas'
done, bad = 0, []
def check(name, ok, extra=''):
    global done
    done += 1
    if not ok: bad.append(name); print('FAIL', name, extra)
def until(p, what, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what(): return True
        p.wait_for_timeout(80)
    return False
def sound(p, name):
    for what, js in (('fits', FLOWS), ('named', NAMELESS), ('readable', WEAK), ('big enough to tap', SMALL)): found = p.evaluate(js); check(f'{name}: {what}', not found, found)
def shot(p, name):
    if SHOTS: SHOTS.mkdir(parents=True, exist_ok=True); p.screenshot(path=str(SHOTS / (name + '.png')))
def theme(p, light): p.evaluate("light => { document.documentElement.dataset.theme = light ? 'paper' : 'oled'; document.documentElement.style.colorScheme = light ? 'light' : 'dark'; }", light); p.wait_for_timeout(60)
def look(p, name):
    """The same picture in dark and light."""
    for light in (False, True): theme(p, light); sound(p, name + (' light' if light else '')); shot(p, name.replace(' ', '-') + ('-light' if light else '-dark'))
    theme(p, False)
def tile(p, kind): return p.locator(f'.tile[data-kind={kind}]').inner_text()
def toast(p): return p.locator('.fl-toast.on span').inner_text()
def press(p, name, where='body'): p.locator(where).get_by_role('button', name=name, exact=True).click(); p.wait_for_timeout(120)
def close(p): p.keyboard.press('Escape'); p.wait_for_timeout(120)

config = (ROOT / 'config.js').read_text(); tiles = "['calendar', 'weather', 'lists', 'reminders', 'security']"; assert tiles in config
folder = Path(tempfile.mkdtemp()); extra = folder / 'config.js'; extra.write_text(config.replace(tiles, "['checks', 'adblock', 'gamemode', 'lists', 'reminders', 'calendar']"))
kuma, hole, swap = Kuma(), Hole(), Swap()
def serve(with_programs=True):
    found = {'checks': programs.Checks('Uptime Kuma', kuma.where, 'home'), 'adblock': programs.AdBlock('Pi-hole', hole.where, hole.password), 'gamemode': programs.GameMode('llama-swap', swap.where, swap.key)} if with_programs else {}
    house = leaf.House(leaf.Data(folder / 'home.db'), 0, '', found); threading.Thread(target=house.serve_forever, kwargs={'poll_interval': .05}, daemon=True).start(); return house
for kind in programs.MAKE.values(): kind.FRESH = .5
class Plain(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def translate_path(self, path): return str(extra) if path.split('?')[0] == '/config.js' else super().translate_path(path)
plain = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Plain, directory=str(ROOT))); threading.Thread(target=plain.serve_forever, daemon=True).start()
SIZES = {'phone': dict(viewport={'width': 402, 'height': 874}, device_scale_factor=2, has_touch=True, is_mobile=ENGINE == 'chromium'), 'small': dict(viewport={'width': 320, 'height': 640}), 'computer': dict(viewport={'width': 1280, 'height': 860}, device_scale_factor=2)}

with sync_playwright() as pw:
    b = getattr(pw, ENGINE).launch()
    def open_page(url, size='phone', ctx=None):
        ctx = ctx or b.new_context(reduced_motion='reduce', locale='en-US', timezone_id='UTC', **SIZES[size]); p = ctx.new_page(); p.problems, p.asked = [], []
        p.on('console', lambda m: p.problems.append(m.text) if m.type in ('error', 'warning') and 'Failed to load resource' not in m.text else None); p.on('pageerror', lambda e: p.problems.append(str(e)))
        p.on('request', lambda r: (p.asked.append(r.url), p.problems.append('outside request ' + r.url) if not r.url.startswith((url, 'data:', 'blob:')) else None)); p.goto(url); p.wait_for_selector('main h1'); return ctx, p

    # ---------- Without the home server: a sample that says so ----------
    url = 'http://127.0.0.1:%d/' % plain.server_port
    for size in SIZES:
        ctx, p = open_page(url, size); until(p, lambda: '1 down' in tile(p, 'checks')); check(f'{size}: the sample says it is one', all('Sample' in tile(p, kind) for kind in ('checks', 'adblock', 'gamemode')) and 'sample data' in p.locator('.home-head').inner_text(), [tile(p, k) for k in ('checks', 'adblock', 'gamemode')]); look(p, f'{size} sample')
        press(p, 'Pause'); check(f'{size}: the sheet says so too', 'Nothing is really connected' in p.locator('dialog').inner_text()); look(p, f'{size} sample sheet'); press(p, 'Pause 30 min'); check(f'{size}: the sample pauses', 'Back on in 30 min' in p.locator('dialog').inner_text(), p.locator('dialog').inner_text()); close(p)
        check(f'{size}: no errors', not p.problems, p.problems); ctx.close()
    ctx, p = open_page(url); until(p, lambda: '1 down' in tile(p, 'checks'))
    for i, name in enumerate(['oled', 'slate', 'midnight', 'forest', 'terminal', 'paper', 'lavender', 'rose', 'sand']): p.evaluate("([t, l]) => localStorage.setItem('porchleaf:looks', JSON.stringify({mode: l, [l]: t}))", [name, 'dark' if i < 5 else 'light']); p.reload(); until(p, lambda: '1 down' in tile(p, 'checks')); check(name + ' readable', not p.evaluate(WEAK), p.evaluate(WEAK))
    ctx.close()

    # ---------- With the home server, but nothing set up ----------
    house = serve(False); url = 'http://127.0.0.1:%d/' % house.server_port
    default = leaf.FILES['/config.js']; ctx_s, sam = open_page(url)
    for label, value in (('Setup code', house.code), ('Your name', 'Sam'), ('Password', SAM)): sam.get_by_label(label, exact=True).fill(value)
    press(sam, 'Make this my home'); sam.wait_for_selector('.tile'); sam.wait_for_timeout(5500); check('switched off: no block shows and nothing is asked', sam.locator('.tile[data-kind=checks], .tile[data-kind=adblock], .tile[data-kind=gamemode]').count() == 0 and not any('/api/services' in u for u in sam.asked)); check('switched off: the words at the top stay', 'Lists are shared, the rest is sample data' in sam.locator('.home-head').inner_text())
    leaf.FILES['/config.js'] = (str(extra), leaf.JS); sam.reload(); sam.wait_for_selector('.tile'); check('not set up: it says so, without sample data', until(sam, lambda: 'Not set up' in tile(sam, 'checks')) and 'Sample' not in tile(sam, 'adblock') and 'README' in tile(sam, 'gamemode'), tile(sam, 'checks')); look(sam, 'phone not set up')
    house.programs = {'checks': programs.Checks('Uptime Kuma', kuma.where, 'home'), 'adblock': programs.AdBlock('Pi-hole', hole.where, hole.password), 'gamemode': programs.GameMode('llama-swap', swap.where, swap.key)}
    invite = sam.evaluate("async () => (await (await fetch('/api/invite', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'})).json()).secret")
    ctx_a, alex = open_page(url); alex.goto(url + '#join=' + invite); alex.wait_for_selector('main form')
    for label, value in (('Your name', 'Alex'), ('Password', ALEX)): alex.get_by_label(label, exact=True).fill(value)
    alex.locator('main form button[type=submit]').click(); alex.wait_for_selector('.tile')
    ctx_d, desk = open_page(url, 'computer')
    for label, value in (('Your name', 'Sam'), ('Password', SAM)): desk.get_by_label(label, exact=True).fill(value)
    desk.locator('main form button[type=submit]').click(); desk.wait_for_selector('.tile')
    all_three = (sam, alex, desk); shows = lambda p, kind, words: until(p, lambda: words in tile(p, kind))
    def dialog(p, words): return until(p, lambda: p.locator('dialog').count() and words in p.locator('dialog').inner_text())

    # ---------- Working ----------
    for p in all_three: check('all up', shows(p, 'checks', 'All up') and shows(p, 'adblock', '25% blocked') and shows(p, 'gamemode', 'AI has the card'), [tile(p, k) for k in ('checks', 'adblock', 'gamemode')])
    check('the top says what is live', until(sam, lambda: 'services are live, the rest is sample data' in sam.locator('.home-head').inner_text())); look(sam, 'phone good'); look(desk, 'computer good'); look(alex, 'phone member'); check('a member has no buttons', alex.locator('.tile[data-kind=adblock] .b, .tile[data-kind=gamemode] .b').count() == 0)
    kuma.checks = [('Photo album', 1, 30), ('Music player', 0, 20), ('Recipe box', 2, 20), ('Printer page', 3, 25), ('Old game server', 1, 90000), ('Weather station', None, 0)]
    check('one down', shows(sam, 'checks', '1 down') and 'Music player' in tile(sam, 'checks')); sam.get_by_label('Open Service checks').click(); check('the list', dialog(sam, 'Not checked lately') and all(w in sam.locator('dialog').inner_text() for w in ('Down', 'Failed, checking again', 'In maintenance', 'Never checked', '1 day ago')), sam.locator('dialog').inner_text())
    look(sam, 'phone checks list'); kuma.checks.append(('<img src=x onerror="window.hacked=1">' + 'w' * 60, 1, 10)); check('a new check shows up', dialog(sam, '<img src=x'))
    check('names stay text', sam.evaluate('window.hacked') is None and sam.locator('dialog img').count() == 0); sound(sam, 'a long name'); kuma.checks[1] = ('Music player', 1, 5); check('the open list keeps up', until(sam, lambda: '1 down' not in sam.locator('dialog').inner_text())); close(sam); check('a stale check is not "All up"', 'All up' not in tile(sam, 'checks') and 'of 7 up' in tile(sam, 'checks'), tile(sam, 'checks')); look(desk, 'computer not sure')
    # ad blocking
    press(sam, 'Pause'); dialog(sam, 'Pause 30 min'); look(sam, 'phone pause'); press(sam, 'Pause 5 min'); check('paused', until(sam, lambda: 'Back on in 5 min' in sam.locator('dialog').inner_text()) and not hole.on, sam.locator('dialog').inner_text()); check('and it says so', 'paused for 5 min' in toast(sam)); check('the button that is gone leaves no lost focus', sam.evaluate("document.querySelector('dialog').open")); close(sam)
    check('everyone sees the pause', shows(alex, 'adblock', 'Paused') and shows(desk, 'adblock', 'Back on in 5 min')); look(sam, 'phone paused'); look(desk, 'computer paused'); sam.locator('.tile[data-kind=adblock] .b').click(); check('on again', shows(sam, 'adblock', '25% blocked') and hole.on and hole.timer is None)
    hole.on = False; check('off for good', shows(sam, 'adblock', 'stays off') and shows(alex, 'adblock', 'Off')); look(sam, 'phone off'); sam.get_by_label('Open Ad blocking').click(position={'x': 30, 'y': 20}); check('off for good has no pause', sam.get_by_role('button', name='Pause 5 min').count() == 0 and sam.locator('dialog').get_by_role('button', name='Turn on').is_visible()); close(sam); sam.locator('.tile[data-kind=adblock] .b').click(); check('turned on', shows(sam, 'adblock', '% blocked') and hole.on)
    hole.timer = time.time() + 600; check('on for now', shows(sam, 'adblock', 'On for now')); look(sam, 'phone on for now'); sam.locator('.tile[data-kind=adblock] .b').click(); check('kept on', until(sam, lambda: hole.timer is None) and shows(sam, 'adblock', '% blocked'))
    # two owner phones: the second one still shows the old state
    press(desk, 'Pause'); dialog(desk, 'Pause 5 min'); hole.on, hole.timer = False, time.time() + 1500; desk.locator('dialog').get_by_role('button', name='Pause 30 min').click(); check('an old view is told and shows what is true', until(desk, lambda: 'Someone else changed that' in desk.locator('body').inner_text()) and dialog(desk, 'Back on in 25 min'), desk.locator('dialog').inner_text()); look(desk, 'computer changed'); close(desk); hole.on, hole.timer = True, None
    # Game Mode
    press(sam, 'Play a game'); check('it asks first', dialog(sam, 'breaks off') and not swap.paused); look(sam, 'phone game asks'); press(sam, 'Pause the AI for games'); check('games have the card', until(sam, lambda: 'Games have the card' in sam.locator('dialog').inner_text()) and swap.paused); close(sam); look(sam, 'phone games'); check('the others see it', shows(alex, 'gamemode', 'Games have the card') and shows(desk, 'gamemode', 'Games have the card')); look(desk, 'computer games')
    alex.get_by_label('Open Game Mode').click(position={'x': 30, 'y': 20}); check('a member sees who can change it', dialog(alex, 'Only the owner can change this') and alex.locator('dialog .row .b').evaluate_all('l => l.every(b => !b.checkVisibility())')); look(alex, 'phone member sheet'); close(alex)
    swap.state = 'stopping'; check('making room', shows(sam, 'gamemode', 'Making room')); look(sam, 'phone making room'); swap.state = 'stopped'; shows(sam, 'gamemode', 'Games have'); sam.locator('.tile[data-kind=gamemode] .b').click(); check('AI may come back', shows(sam, 'gamemode', 'AI may use the card') and not swap.paused); swap.held = {'x': True}; check('one model paused on its own', shows(sam, 'gamemode', 'paused separately')); look(sam, 'phone AI may'); swap.held = {}
    swap.trick = lambda h: 'pause' in h.path and (h.send(500, {'error': 'hidden words'}) or True); press(sam, 'Play a game'); press(sam, 'Pause the AI for games'); check('a failed change says so and claims nothing', until(sam, lambda: 'Check whether it changed' in sam.locator('body').inner_text()) and 'hidden words' not in sam.locator('body').inner_text() and 'AI may use' in sam.locator('dialog').inner_text(), sam.locator('body').inner_text()); close(sam); swap.trick = None
    # trouble
    for one in (kuma, hole, swap): one.trick = lambda h: h.send(500, {}) or True
    check('trouble: unknown, never good news', all(shows(p, kind, 'Unknown') for p in all_three for kind in ('checks', 'adblock', 'gamemode')), tile(sam, 'checks')); check('trouble: no buttons', not sam.locator('.tile[data-kind=adblock] .b').is_visible() and not sam.locator('.tile[data-kind=gamemode] .b').is_visible()); look(sam, 'phone trouble'); look(desk, 'computer trouble'); sam.get_by_label('Open Service checks').click(); look(sam, 'phone trouble sheet'); close(sam)
    for one in (kuma, hole, swap): one.trick = None
    check('and back', all(shows(sam, kind, w) for kind, w in (('checks', 'up'), ('adblock', 'On'), ('gamemode', 'AI'))))
    small = b.new_context(reduced_motion='reduce', storage_state=ctx_s.storage_state(), **SIZES['small']); _, tiny = open_page(url, ctx=small); shows(tiny, 'checks', 'up'); look(tiny, 'small good'); hole.on, hole.timer = False, time.time() + 1700; swap.paused, swap.state = True, 'stopped'; shows(tiny, 'adblock', 'Paused'); shows(tiny, 'gamemode', 'Games'); look(tiny, 'small paused'); small.close()
    # other pages don't ask, and signing out ends it
    sam.evaluate("location.hash = 'lists'"); sam.wait_for_selector('body[data-page=lists]'); sam.wait_for_timeout(300); before = len([u for u in sam.asked if 'services' in u]); sam.wait_for_timeout(5600); check('only Home asks', len([u for u in sam.asked if 'services' in u]) == before)
    house.shutdown(); house.server_close(); check('server gone: unknown', shows(desk, 'checks', 'Unknown') and 'No answer from your home server' in tile(desk, 'checks'), tile(desk, 'checks'))
    for p in (sam, alex, desk): p.problems = [x for x in p.problems if 'ERR_CONNECTION' not in x and 'access control' not in x and 'Could not connect' not in x]; check('no errors', not p.problems, p.problems)
    b.close()
print(f'{ENGINE}: {done - len(bad)} of {done} checks passed'); sys.exit(bool(bad))
