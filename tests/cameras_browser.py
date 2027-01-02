"""Uses the camera page in a real browser, with the home server and a stand-in for Frigate. The pictures are a drawn test pattern.
   python3 tests/cameras_browser.py [chromium|webkit] [folder for pictures]"""
import datetime, re, sys, tempfile, threading, time, zoneinfo
from pathlib import Path
from unittest import mock
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True; sys.path.insert(0, str(ROOT / 'server'))
import cameras, porchleaf as leaf
from fakes import Frigate
from looking import FLOWS, SMALL, NAMELESS, WEAK
ENGINE = sys.argv[1] if len(sys.argv) > 1 else 'chromium'
SHOTS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
SAM, ALEX = 'green kettle on tuesday', 'three quiet umbrellas'
done, bad = 0, []
def check(name, ok, extra=''):
    global done
    done += 1
    if not ok: bad.append(name); print('FAIL', name, extra)
def until(p, what, seconds=9):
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
    for light in (False, True): theme(p, light); sound(p, name + (' light' if light else '')); shot(p, name.replace(' ', '-') + ('-light' if light else '-dark'))
    theme(p, False)
def text(p, where='main'): return p.locator(where).first.inner_text()
def press(p, name, where='main'): p.locator(where).get_by_role('button', name=name, exact=True).click(); p.wait_for_timeout(120)
def close(p): p.keyboard.press('Escape'); p.wait_for_timeout(150)
def go(p, page): p.evaluate('page => { location.hash = page; }', page); p.wait_for_selector(f'body[data-page={page}] main h1'); p.wait_for_timeout(150)
def card(p, name): return p.locator('.camera-card').filter(has_text=name)
def pictures(p, where='.cam'): return p.locator(where + ' .live.on img').count()
def loaded(p): return p.evaluate("[...document.querySelectorAll('.live.on img')].every(i => i.complete && i.naturalWidth > 0)")

box = Frigate(True); cameras.Cameras.FRESH, cameras.PICTURE_KEPT, cameras.CLIP_READY = .4, .3, 3
now = time.time(); mock.patch.object(cameras.Cameras, 'midnight', lambda one: now - 40000).start()   # a day that began eleven hours ago, whatever the time is
gate = box.add('front_gate', 'person', 20000, says='A person in a yellow coat opens the gate.'); fox = box.add('veg_patch', 'fox', 14000); parcel = box.add('front_gate', 'package', 9000, says='A small box sits by the gate.'); bare = box.add('shed_cam', 'person', 5000, clip=False, says='<img src=x onerror="window.hacked=1"> stands at the bench.'); last = box.add('front_gate', 'person', 600, says='Two visitors wait at the gate and one of them carries a very long parcel under the arm.')
# The home is in Nepal, the phones are in Newfoundland: every time on the page has to be Nepal's.
one = cameras.Cameras('Frigate', box.where, {'timezone': 'Asia/Kathmandu', 'user': box.user, 'password': box.password, 'camera one': 'front_gate, Garden gate', 'camera two': 'veg_patch, Vegetable patch', 'camera three': 'shed_cam, Workshop'})
house = leaf.House(leaf.Data(Path(tempfile.mkdtemp()) / 'home.db'), 0, '', {'cameras': one}); house.offer(0); threading.Thread(target=house.serve_forever, kwargs={'poll_interval': .05}, daemon=True).start(); URL = 'http://127.0.0.1:%d/' % house.server_port
SIZES = {'phone': dict(viewport={'width': 402, 'height': 874}, device_scale_factor=2, has_touch=True, is_mobile=ENGINE == 'chromium'), 'small': dict(viewport={'width': 320, 'height': 640}), 'computer': dict(viewport={'width': 1280, 'height': 860}, device_scale_factor=2)}

with sync_playwright() as pw:
    b = getattr(pw, ENGINE).launch()
    def open_page(size='phone', ctx=None):
        ctx = ctx or b.new_context(reduced_motion='reduce', locale='en-US', timezone_id='America/St_Johns', **SIZES[size]); p = ctx.new_page(); p.problems, p.asked = [], []
        p.on('console', lambda m: p.problems.append(m.text) if m.type in ('error', 'warning') and 'Failed to load resource' not in m.text else None); p.on('pageerror', lambda e: p.problems.append(str(e)))
        p.on('request', lambda r: (p.asked.append(r.url), p.problems.append('outside request ' + r.url) if not r.url.startswith((URL, 'data:', 'blob:')) else None)); p.goto(URL); p.wait_for_selector('main h1'); return ctx, p
    def sign_in(p, **fields):
        for label, value in fields.items(): p.get_by_label(label.replace('_', ' '), exact=True).fill(value)
        p.locator('main form button[type=submit]').click(); p.wait_for_selector('.tile')
    ctx_s, sam = open_page(); sign_in(sam, Setup_code=house.code, Your_name='Sam', Password=SAM)
    invite = sam.evaluate("async () => (await (await fetch('/api/invite', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'})).json()).secret")
    ctx_a, alex = open_page(); alex.goto(URL + '#join=' + invite); alex.wait_for_selector('main form'); sign_in(alex, Your_name='Alex', Password=ALEX)
    ctx_d, desk = open_page('computer'); sign_in(desk, Your_name='Sam', Password=SAM)

    def home(at): there = datetime.datetime.fromtimestamp(at, zoneinfo.ZoneInfo('Asia/Kathmandu')); return there.hour * 60 + there.minute
    def minutes(words):
        """The first time in a text, as minutes of the day."""
        got = re.search(r'(\d+):(\d\d)(?::\d\d)?\s([AP])M', words); return -9999 if not got else int(got[1]) % 12 * 60 + int(got[2]) + (720 if got[3] == 'P' else 0)
    def near(words, at): return (minutes(words) - home(at) + 2) % 1440 <= 4
    # ---------- Home: a real picture, and the bell ----------
    check('home: a real picture', until(sam, lambda: pictures(sam, '.tile') == 1) and loaded(sam)); check('home: says what is real', 'cameras are real' in text(sam, '.home-head') and 'A drawing' not in text(sam), text(sam, '.home-head')); check('home: the last event', until(sam, lambda: 'Two visitors' in text(sam, '.camera-line')), text(sam, '.camera-line')); look(sam, 'phone home')
    check('home: the bell counts people and packages', sam.locator('.bell-count').inner_text() == '4', sam.locator('.bell-count').inner_text()); sam.locator('.bell').click(); check('home: the bell says they were seen', 'Seen today' in text(sam, 'dialog') and 'Sample' not in text(sam, 'dialog') and 'fox' not in text(sam, 'dialog'), text(sam, 'dialog')); look(sam, 'phone bell'); close(sam)
    sam.get_by_label('Show the next camera').click(position={'x': 60, 'y': 60}); check('home: the next camera', until(sam, lambda: 'A fox' in text(sam, '.camera-line') and pictures(sam, '.tile') == 1)); sam.locator('.type form>input').fill('yellow'); press(sam, 'Find', '.bits'); check('home: finds an event', 'Seen today, Garden gate' in text(sam, 'dialog'), text(sam, 'dialog')); sam.locator('dialog .result').first.click(); check('home: opens it', until(sam, lambda: sam.locator('dialog video').count() == 1)); close(sam)

    # ---------- The page ----------
    for p in (alex, desk): go(p, 'security')
    for p, name in ((sam, 'phone security'), (alex, 'phone member'), (desk, 'computer security')):
        check(name + ': three real pictures', until(p, lambda: pictures(p) == 3) and loaded(p), pictures(p)); check(name + ': no security system', 'not a security system' in text(p) and 'Security mode' not in text(p) and 'DRAWING' not in text(p)); check(name + ': the events', until(p, lambda: p.locator('.event').count() == 5), p.locator('.event').count()); look(p, name); check(name + ': no scenes', p.locator('svg.scene').count() == 0)
    if SHOTS: desk.screenshot(path=str(SHOTS / 'computer-whole.png'), full_page=True); sam.screenshot(path=str(SHOTS / 'phone-whole.png'), full_page=True); alex.screenshot(path=str(SHOTS / 'member-whole.png'), full_page=True)
    check('texts stay text', sam.evaluate('window.hacked') is None and '<img src=x' in text(sam)); check('hidden words never arrive', not any(w in sam.content() for w in ('front_gate', 'hidden name', 'hidden_zone', 'attic')))
    n = sum('picture?' in u for u in sam.asked); first = sam.locator('.cam .tag').first.inner_text(); check('pictures renew themselves', until(sam, lambda: sam.locator('.cam .tag').first.inner_text() not in ('', first)) and sum('picture?' in u for u in sam.asked) > n)
    check('a picture has its time', ':' in first, first); check('the home’s time on a picture', near(first, time.time()), first); check('the home’s time on an event', near(text(sam, '.event small'), now - 600), text(sam, '.event small')); check('no picture is asked for twice', len({u for u in sam.asked if 'picture?' in u}) == len([u for u in sam.asked if 'picture?' in u])); thumbs = [u for u in sam.asked if 'cameras/event' in u and 'small' in u]; check('small pictures are asked for once', len(thumbs) == len(set(thumbs)), len(thumbs)); go(sam, 'home'); check('the home’s time on Home', until(sam, lambda: near(text(sam, '.tile .live .tag'), time.time())) and until(sam, lambda: near(text(sam, '.camera-line'), now - 600)), text(sam, '.camera-line')); go(sam, 'security'); until(sam, lambda: pictures(sam) == 3)
    press(sam, 'Animals 1'); check('filter', sam.locator('.event').count() == 1 and 'A fox' in text(sam, '.events')); press(sam, 'Garden gate', '.tabs'); check('filter by camera', sam.locator('.event').count() == 3); press(sam, 'All', '.tabs')
    sam.locator('.scrub').focus(); [sam.keyboard.press('ArrowLeft') for _ in range(3)]; check('slide through the day', 'Animal · Vegetable patch' in text(sam, '.scrub'), text(sam, '.scrub'))
    sam.get_by_label('Open Garden gate').click(); check('a bigger view', until(sam, lambda: pictures(sam, 'dialog') == 1) and any('size=big' in u for u in sam.asked)); look(sam, 'phone camera'); sam.locator('dialog').get_by_label('Next camera').click(); check('the next one', until(sam, lambda: pictures(sam, 'dialog') == 1 and 'Vegetable patch · 2 of 3' in text(sam, 'dialog'))); close(sam)

    # ---------- Clips ----------
    playing = "() => { const v = document.querySelector('dialog video'); return v && v.readyState >= 2 && v.currentTime > .3 && v.videoWidth > 0; }"
    for p, name in ((sam, 'phone clip'), (desk, 'computer clip')): press(p, 'Play the latest') if p is desk else p.locator('.event').first.click(); check(name + ': plays', until(p, lambda: p.evaluate(playing)), p.evaluate("(() => { const v = document.querySelector('dialog video'); return v ? [v.readyState, v.currentTime, v.error?.message, v.duration] : 'none'; })()") + [text(p, 'dialog')]); check(name + ': inline', p.evaluate("(() => { const v = document.querySelector('dialog video'); return v.hasAttribute('playsinline') && v.controls; })()")); look(p, name)
    sam.evaluate("document.querySelector('dialog video').currentTime = 4"); check('a clip can be wound on', until(sam, lambda: sam.evaluate("document.querySelector('dialog video').currentTime >= 4 && !document.querySelector('dialog video').seeking"))); check('fetched once for everyone', sum('clip.mp4' in a[1] and last in a[1] for a in box.asked) == 1)
    sam.locator('dialog').get_by_label('Earlier event').click(); check('an event without a clip', until(sam, lambda: 'no clip of this event' in text(sam, 'dialog') and sam.locator('dialog .clip img').evaluate('i => i.naturalWidth > 0'))); look(sam, 'phone no clip'); close(sam); close(desk); check('closing ends it', sam.locator('video').count() == 0 and until(sam, lambda: not house.plays))
    video, box.video = box.video, b'\0\0\0\x20ftypiso5' + b'broken' * 500; sam.locator('.event').filter(has_text='small box').click(); check('a broken clip says so and shows the picture', until(sam, lambda: 'can’t be played' in text(sam, 'dialog') and sam.locator('dialog .clip img').count() == 1), text(sam, 'dialog')); look(sam, 'phone broken clip'); close(sam); box.video = video
    new = box.add('veg_patch', 'dog', 0, None, says='A dog runs past.'); check('a new event shows up', until(sam, lambda: 'A dog runs past' in text(sam, '.event') and 'Now' in text(sam, '.event'), 16)); sam.locator('.event').first.click(); check('its clip is not ready', 'ready a moment after' in text(sam, 'dialog')); box.events[-1]['end_time'] = time.time(); check('and then it plays by itself', until(sam, lambda: sam.evaluate(playing), 15), text(sam, 'dialog')); close(sam)

    # ---------- Private, mute and pause ----------
    check('a member has no buttons', alex.locator('.camera-card button, .card.state button').count() == 0 and 'Only the owner can change this' in text(alex)); check('it says that Frigate keeps recording', all('Frigate keeps recording' in t for t in sam.locator('.camera-card').all_inner_texts())); check('nobody reads the list yet', 'hasn’t asked' in text(sam, '.card.state'))
    alex.locator('.event').filter(has_text='yellow coat').click(); check('Alex plays a clip', until(alex, lambda: alex.evaluate(playing))); card(sam, 'Garden gate').get_by_role('button', name='Make private').click(); check('private: gone for the owner', until(sam, lambda: pictures(sam) == 2 and sam.locator('.event').count() == 3 and 'Private' in text(sam, '.cam')), sam.locator('.event').count())
    check('private: a clip that plays is closed', until(alex, lambda: alex.locator('dialog').count() == 0)); check('private: and says why', until(alex, lambda: 'no longer shown' in alex.locator('body').inner_text())); check('private: gone for everyone', until(alex, lambda: pictures(alex) == 2 and alex.locator('.event').count() == 3 and 'Private: hidden' in text(alex, '.camera-card'))); look(sam, 'phone private'); look(alex, 'phone member private'); check('private: kept out of the bell', 'visitors' not in str(sam.evaluate("fetch('/api/cameras').then(r => r.text())")))
    sam.get_by_label('Open Garden gate').click(); check('private: no bigger view', text(sam, 'dialog .dark') == 'Private' and pictures(sam, 'dialog') == 0); look(sam, 'phone private camera'); close(sam); card(sam, 'Vegetable patch').get_by_role('button', name='Mute alerts').click(); check('muted', until(alex, lambda: 'Muted' in card(alex, 'Vegetable patch').inner_text()))
    press(sam, '1 hour'); check('the home’s time on a pause', until(sam, lambda: near(text(sam, '.card.state'), time.time() + 3600)), text(sam, '.card.state')); check('paused', until(sam, lambda: 'Paused until' in text(sam, '.card.state')) and until(alex, lambda: 'Paused until' in text(alex, '.card.state'))); sam.locator('.card.state').scroll_into_view_if_needed(); look(sam, 'phone paused'); desk.locator('.card.state').scroll_into_view_if_needed(); until(desk, lambda: 'Paused' in text(desk, '.card.state')); look(desk, 'computer paused'); press(sam, 'Turn alerts on'); press(sam, 'Until I turn them on'); check('paused for good', until(sam, lambda: 'until you turn them on' in text(sam, '.card.state')) and until(alex, lambda: 'until the owner turns them on' in text(alex, '.card.state')))
    # An old view: the other phone changed something in between
    with house.data.write() as c: before = leaf.controls(c)['version']; leaf.keep(c, 'version', before + 1); leaf.keep(c, 'muted:shed_cam', 1)
    card(sam, 'Workshop').get_by_role('button', name='Make private').click(); check('an old view is told and nothing changed', until(sam, lambda: 'Someone else changed that' in sam.locator('body').inner_text()) and 'Muted' in card(sam, 'Workshop').inner_text() and 'Show again' not in card(sam, 'Workshop').inner_text())
    card(sam, 'Garden gate').get_by_role('button', name='Show again').click(); check('shown again', until(sam, lambda: pictures(sam) == 3))

    # ---------- Trouble ----------
    box.fps['veg_patch'] = 0; tile = sam.get_by_label('Open Vegetable patch'); check('a camera that is gone shows no old picture', until(sam, lambda: 'No picture since' in tile.inner_text() and tile.locator('img').count() == 0, 16), tile.inner_text()); check('the home’s time without a picture', near(tile.inner_text(), time.time()), tile.inner_text()); sam.evaluate('scrollTo(0, 0)'); sam.locator('.cams').evaluate('e => e.scrollTo(300, 0)'); look(sam, 'phone no picture'); box.fps['veg_patch'] = 5
    box.trick = lambda h: h.send(500, {'message': 'hidden'}) or True
    for p in (sam, alex, desk): check('Frigate gone: no pictures, no events, and why', until(p, lambda: pictures(p) == 0 and 'odd answer' in text(p) and p.locator('.event').count() == 0 and 'No picture since' in text(p, '.cams') and 'Nothing seen' not in text(p), 16), text(p, '.cams'))
    look(sam, 'phone trouble'); look(desk, 'computer trouble'); go(sam, 'home'); check('home says it too', until(sam, lambda: 'odd answer' in text(sam, '.camera-line') and pictures(sam, '.tile') == 0)); look(sam, 'phone home trouble'); box.trick = None; check('and back', until(sam, lambda: pictures(sam, '.tile') == 1, 16) and until(desk, lambda: pictures(desk) == 3, 16))
    ctx_t, tiny = open_page(ctx=b.new_context(reduced_motion='reduce', locale='en-US', timezone_id='America/St_Johns', storage_state=ctx_s.storage_state(), **SIZES['small'])); go(tiny, 'security'); until(tiny, lambda: pictures(tiny) == 3); look(tiny, 'small security'); tiny.locator('.card.state').scroll_into_view_if_needed(); look(tiny, 'small alerts'); tiny.locator('.event').first.click(); until(tiny, lambda: tiny.evaluate(playing)); look(tiny, 'small clip'); ctx_t.close()
    for i, name in enumerate(['oled', 'slate', 'midnight', 'forest', 'terminal', 'paper', 'lavender', 'rose', 'sand']): desk.evaluate("([t, l]) => { document.documentElement.dataset.theme = t; document.documentElement.style.colorScheme = l; }", [name, 'dark' if i < 5 else 'light']); desk.wait_for_timeout(60); check(name + ' readable', not desk.evaluate(WEAK), desk.evaluate(WEAK))
    go(sam, 'lists'); sam.wait_for_timeout(700); before = len([u for u in sam.asked if '/api/cameras' in u]); sam.wait_for_timeout(5600); check('other pages ask nothing', len([u for u in sam.asked if '/api/cameras' in u]) == before)
    for n in range(20): box.add('front_gate', 'person', 3000 - n * 60)
    check('a busy day: the newest ones, and a button', until(desk, lambda: desk.locator('.event').count() == 8 and 'Show all 2' in text(desk), 16), desk.locator('.event').count()); look(desk, 'computer busy'); desk.get_by_role('button', name='Show all 2').click(); check('a busy day: all of them', until(desk, lambda: desk.locator('.event').count() > 20)); press(desk, 'Show fewer'); check('a busy day: fewer again', desk.locator('.event').count() == 8)
    box.events.clear(); check('a quiet day', until(desk, lambda: 'Nothing seen today' in text(desk), 16)); look(desk, 'computer quiet')
    house.feed.shutdown(); house.feed.server_close(); house.feed = None; check('without TwoKnock it says so', until(desk, lambda: 'Not connected' in text(desk, '.card.state') and not desk.get_by_role('button', name='30 min').is_visible() and not desk.get_by_role('button', name='Unmute alerts').first.is_visible()), text(desk, '.card.state')); look(desk, 'computer no TwoKnock')
    house.shutdown(); house.server_close(); check('server gone: no pictures', until(desk, lambda: pictures(desk) == 0 and 'No answer from your home server' in text(desk), 20), text(desk))
    # WebKit's own player tries to add styles of its own, which the page's rules refuse. The player works and looks right without them.
    for p in (sam, alex, desk): p.problems = [x for x in p.problems if not (ENGINE == 'webkit' and 'Refused to apply a stylesheet' in x) and 'ERR_CONNECTION' not in x and 'access control' not in x and 'Could not connect' not in x]; check('no errors', not p.problems, p.problems)
    b.close()
print(f'{ENGINE}: {done - len(bad)} of {done} checks passed'); sys.exit(bool(bad))
