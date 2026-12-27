"""Uses the real calendar and weather on Home in a real browser, with the home server and stand-ins for the providers.
   python3 tests/days_browser.py [chromium|webkit] [folder for pictures]"""
import datetime, itertools, sys, tempfile, threading, time, types, zoneinfo
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True; sys.path.insert(0, str(ROOT / 'server'))
import cameras, days, fakes, porchleaf as leaf, services
from fakes import Frigate, Shelf, Sky, event, file
from looking import FLOWS, SMALL, NAMELESS, WEAK
ENGINE = sys.argv[1] if len(sys.argv) > 1 else 'chromium'
SHOTS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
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
def clean(words): return '\n'.join(line for line in words.replace('\u202f', ' ').split('\n') if line.strip())
def text(p, where='main'): return clean(p.locator(where).first.inner_text())
def texts(p, where): return [clean(one) for one in p.locator(where).all_inner_texts()]
def close(p): p.keyboard.press('Escape'); p.wait_for_timeout(150)
def tile(p, kind): return text(p, '.tile[data-kind=%s]' % kind)
def open_tile(p, kind): p.locator('.tile[data-kind=%s] .hit' % kind).click(position={'x': 40, 'y': 70}); p.wait_for_selector('dialog[open]')

# The home is in Nepal, the phones are in Newfoundland, and the time is made up: "now" for the server and the pages.
HOME, moment = zoneinfo.ZoneInfo('Asia/Kathmandu'), [0]
def at(words, zone=HOME): moment[0] = datetime.datetime.strptime(words, '%Y-%m-%d %H:%M').replace(tzinfo=zone).timestamp()
for one in (days, services, fakes): one.time = types.SimpleNamespace(**{**vars(time), 'time': lambda: moment[0]})
at('2026-03-05 14:20'); shelf, sky, box = Shelf(), Sky(), Frigate(); sky.ahead = 20700; days.Weather.FROM = sky.where; days.Link.FRESH = days.Weather.FRESH = 0; days.Web.pause = lambda one: 0
def here(start, end='', name='Asia/Kathmandu'): return [';TZID=%s:%s' % (name, one) if one else '' for one in (start, end)]
FAMILY = [event('Dinner with Alex', *here('20260305T183000', '20260305T200000')), event('Morning run', *here('20260305T063000', '20260305T070000')), event('Trip to the coast', ';VALUE=DATE:20260307', ';VALUE=DATE:20260309'), event('Piano lesson', *here('20260211T160000', '20260211T164500'), 'RRULE:FREQ=WEEKLY'), event('Call with the office in New York', *here('20260309T100000', '20260309T110000', 'America/New_York')), event('Cake for a birthday that is celebrated with a very long name and many, many words', ';VALUE=DATE:20260306')]
SCHOOL = [event('<img src=x onerror="window.hacked=1">', *here('20260306T100000', '20260306T130000')), event('Night at the museum', *here('20260309T200000', '20260310T080000'))]
shelf.files.update({'/family': lambda: file(*FAMILY), '/school': lambda: file(*SCHOOL)})
def calendar(*names): return days.Calendar('calendar', None, {**{'calendar ' + name: '%s, %s' % (name.capitalize(), shelf.link('/' + name)) for name in names or ('family', 'school')}, 'timezone': HOME.key})
def weather(place='Anytown'): one = days.Weather('Open-Meteo', None, {'latitude': '1', 'longitude': '2', 'place': place, 'unit': 'C'}); one.zone = HOME; return one
def cams(): return cameras.Cameras('Frigate', box.where, {'camera one': 'front_gate, Garden gate', 'timezone': HOME.key})
house = leaf.House(leaf.Data(Path(tempfile.mkdtemp()) / 'home.db'), 0, '', {'calendar': calendar(), 'weather': weather()}); threading.Thread(target=house.serve_forever, kwargs={'poll_interval': .05}, daemon=True).start(); URL = 'http://127.0.0.1:%d/' % house.server_port
SIZES = {'phone': dict(viewport={'width': 402, 'height': 874}, device_scale_factor=2, has_touch=True, is_mobile=ENGINE == 'chromium'), 'small': dict(viewport={'width': 320, 'height': 640}), 'computer': dict(viewport={'width': 1280, 'height': 860}, device_scale_factor=2)}

with sync_playwright() as pw:
    b = getattr(pw, ENGINE).launch()
    def open_page(size='phone', state=None, zone='America/St_Johns'):
        ctx = b.new_context(reduced_motion='reduce', locale='en-US', timezone_id=zone, storage_state=state, **SIZES[size]); p = ctx.new_page(); p.problems = []; p.clock.set_fixed_time(moment[0])
        p.on('console', lambda m: p.problems.append(m.text) if m.type in ('error', 'warning') and 'Failed to load resource' not in m.text else None); p.on('pageerror', lambda e: p.problems.append(str(e)))
        p.on('request', lambda r: p.problems.append('outside request ' + r.url) if not r.url.startswith((URL, 'data:', 'blob:')) else None); p.goto(URL); p.wait_for_selector('main h1'); return p
    sam = open_page()
    for label, value in (('Setup code', house.code), ('Your name', 'Sam'), ('Password', 'green kettle on tuesday')): sam.get_by_label(label, exact=True).fill(value)
    sam.locator('main form button[type=submit]').click(); sam.wait_for_selector('.tile'); who = sam.context.storage_state()
    def again(p, **programs):
        if programs: house.programs = programs.pop('programs', programs)
        p.clock.set_fixed_time(moment[0]); p.reload(); p.wait_for_selector('.tile')
        return until(p, lambda: 'Looking' not in tile(p, 'calendar') + (tile(p, 'weather') if p.locator('.tile[data-kind=weather]').count() else ''))
    pages = {'phone': sam, 'small': open_page('small', who), 'computer': open_page('computer', who)}

    # ---------- Every size ----------
    for size, p in pages.items():
        check(size + ': both are read', until(p, lambda: 'Dinner' in tile(p, 'calendar') and '12°' in tile(p, 'weather')), tile(p, 'calendar') + tile(p, 'weather')); said = tile(p, 'calendar'); check(size + ': today at home', said.split('\n')[:2] == ['Today', '5'] and '6:30 PM' in said and 'run' not in said, said)
        said = tile(p, 'weather'); check(size + ': the weather', all(w in said for w in ('Anytown', 'Partly cloudy', 'H 15° · L 3° · 40% rain', 'Open-Meteo')), said); look(p, size + ' home')
        open_tile(p, 'calendar'); said = text(p, 'dialog'); rows = texts(p, 'dialog h3, dialog .result')
        check(size + ': the week', rows == ['Today', 'Dinner with Alex\n6:30 PM – 8:00 PM · Family', 'Tomorrow', 'Cake for a birthday that is celebrated with a very long name and many, many words\nAll day · Family', '<img src=x onerror="window.hacked=1">\n10:00 AM – 1:00 PM · School', 'Saturday', 'Trip to the coast\nAll day · Family', 'Sunday', 'Trip to the coast\nAll day · Family', 'Monday', 'Call with the office in New York\n7:45 PM – 8:45 PM · Family', 'Night at the museum\nFrom 8:00 PM · School', 'Tuesday', 'Night at the museum\nUntil 8:00 AM · School', 'Wednesday', 'Piano lesson\n4:00 PM – 4:45 PM · Family'], rows)
        look(p, size + ' week'); check(size + ': nothing hidden is shown', 'hidden' not in p.content().split('<main')[1].replace('hidden=""', '').replace('aria-hidden', '')); close(p)
        open_tile(p, 'weather'); said = text(p, 'dialog'); rows = texts(p, 'dialog .result'); check(size + ': twelve hours', len(rows) == 12 and rows[0].split('\n')[0] == 'Now' and rows[1].startswith('3 PM') and 'Rain, 40% chance' in rows[4], rows); check(size + ': where it is from', all(w in said for w in ('Weather in Anytown', 'Weather data by Open-Meteo.com', 'CC BY 4.0', 'rounded and shortened', 'storm warnings')), said)
        check(size + ': the links', p.locator('dialog a').evaluate_all('all => all.map(a => a.href + a.rel)') == ['https://open-meteo.com/noopener noreferrer', 'https://creativecommons.org/licenses/by/4.0/noopener noreferrer']); p.locator('dialog a').first.scroll_into_view_if_needed(); look(p, size + ' hours'); close(p)
    check('a title is only text', not any(p.evaluate('window.hacked') for p in pages.values()))
    sam.get_by_label('Next day').click(); said = tile(sam, 'calendar'); check('the next day', said.split('\n')[:2] == ['Friday', '6'] and 'All day · +1 more' in said, said); sam.get_by_label('Next hour').click(); said = tile(sam, 'weather'); check('the next hour', said.startswith('3 PM'), said)
    for _ in range(5): sam.get_by_label('Next day').click()
    check('the last day', 'Piano' in tile(sam, 'calendar'), tile(sam, 'calendar')); sam.locator('.tile[data-kind=calendar] .hit').focus(); sam.keyboard.press('ArrowLeft'); check('the arrow keys', 'museum' in tile(sam, 'calendar'), tile(sam, 'calendar'))

    # ---------- Find and Chat ----------
    def find(p, words):
        p.locator('.type form>input').fill(words); p.locator('.bits').get_by_role('button', name='Find', exact=True).click(); said = text(p, 'dialog'); close(p); p.locator('.type form>input').fill(''); return said
    said = find(sam, 'coast'); check('find: a trip shows once', said.count('Trip to the coast') == 1 and 'Calendar · Saturday, All day' in said, said); check('find: at home’s time', 'Monday, 7:45 PM' in find(sam, 'new york')); check('find: no sample events', 'Nothing found' in find(sam, 'movie night'))
    def ask(p, words): p.evaluate("location.hash = 'chat'"); p.wait_for_selector('body[data-page=chat] main input'); p.locator('main form input').fill(words); p.keyboard.press('Enter'); p.wait_for_timeout(700); return text(p)
    check('chat: does not call the sample real', 'doesn’t look at your real weather' in ask(sam, 'What’s the weather?') and 'doesn’t look at your real calendar' in ask(sam, 'What’s next today?'), text(sam)); sam.evaluate("location.hash = 'home'"); sam.wait_for_selector('.tile')

    # ---------- One true line for every mix ----------
    make = {'cameras': cams, 'calendar': calendar, 'weather': weather}
    for mix in itertools.chain.from_iterable(itertools.combinations(make, n) for n in range(4)):
        again(sam, programs={kind: make[kind]() for kind in mix}); said = text(sam, '.fact'); names = ' and '.join(filter(None, (', '.join(mix[:-1]), *mix[-1:]))); want = 'Lists are shared' + (', %s %s real' % (names, 'is' if mix in (('calendar',), ('weather',)) else 'are') if mix else '') + ('' if len(mix) == 3 else ', the rest is sample data'); check('says what is real: ' + (names or 'nothing'), said == want, said)
        check('sample blocks: ' + (names or 'nothing'), ('Dinner with Alex' in tile(sam, 'calendar'), 'Open-Meteo' in tile(sam, 'weather')) == (True, 'weather' in mix), tile(sam, 'weather')); open_tile(sam, 'calendar'); check('names a sample: ' + (names or 'nothing'), ('Sample calendar' in text(sam, 'dialog')) == ('calendar' not in mix)); close(sam)
    shot(sam, 'all-real')

    # ---------- Midnight and clock changes, with phones elsewhere ----------
    for zone in ('America/St_Johns', 'Pacific/Auckland', 'Asia/Kathmandu'):
        at('2026-03-05 23:58'); house.programs = {'calendar': calendar(), 'weather': weather()}; p = open_page('phone', who, zone); until(p, lambda: 'Clear' in tile(p, 'calendar')); said = tile(p, 'calendar'); check(zone + ': before midnight', said.split('\n')[:2] == ['Today', '5'] and 'Clear from here' in said and 'Fri All day' in said, said)
        at('2026-03-06 00:02'); again(p); said = tile(p, 'calendar'); check(zone + ': after midnight', said.split('\n')[:2] == ['Today', '6'] and 'Cake' in said, said); check(zone + ': the hour at home', 'Anytown' in tile(p, 'weather')); p.get_by_label('Next hour').click(); check(zone + ': the next hour at home', tile(p, 'weather').startswith('1 AM'), tile(p, 'weather')); check(zone + ': nothing went wrong', not p.problems, p.problems); p.context.close()
    old, HOME = HOME, zoneinfo.ZoneInfo('Europe/Paris'); keep, FAMILY = FAMILY, [event('Night shift', *here('20260102T220000', '20260103T060000', 'Europe/Paris'), 'RRULE:FREQ=DAILY'), event('Skipped hour', *here('20260329T023000', '20260329T024500', 'Europe/Paris')), event('Talk from Boston', *here('20260302T100000', '20260302T110000', 'America/New_York'), 'RRULE:FREQ=WEEKLY')]
    for zone in ('America/St_Johns', 'Asia/Tokyo'):
        at('2026-03-28 12:00', HOME); sky.ahead = 3600; house.programs = {'calendar': calendar('family'), 'weather': weather()}; p = open_page('phone', who, zone); until(p, lambda: 'Night' in tile(p, 'calendar')); open_tile(p, 'calendar'); rows = texts(p, 'dialog h3, dialog .result')
        check(zone + ': the night the clocks change', rows[:7] == ['Today', 'Night shift\nFrom 10:00 PM', 'Tomorrow', 'Night shift\nUntil 6:00 AM', 'Skipped hour\n3:30 AM – 3:45 AM', 'Night shift\nFrom 10:00 PM', 'Monday'] and 'Talk from Boston\n4:00 PM – 5:00 PM' in rows, rows); p.context.close()
    HOME, FAMILY = old, keep; at('2026-03-05 14:20'); sky.ahead = 20700

    # ---------- When something is wrong ----------
    FAMILY.append(event('Odd', ';TZID=Nowhere:20260306T100000')); again(sam, programs={'calendar': calendar(), 'weather': weather()}); check('one event can’t be read', 'Not all of it is here' in tile(sam, 'calendar'), tile(sam, 'calendar')); open_tile(sam, 'calendar'); said = text(sam, 'dialog'); check('it says which calendar', 'One event in “Family” can’t be read for sure' in said and 'Nothing planned' not in said, said); look(sam, 'phone odd event'); close(sam); FAMILY.pop()
    files, shelf.files = shelf.files, {}; sky.trick = lambda h: h.send(500, b'hidden') or True; again(sam, programs={'calendar': calendar(), 'weather': weather()}); check('no calendar', 'Can’t be read' in tile(sam, 'calendar') and 'Dinner' not in tile(sam, 'calendar'), tile(sam, 'calendar')); check('no weather', 'Unknown' in tile(sam, 'weather') and 'Open-Meteo doesn’t answer.' in tile(sam, 'weather') and '°' not in tile(sam, 'weather'), tile(sam, 'weather')); look(sam, 'phone nothing works')
    for kind, want in (('calendar', 'The calendar “School” can’t be opened'), ('weather', 'Open-Meteo doesn’t answer.')): open_tile(sam, kind); check('why: ' + kind, want in text(sam, 'dialog'), text(sam, 'dialog')); look(sam, 'phone why ' + kind); close(sam)
    shelf.files, sky.trick = files, None; again(sam, programs={'calendar': calendar(), 'weather': weather()}); check('it is back', 'Dinner' in tile(sam, 'calendar') and '12°' in tile(sam, 'weather'))
    shelf.files, sky.trick = {}, lambda h: h.send(500, b'hidden') or True; moment[0] += 2820; again(sam); sam.wait_for_timeout(2500); said = tile(sam, 'weather'); check('older weather says so', 'Read 47 min ago' in said and '12°' in said, said); open_tile(sam, 'weather'); check('and why', 'Open-Meteo doesn’t answer. This is from 47 min ago.' in text(sam, 'dialog'), text(sam, 'dialog')); look(sam, 'phone older weather'); close(sam)
    open_tile(sam, 'calendar'); said = text(sam, 'dialog'); check('an older calendar says so', 'This is what it last said, 47 min ago.' in said and 'Dinner with Alex' in said, said); close(sam)
    moment[0] += 900; again(sam); check('too old is gone', until(sam, lambda: 'Unknown' in tile(sam, 'weather')) and '°' not in tile(sam, 'weather'), tile(sam, 'weather'))
    shelf.files, sky.trick = files, None; again(sam, programs={'calendar': calendar(), 'weather': weather()}); house.shutdown(); house.server_close(); sam.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); until(sam, lambda: 'No answer' in text(sam, 'body')); until(sam, lambda: 'Read' in tile(sam, 'calendar')); check('without the home server', 'Read just now' in tile(sam, 'calendar') and 'Read just now' in tile(sam, 'weather'), tile(sam, 'calendar') + tile(sam, 'weather'))
    for name, p in pages.items(): check(name + ': nothing went wrong and nothing outside was asked', not p.problems, p.problems)
    b.close()
print(f'{ENGINE}: {done - len(bad)} of {done} checks passed'); sys.exit(bool(bad))
