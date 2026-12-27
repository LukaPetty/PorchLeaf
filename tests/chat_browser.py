"""Uses the chat with your own AI in a real browser, with the home server and a pretend AI. No model is needed.
   python3 tests/chat_browser.py [chromium|webkit] [folder for pictures]"""
import sys, tempfile, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True; sys.path.insert(0, str(ROOT / 'server'))
import chat, porchleaf as leaf
from fakes import Brain, said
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
        p.wait_for_timeout(60)
    return False
def sound(p, name):
    for what, js in (('fits', FLOWS), ('named', NAMELESS), ('readable', WEAK), ('big enough to tap', SMALL)): found = p.evaluate(js); check(f'{name}: {what}', not found, found)
def theme(p, light): p.evaluate("light => { document.documentElement.dataset.theme = light ? 'paper' : 'oled'; document.documentElement.style.colorScheme = light ? 'light' : 'dark'; }", light); p.wait_for_timeout(60)
def look(p, name):
    for light in (False, True):
        theme(p, light); sound(p, name + (' light' if light else ''))
        if SHOTS: SHOTS.mkdir(parents=True, exist_ok=True); p.screenshot(path=str(SHOTS / (name.replace(' ', '-') + ('-light' if light else '-dark') + '.png')))
    theme(p, False)
def text(p, where='main'): return '\n'.join(line for line in p.locator(where).first.inner_text().split('\n') if line.strip())
def close(p): p.keyboard.press('Escape'); p.wait_for_timeout(150)
FIELD, BUSY = 'main form textarea', '.talk .row button:text-is("Stop")'
def ask(p, words): p.locator(FIELD).fill(words); p.keyboard.press('Enter')
def reply(p): return text(p, '.talk section .reply') if p.locator('.talk section').count() else ''
def ended(p): return until(p, lambda: p.locator('.talk section').count() and not p.locator(BUSY).count() and not p.evaluate("document.querySelector('.type button[type=submit]').disabled"))
def wake(p): p.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
def hide(p, on): p.evaluate("on => { Object.defineProperty(document, 'hidden', {value: on, configurable: true}); document.dispatchEvent(new Event('visibilitychange')); }", on)

brain = Brain(); folder = Path(tempfile.mkdtemp()); port = 0
def start(**more):
    global house, port
    programs = {} if more.get('off') else {'chat': chat.Chat('your AI', None, {'address': 'http://127.0.0.1:%d' % brain.where[2], 'model': 'pretend-model', **more})}
    house = leaf.House(leaf.Data(folder / 'home.db'), port, '', programs); port = house.server_port; threading.Thread(target=house.serve_forever, kwargs={'poll_interval': .05}, daemon=True).start()
def stop(): house.shutdown(); house.server_close()
start(); URL = 'http://127.0.0.1:%d/' % port
SIZES = {'phone': dict(viewport={'width': 402, 'height': 874}, device_scale_factor=2, has_touch=True, is_mobile=ENGINE == 'chromium'), 'small': dict(viewport={'width': 320, 'height': 640}), 'computer': dict(viewport={'width': 1280, 'height': 860}, device_scale_factor=2)}
NICE = '''Yes, a stew keeps well. **Cool it first**, then use a flat box.

## How long
1. In the fridge: up to three days
2. In the freezer: about three months
   - leave a little room in the box

Write the date on it with `tape`:

```
beef stew
frozen March 5, a rather long label that does not fit on a small phone at all
```'''
NASTY = '<img src=x onerror="window.hacked=1"><script>window.hacked=1</script>\n\n![pic](https://evil.example/a.png) [tap me](javascript:window.hacked=1) https://evil.example/' + 'long' * 60 + '\n\n# <svg onload=window.hacked=1>\n- **<b>x</b>**\n\n| a | b |\n|---|---|'

with sync_playwright() as pw:
    b = getattr(pw, ENGINE).launch()
    def open_page(size='phone', state=None, where='', wait='main h1'):
        ctx = b.new_context(reduced_motion='reduce', locale='en-US', storage_state=state, **SIZES[size]); p = ctx.new_page(); p.problems = []
        p.on('console', lambda m: p.problems.append(m.text) if m.type in ('error', 'warning') and 'Failed to load resource' not in m.text else None); p.on('pageerror', lambda e: p.problems.append(str(e)))
        p.on('request', lambda r: p.problems.append('outside request ' + r.url) if not r.url.startswith((URL, 'data:', 'blob:')) else None); p.goto(URL + where); p.wait_for_selector(wait); return p
    def join(p, labels):
        for label, value in labels: p.get_by_label(label, exact=True).fill(value)
        p.locator('main form button[type=submit]').click(); p.wait_for_selector('.tile')
    def to_chat(p): p.evaluate("location.hash = 'chat'"); p.wait_for_selector('body[data-page=chat] ' + FIELD)
    def again(p): p.reload(); p.wait_for_selector(FIELD); p.wait_for_timeout(250)
    sam = open_page(); join(sam, (('Setup code', house.code), ('Your name', 'Sam'), ('Password', 'green kettle on tuesday'))); who = sam.context.storage_state()
    link = sam.evaluate("fetch('/api/invite', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'}).then(r => r.json()).then(r => r.secret)")
    alex = open_page(where='#join=' + link); join(alex, (('Your name', 'Alex'), ('Password', 'blue ladder by the shed')))
    check('home says it is real', text(sam, '.fact') == 'Lists are shared, chat is real, the rest is sample data', text(sam, '.fact'))

    # ---------- Every size ----------
    pages = {'phone': sam, 'small': open_page('small', who), 'computer': open_page('computer', who)}
    for size, p in pages.items():
        to_chat(p); p.wait_for_timeout(200); p.get_by_label('New chat').click(); said_ = text(p); check(size + ': the empty chat says what it can’t do', all(w in said_ for w in ('It can be wrong', 'doesn’t see your lists, reminders, calendar or cameras', 'can’t change anything', 'person who runs it could read the file')) and 'cloud' not in said_, said_); look(p, size + ' empty')
        brain.plan = [said(reasoning_content='secret plan'), .9, NICE[:60], .9, NICE[60:]]; ask(p, 'Can I freeze beef stew?'); check(size + ': it is thinking', until(p, lambda: 'Thinking…' in text(p, '.talk'))); check(size + ': the box is empty again', until(p, lambda: p.locator(FIELD).input_value() == ''))
        check(size + ': it grows', until(p, lambda: 'Writing…' in text(p, '.talk') and 'stew keeps' in reply(p))); look(p, size + ' writing') if size == 'phone' else None; check(size + ': it ends', ended(p)); check(size + ': no thinking is shown', 'secret' not in p.content())
        check(size + ': formatting', [p.locator('.reply ' + tag).count() for tag in ('strong', 'h3', 'li', 'pre', 'p')] == [1, 1, 3, 1, 2] and '**' not in reply(p), reply(p)); check(size + ': it says so to a screen reader', 'has ended' in text(p, '.hush')); look(p, size + ' answer')
        p.get_by_label('Your chats').click(); p.wait_for_selector('dialog .result'); look(p, size + ' chats'); close(p)

    # ---------- What it writes is only text ----------
    brain.plan = [NASTY[i:i + 7] for i in range(0, len(NASTY), 7)]; ask(sam, '<b>Sam</b> asks\nand **more**'); ended(sam); check('hostile words stay words', '<img src=x' in reply(sam) and '![pic](https://evil.example/a.png)' in reply(sam) and not sam.evaluate('window.hacked'), reply(sam)); check('nothing to tap or load in it', not sam.locator('.talk :is(a, img, script, svg, iframe, b)').count()); check('my own words too', sam.locator('.said').first.text_content() == '<b>Sam</b> asks\nand **more**' and sam.locator('.said').first.evaluate('e => e.getBoundingClientRect().height') > 45); look(sam, 'phone hostile')

    # ---------- The box ----------
    box = sam.locator(FIELD); box.fill('One'); low = box.bounding_box()['height']; sam.keyboard.press('Shift+Enter'); sam.keyboard.type('two'); check('a new line', box.input_value() == 'One\ntwo'); check('the box grows', box.bounding_box()['height'] > low); box.fill('\n'.join('line %d' % n for n in range(40))); check('but not forever', box.bounding_box()['height'] <= 173); look(sam, 'phone long message')
    asked = len(brain.wants); box.fill('日本'); box.evaluate("e => e.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', isComposing: true, bubbles: true, cancelable: true}))"); sam.wait_for_timeout(200); check('Enter that picks a word sends nothing', len(brain.wants) == asked and box.input_value() == '日本'); box.fill('   '); sam.keyboard.press('Enter'); sam.wait_for_timeout(200); check('nothing to send', len(brain.wants) == asked)
    sam.set_viewport_size({'width': 402, 'height': 430}); box.fill('Hi'); at = box.bounding_box(); check('with a keyboard open the box is in view', at['y'] >= 0 and at['y'] + at['height'] < 430, at); sam.set_viewport_size(SIZES['phone']['viewport'])

    # ---------- Two devices, a locked phone and a reload ----------
    other = open_page('computer', who, '#chat', FIELD); sam.get_by_label('New chat').click(); brain.plan = ['One ', 1.2, 'two ', 1.2, 'three']; ask(sam, 'Count'); until(sam, lambda: 'One' in reply(sam)); again(other); check('the other device follows', until(other, lambda: 'One' in reply(other)) and other.locator(BUSY).count() == 1)
    hide(sam, True); had = reply(sam); check('the other sees the end', until(other, lambda: 'three' in reply(other))); check('a locked phone asks nothing', reply(sam) == had); hide(sam, False); check('and has it all when it is back', until(sam, lambda: reply(sam) == 'One two three'), reply(sam))
    ask(other, 'Again'); until(other, lambda: 'One' in reply(other)); again(other); check('a reload in the middle', until(other, lambda: reply(other) == 'One two three'), reply(other)); check('the first device sees that question too', until(sam, lambda: 'Again' in text(sam, '.said')))
    brain.plan = ['One ', 30]; ask(sam, 'Never ends'); until(sam, lambda: 'One' in reply(sam)); brain.hung_up.clear(); wake(other); until(other, lambda: other.locator(BUSY).count()); box.fill('Too early'); sam.keyboard.press('Enter'); sam.wait_for_timeout(200); check('one at a time, and the words stay', box.input_value() == 'Too early' and 'Wait for the answer' in text(sam, 'body')); other.locator(BUSY).click(); check('stop from the other device', until(sam, lambda: 'You stopped this answer.' in text(sam, '.talk'))); check('the AI stops too', brain.hung_up.wait(5)); look(sam, 'phone stopped')
    brain.plan = ['Fine']; sam.get_by_role('button', name='Try again').click(); check('try again', until(sam, lambda: reply(sam) == 'Fine')); check('with one answer', sam.locator('.talk section').count() == 3 and not sam.get_by_role('button', name='Try again').count())

    # ---------- When something is wrong ----------
    brain.trick = lambda h: h.send(400, {'error': {'type': 'exceed_context_size_error', 'message': 'hidden'}}) or True; box.fill(''); ask(sam, 'Too much'); check('too long for the model', until(sam, lambda: 'too long for the model' in text(sam, '.talk section')), text(sam, '.talk')); look(sam, 'phone refused'); brain.trick = None
    stop(); start(context='1024'); brain.plan = ['Word ' * 300]; again(sam); sam.get_by_label('New chat').click()
    for n in range(3): ask(sam, 'Question %d' % n); until(sam, lambda: 'Question %d' % n in text(sam, '.said') if sam.locator('.said').count() else False); ended(sam)
    check('older messages are left out, and it says so', 'no longer gets the oldest' in text(sam, '.talk section'), text(sam, '.talk section')[:300]); check('they really are', len(brain.wants[-1]['messages']) < 6); look(sam, 'phone long chat')
    brain.plan = ['Half', 30]; ask(sam, 'Restart'); until(sam, lambda: reply(sam) == 'Half'); stop(); wake(sam); check('without the server it says so', until(sam, lambda: 'No answer from your home server.' in text(sam, '.note')), text(sam, '.note') if sam.locator('.note:not([hidden])').count() else ''); check('and keeps what it had', reply(sam) == 'Half'); box.fill('Is it on?'); sam.keyboard.press('Enter'); sam.wait_for_timeout(1500); check('the words stay in the box', box.input_value() == 'Is it on?'); look(sam, 'phone offline')
    start(); check('after a restart it is cut off', until(sam, lambda: 'This answer was cut off.' in text(sam, '.talk section')), text(sam, '.talk section')); check('the note goes', not sam.locator('.note:not([hidden])').count()); brain.plan = ['Yes']; box.press('Enter'); check('and it goes on', until(sam, lambda: reply(sam) == 'Yes')); check('asked once', sum('Is it on?' in one['messages'][-1]['content'] for one in brain.wants) == 1)

    # ---------- From Home, and whose chats these are ----------
    to_chat(alex); check('Alex sees none of it', 'Hello, Alex' in text(alex) or 'Hello' in text(alex), text(alex)); alex.get_by_label('Your chats').click(); check('and has no chats', until(alex, lambda: 'No chats yet.' in text(alex, 'dialog')), text(alex, 'dialog')); close(alex)
    alex.evaluate("location.hash = 'home'"); alex.wait_for_selector('.tile'); alex.locator('.type form>input').fill('Tell me a story'); alex.locator('.type form>input').press('Enter'); alex.wait_for_selector(FIELD); check('Home hands over the question', until(alex, lambda: reply(alex) == 'Yes') and 'Tell me a story' in text(alex, '.said')); check('it isn’t in Sam’s', 'story' not in text(sam)); before = len(brain.wants); alex.reload(); alex.wait_for_selector(FIELD); check('a reload opens it and asks nothing again', until(alex, lambda: reply(alex) == 'Yes') and len(brain.wants) == before)
    sam.evaluate("location.hash = 'style'"); sam.wait_for_selector('body[data-page=style] main h1'); check('Settings says where chats are', 'Your chats with the AI are there too' in text(sam)); to_chat(sam)
    chats = lambda p: p.locator('dialog .result')
    sam.get_by_label('Your chats').click(); chats(sam).first.wait_for(); count = chats(sam).count(); check('Sam’s chats are there', count >= 5 and 'Tell me' not in text(sam, 'dialog'), count); chats(sam).last.locator('.opens').click(); check('open an old one', until(sam, lambda: 'beef stew' in text(sam, '.said')) and not sam.locator('dialog[open]').count())
    wake(other); other.get_by_label('Your chats').click(); chats(other).last.wait_for(); chats(other).last.locator('.b').click(); check('it asks first', 'Really?' in text(other, 'dialog') and chats(other).count() == count); chats(other).last.locator('.b').click(); check('one is deleted', until(other, lambda: chats(other).count() == count - 1)); wake(sam); check('and gone on the other device', until(sam, lambda: 'deleted on another device' in text(sam)), text(sam)); look(sam, 'phone deleted')
    for _ in range(2): other.locator('dialog .row.start .b').last.click(); other.wait_for_timeout(150)
    check('all are deleted', until(other, lambda: 'No chats yet.' in text(other, 'dialog'))); check('Alex’s stay', len(alex.evaluate("fetch('/api/chats').then(r => r.json())")['chats']) == 1); close(other)

    # ---------- Signed out, or removed, while it writes ----------
    brain.plan = ['Slow ', 1.5, 'end']; other.get_by_label('New chat').click(); ask(other, 'Then I leave'); until(other, lambda: 'Slow' in reply(other)); other.evaluate("fetch('/api/signout', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'})"); check('signed out: the chat is off the screen', until(other, lambda: not other.locator('.talk').count(), 12), text(other, 'body')[:200])
    back = open_page('phone'); join(back, (('Your name', 'Sam'), ('Password', 'green kettle on tuesday'))); to_chat(back); check('and complete after signing in again', until(back, lambda: reply(back) == 'Slow end'), text(back))
    brain.plan = ['Slow ', 30]; brain.hung_up.clear(); ask(alex, 'Am I still here?'); until(alex, lambda: 'Slow' in reply(alex)); back.evaluate("location.hash = 'people'"); back.get_by_label('Change Alex').click(); check('it says that chats go too', 'also deletes their chats' in text(back, 'dialog'), text(back, 'dialog'))
    for name in ('Remove Alex', 'Remove for good?'): back.locator('dialog').get_by_role('button', name=name).click(); back.wait_for_timeout(100)
    check('removed: the AI stops', brain.hung_up.wait(5)); check('removed: the chat is off the screen', until(alex, lambda: not alex.locator('.talk').count(), 12)); 
    with house.data.read() as c: check('removed: nothing is kept', c.execute("SELECT count(*) FROM messages WHERE text LIKE '%still here%'").fetchone()[0] == 0)

    # ---------- A cloud model, another chat page, and no AI ----------
    stop(); start(model='pretend:120b-cloud'); to_chat(back); again(back); back.get_by_label('New chat').click(); check('a cloud model is named', 'looks like a cloud model' in text(back) and 'Cloud model' in text(back, '.fact'), text(back)); look(back, 'phone cloud')
    real = (ROOT / 'config.js').read_text(); back.route('**/config.js', lambda r: r.fulfill(body=real.replace("chatAddress: ''", "chatAddress: 'https://chat.example.net/'"), content_type='text/javascript')); back.goto(URL); back.reload(); back.wait_for_selector('.tile'); check('chatAddress still wins', back.locator('#bar a[data-tab=chat]').get_attribute('href') == 'https://chat.example.net/' and 'chat' not in text(back, '.fact')); back.unroute('**/config.js')
    stop(); start(off=True); back.goto(URL + '#chat'); back.reload(); back.wait_for_selector('main form input'); check('without an AI it is the demo', 'Demo chat' in text(back) and 'No AI is connected' in text(back)); back.locator('main form input').fill('Hello'); back.keyboard.press('Enter'); check('the demo answers', until(back, lambda: back.locator('.reply').count() == 1))
    for name, p in {**pages, 'other': other, 'alex': alex, 'back': back}.items():
        p.problems = [one for one in p.problems if not (ENGINE == 'webkit' and SHOTS and 'Refused to apply a stylesheet' in one) and 'access control' not in one]   # Playwright making a picture, and the moment the server was off
        check(name + ': nothing went wrong and nothing outside was asked', not p.problems, p.problems)
    b.close()
print(f'{ENGINE}: {done - len(bad)} of {done} checks passed'); sys.exit(bool(bad))
