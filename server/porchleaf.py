#!/usr/bin/env python3
"""PorchLeaf's home server: a sign-in, and lists and reminders that every phone in one household shares.

    python3 server/porchleaf.py                                      start it for this computer only
    python3 server/porchleaf.py --address https://home.example.net   start it behind a private HTTPS address
    python3 server/porchleaf.py backup FILE                          copy the data to a new file, also while it runs
    python3 server/porchleaf.py reset-password "NAME"                set a new password and sign that person out everywhere
    python3 server/porchleaf.py check                                try the programs in your settings file, changing nothing

It needs only Python, nothing to install. It always listens on 127.0.0.1. It is made for one household on a private
network and must stay off the public internet."""
import argparse, collections, contextlib, getpass, hashlib, hmac, http.server, json, os, re, secrets, signal, socket, sqlite3, sys, threading, time, unicodedata
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
import cameras, chat, days, services

ROOT = Path(__file__).resolve().parent.parent
HTML, JS, CSS, SVG, FONT, TEXT = 'text/html; charset=utf-8', 'text/javascript; charset=utf-8', 'text/css; charset=utf-8', 'image/svg+xml', 'font/woff2', 'text/plain; charset=utf-8'
# Only these files are ever sent. A new page file must be added here.
FILES = {'/': ('index.html', HTML), '/index.html': ('index.html', HTML), '/icon.svg': ('icon.svg', SVG), '/icon-phone.png': ('icon-phone.png', 'image/png'), '/fonts/gabarito.woff2': ('fonts/gabarito.woff2', FONT), '/fonts/OFL.txt': ('fonts/OFL.txt', TEXT)}
FILES.update({'/' + name: (name, CSS) for name in ('style/base.css', 'style/controls.css', 'style/pages.css')})
FILES.update({'/' + name: (name, JS) for name in ('config.js', 'sample-data.js', *('app/' + part + '.js' for part in (
    'main', 'cameras', 'chat', 'controls', 'day', 'days', 'demo-chat', 'drawings', 'home-server', 'looks', 'parts', 'read', 'services', 'store', 'words', 'pages/blocks', 'pages/chat', 'pages/door', 'pages/home', 'pages/lists', 'pages/live', 'pages/people', 'pages/reminders', 'pages/security', 'pages/settings', 'pages/talk')))})
MEMBERS_ONLY = {'/config.js', '/sample-data.js'}   # these can hold household names
SWITCH = '/app/has-server.js'                      # tells the page that this server is here

DAY = 86400
INVITE_LASTS, IDLE_LASTS, SESSION_LASTS = DAY, 30 * DAY, 180 * DAY
MAX_PEOPLE, MAX_INVITES, MAX_DEVICES, MAX_LISTS, MAX_ITEMS, MAX_ADD = 30, 10, 20, 50, 500, 25
SMALL_BODY, CHAT_BODY, BIG_BODY = 4096, 65536, 131072
PASSWORD_MIN, PASSWORD_MAX = 12, 200
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 17, 8, 1       # about 128 MB for a moment, each time a password is checked
HASHES_AT_ONCE, HASH_WAIT = 2, 10
MAX_CONNECTIONS, CONNECTION_LASTS, QUIET_LASTS = 64, 30, 10
CLIP_LASTS, MAX_PLAYS, MAX_PLAYS_EACH, PIECE = 600, 12, 5, 65536   # seconds one request for a clip may take, how many at once, and for one person
FOREVER = 253402300799                             # the end of the year 9999: "until I turn them on". TwoKnock takes any time

class Refused(Exception):
    """An answer that says no, in words the page can show."""
    def __init__(self, status, code, words, **more):
        super().__init__(code); self.status, self.code, self.words, self.more = status, code, words, more
def bad(words='The page sent something this server does not understand. Reload the page.', code='bad'): return Refused(400, code, words)
SIGNED_OUT = 'You are signed out. Sign in again.'
CHANGED = 'Someone else changed that just now. Here is the latest.'

# ---------- Checking what comes in ----------
SPACE = ' \t\n\r\v\f                 　﻿'   # what the page trims too
def units(value):
    """The length as the page counts it. Broken characters are refused."""
    try: return len(value.encode('utf-16-le')) // 2
    except UnicodeEncodeError: raise bad() from None
def text(value, longest, needed=False):
    if not isinstance(value, str): raise bad()
    value = value.strip(SPACE)
    if units(value) > longest: raise bad('That is too long.')
    if needed and not value: raise bad('Give it a name to save it.')
    return value
def truth(value):
    if not isinstance(value, bool): raise bad()
    return value
def whole(value, low, high):
    if type(value) is not int or not low <= value <= high: raise bad()
    return value
def match(pattern, value):
    if not isinstance(value, str) or not re.fullmatch(pattern, value, re.ASCII): raise bad()
    return value
def shape(body, *names, maybe=()):
    if not isinstance(body, dict) or not set(names) <= set(body) <= {*names, *maybe}: raise bad()
    return [body[name] for name in names]
def person_name(value):
    if not isinstance(value, str): raise bad()
    units(value); value = re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', value[:200])).strip(SPACE)
    if not value or len(value) > 40 or not value.isprintable(): raise bad('Use a name of 1 to 40 letters.', 'name')
    return value
def name_key(value): return unicodedata.normalize('NFKC', value.casefold())
def new_password(value, name=''):
    if not isinstance(value, str): raise bad()
    units(value); value = unicodedata.normalize('NFC', value); plain = re.sub(r'[\W_]', '', value).casefold()
    if len(value) < PASSWORD_MIN: raise bad('Use at least %d characters. A few unrelated words work well.' % PASSWORD_MIN, 'password')
    if len(value) > PASSWORD_MAX: raise bad('Use at most %d characters.' % PASSWORD_MAX, 'password')
    without = plain.replace(re.sub(r'[\W_]', '', name).casefold(), '') if name else plain
    if len(set(value)) < 5 or without.strip('0123456789') in ('', 'password', 'passwordpassword', 'porchleaf', 'qwertyuiop', 'letmein', 'letmeinletmein', 'iloveyou') or value.casefold() in 'abcdefghijklmnopqrstuvwxyz': raise bad('That password is too easy to guess. A few unrelated words work well.', 'password')
    return value
def typed_password(value):
    if not isinstance(value, str) or len(value) > 1000: raise bad()
    units(value); return unicodedata.normalize('NFC', value)

# ---------- Secrets ----------
def fingerprint(token): return hashlib.sha256(token.encode()).hexdigest()   # only this is stored; the token itself has 256 random bits
HASH_SLOTS = threading.BoundedSemaphore(HASHES_AT_ONCE)
def scrypt(password, salt, n, r, p):
    if not HASH_SLOTS.acquire(timeout=HASH_WAIT): raise Refused(503, 'busy', 'The server is busy. Try again in a moment.')
    try: return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=128 * r * (n + p + 8), dklen=32)
    finally: HASH_SLOTS.release()
def hash_password(password):
    salt = secrets.token_bytes(16)
    return '$'.join(['scrypt', str(SCRYPT_N), str(SCRYPT_R), str(SCRYPT_P), salt.hex(), scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P).hex()])
NOBODY = '$'.join(['scrypt', str(SCRYPT_N), str(SCRYPT_R), str(SCRYPT_P), secrets.token_hex(16), secrets.token_hex(32)])   # so an unknown name costs the same work
def right_password(password, stored):
    _, n, r, p, salt, want = stored.split('$')
    return hmac.compare_digest(scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p)), bytes.fromhex(want))

class Guesses:
    """Slows guessing. After a few tries each next one has to wait longer, five minutes at most, and an hour of quiet
    forgets it all. So nobody is ever locked out for good. A device that has signed in before is counted on its own, so
    a stranger's guessing doesn't make it wait. Kept in memory only."""
    FREE, WAITS, FORGET, STRANGERS, WINDOW = 5, (15, 30, 60, 120, 240, 300), 3600, 60, 900
    def __init__(self, clock=time.monotonic): self.clock, self.lock, self.tries, self.strangers = clock, threading.Lock(), {}, collections.deque()
    def take(self, key, stranger=False):
        """Counts a try before the password is checked, so many at the same moment don't slip through."""
        with self.lock:
            now = self.clock()
            for old in [k for k, (_, _, last) in self.tries.items() if now - last > self.FORGET]: del self.tries[old]
            while self.strangers and now - self.strangers[0] > self.WINDOW: self.strangers.popleft()
            count, until, _ = self.tries.get(key, (0, 0, 0))
            if now < until: self.wait(until - now)
            if stranger:
                if len(self.strangers) >= self.STRANGERS: self.wait(self.WINDOW - (now - self.strangers[0]))
                self.strangers.append(now)
            count += 1
            self.tries[key] = (count, now + self.WAITS[min(count - self.FREE, len(self.WAITS) - 1)] if count >= self.FREE else 0, now)
    def good(self, key, stranger=False):
        with self.lock:
            self.tries.pop(key, None)
            if stranger and self.strangers: self.strangers.pop()
    @staticmethod
    def wait(seconds):
        seconds = int(seconds) + 1
        raise Refused(429, 'wait', 'Too many tries. Wait %s, then try again.' % ('%d seconds' % seconds if seconds < 60 else 'about %d min' % -(-seconds // 60)))

# ---------- The data ----------
APPLICATION, VERSION = 0x504C4631, 1
SCHEMA = """
CREATE TABLE meta(rev INTEGER NOT NULL); INSERT INTO meta VALUES(1);
CREATE TABLE people(id TEXT PRIMARY KEY, name TEXT NOT NULL, key TEXT NOT NULL UNIQUE, password TEXT NOT NULL, owner INTEGER NOT NULL, created INTEGER NOT NULL);
CREATE TABLE sessions(token TEXT PRIMARY KEY, id TEXT NOT NULL UNIQUE, person TEXT NOT NULL REFERENCES people(id) ON DELETE CASCADE, device TEXT NOT NULL, created INTEGER NOT NULL, seen INTEGER NOT NULL);
CREATE TABLE known(token TEXT PRIMARY KEY, person TEXT NOT NULL REFERENCES people(id) ON DELETE CASCADE, created INTEGER NOT NULL);
CREATE TABLE invites(token TEXT PRIMARY KEY, id TEXT NOT NULL UNIQUE, person TEXT NOT NULL REFERENCES people(id) ON DELETE CASCADE, expires INTEGER NOT NULL);
CREATE TABLE items(id TEXT PRIMARY KEY, list TEXT NOT NULL, place INTEGER NOT NULL, title TEXT NOT NULL, quantity TEXT NOT NULL, notes TEXT NOT NULL, done INTEGER NOT NULL, deleted INTEGER NOT NULL, version INTEGER NOT NULL);
CREATE TABLE reminders(id TEXT PRIMARY KEY, title TEXT NOT NULL, at INTEGER NOT NULL, repeat TEXT NOT NULL, done INTEGER NOT NULL, version INTEGER NOT NULL);
CREATE TABLE finished(person TEXT NOT NULL REFERENCES people(id) ON DELETE CASCADE, op TEXT NOT NULL, body TEXT NOT NULL, result TEXT NOT NULL, time INTEGER NOT NULL, PRIMARY KEY(person, op));
"""
# Added when missing, so data from before the camera page keeps working, also with an older PorchLeaf. Both use Frigate's camera names.
CAMERA_TABLES = """
CREATE TABLE IF NOT EXISTS controls(name TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS hidden(camera TEXT NOT NULL, start INTEGER NOT NULL, stop INTEGER NOT NULL);
"""
class Trouble(Exception):
    """Something the person at the terminal has to know."""
class Data:
    def __init__(self, path, create=True):
        self.path, self.lock = Path(path).expanduser().resolve(), threading.Lock()
        if ROOT == self.path or ROOT in self.path.parents: raise Trouble('Keep the data outside the project folder. Choose another place with --data.')
        try:
            if create and not self.path.exists():
                self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                os.close(os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            if not self.path.is_file(): raise Trouble('There is no PorchLeaf data at %s.' % self.path)
            if os.name != 'nt' and self.path.stat().st_mode & 0o077: self.path.chmod(0o600)
            with contextlib.closing(self.connect()) as c:
                if self.path.stat().st_size == 0 and create:
                    c.executescript('BEGIN IMMEDIATE;' + SCHEMA + 'PRAGMA application_id=%d; PRAGMA user_version=%d; COMMIT;' % (APPLICATION, VERSION))
                if c.execute('PRAGMA application_id').fetchone()[0] != APPLICATION: raise Trouble('%s is not a PorchLeaf data file. Nothing was changed.' % self.path)
                if c.execute('PRAGMA user_version').fetchone()[0] != VERSION: raise Trouble('The data was made by another version of PorchLeaf. Nothing was changed.')
                if c.execute('PRAGMA quick_check').fetchone()[0] != 'ok': raise sqlite3.DatabaseError()
                if create: c.executescript(CAMERA_TABLES + chat.TABLES)
        except sqlite3.OperationalError as error: raise Trouble('The data at %s could not be opened: %s.' % (self.path, error)) from None
        except sqlite3.DatabaseError: raise Trouble('The data at %s is damaged. It was left as it is. Put a backup in its place.' % self.path) from None
        except OSError as error: raise Trouble('The data at %s could not be used: %s.' % (self.path, error.strerror)) from None
    def connect(self):
        c = sqlite3.connect(self.path.as_uri() + '?mode=rw', uri=True, timeout=5, isolation_level=None); c.row_factory = sqlite3.Row
        for line in ('foreign_keys=ON', 'secure_delete=ON', 'trusted_schema=OFF'): c.execute('PRAGMA ' + line)
        return c
    @contextlib.contextmanager
    def read(self):
        with contextlib.closing(self.connect()) as c: c.execute('BEGIN'); yield c
    @contextlib.contextmanager
    def write(self):
        """Everything in here is saved together, or not at all."""
        with self.lock, contextlib.closing(self.connect()) as c:
            c.execute('BEGIN IMMEDIATE')
            try: yield c
            except BaseException: c.execute('ROLLBACK'); raise
            c.execute('COMMIT')

BOOT = secrets.token_hex(6)   # new at every start, so pages read everything again
ITEM, REMINDER = ('title', 'quantity', 'notes', 'done', 'deleted'), ('title', 'at', 'repeat', 'done')
def item_row(r): return {'id': r['id'], 'title': r['title'], 'quantity': r['quantity'], 'notes': r['notes'], 'done': bool(r['done']), 'deleted': bool(r['deleted']), 'stamp': r['version']}
def reminder_row(r): return {'id': r['id'], 'title': r['title'], 'at': r['at'], 'repeat': r['repeat'], 'done': bool(r['done']), 'stamp': r['version']}
def rev(c): return c.execute('SELECT rev FROM meta').fetchone()[0]
def state(c):
    lists = {}
    for r in c.execute('SELECT * FROM items ORDER BY place, id'): lists.setdefault(r['list'], []).append(item_row(r))
    return {'boot': BOOT, 'rev': rev(c), 'lists': lists, 'reminders': [reminder_row(r) for r in c.execute('SELECT * FROM reminders ORDER BY at, id')]}

def field(name, value):
    if name in ('done', 'deleted'): return int(truth(value))
    if name == 'title': return text(value, 200, needed=True)
    if name == 'quantity': return text(value, 80)
    if name == 'notes': return text(value, 500)
    if name == 'at': return whole(value, -8 * 10 ** 15, 8 * 10 ** 15)
    if value not in ('', 'daily', 'weekly') or not isinstance(value, str): raise bad()
    return value
def change(c, body):
    """One change by one person. Each row has a version, and a change made to an older version than the saved one is refused."""
    if not isinstance(body, dict): raise bad()
    do, part, now = body.get('do'), body.get('part'), rev(c) + 1
    if part not in ('lists', 'reminders') or not isinstance(part, str): raise bad()
    table, fields, make, where = ('items', ITEM, item_row, 'id=? AND list=?') if part == 'lists' else ('reminders', REMINDER, reminder_row, 'id=?')
    base = ('do', 'part', 'list') if part == 'lists' else ('do', 'part')
    here = (match(r'[\w-]{1,40}', body.get('list')),) if part == 'lists' else ()
    def find(row_id, version):
        row = c.execute('SELECT * FROM %s WHERE %s' % (table, where), (match(r'[\w-]{1,40}', row_id), *here)).fetchone()
        if not row: raise Refused(409, 'gone', 'That was already removed.')
        if row['version'] != whole(version, 0, 2 ** 53): raise Refused(409, 'changed', CHANGED)
        return row
    result = {}
    if do == 'add':
        rows = shape(body, *base, 'rows')[-1]
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ADD: raise bad()
        have, added, already = c.execute('SELECT count(*) FROM %s%s' % (table, ' WHERE list=?' if here else ''), here).fetchone()[0], [], []
        if here and not have and c.execute('SELECT count(DISTINCT list) FROM items').fetchone()[0] >= MAX_LISTS: raise bad('There are too many lists.')
        waiting = {r[0].lower() for r in c.execute('SELECT title FROM items WHERE list=? AND done=0 AND deleted=0', here)} if here else set()
        for raw in rows:
            names = ('title', 'quantity', 'notes') if here else ('title', 'at', 'repeat')
            shape(raw, *names, maybe=() if here else ('done',)); values = {name: field(name, raw[name]) for name in raw}
            if here and values['title'].lower() in waiting: already.append(values['title']); continue
            if have + len(added) >= MAX_ITEMS: raise Refused(409, 'full', 'This list is full. Empty its Trash first.' if here else 'There are too many reminders. Remove some first.')
            waiting.add(values['title'].lower()); added.append({'id': secrets.token_urlsafe(12), **dict.fromkeys(('done', 'deleted') if here else ('done',), 0), **values, 'version': now})
        if here:
            top = c.execute('SELECT coalesce(min(place), 0) FROM items WHERE list=?', here).fetchone()[0]
            for i, row in enumerate(added): row.update(list=here[0], place=top - len(added) + i)
        for row in added: c.execute('INSERT INTO %s(%s) VALUES(%s)' % (table, ','.join(row), ','.join('?' * len(row))), tuple(row.values()))
        result = {'added': [make(row) for row in added], 'already': already}
    elif do == 'edit':
        *_, row_id, version, wanted = shape(body, *base, 'id', 'version', 'fields')
        if not isinstance(wanted, dict) or not wanted or not set(wanted) <= set(fields): raise bad()
        find(row_id, version); values = {name: field(name, value) for name, value in wanted.items()}
        c.execute('UPDATE %s SET %s, version=? WHERE id=?' % (table, ', '.join(name + '=?' for name in values)), (*values.values(), now, row_id))
        result = {'row': make(c.execute('SELECT * FROM %s WHERE id=?' % table, (row_id,)).fetchone())}
    elif do == 'remove':
        rows = shape(body, *base, 'rows')[-1]
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ADD: raise bad()
        for raw in rows: row = find(*shape(raw, 'id', 'version')); c.execute('DELETE FROM %s WHERE id=?' % table, (row['id'],))
    elif do == 'empty' and here:
        *_, boot, seen = shape(body, *base, 'boot', 'seen')
        if boot != BOOT: raise Refused(409, 'changed', CHANGED)   # the page has not read the lists since this server started
        c.execute('DELETE FROM items WHERE list=? AND deleted=1 AND version<=?', (*here, whole(seen, 0, 2 ** 53)))   # what went to Trash later stays
    else: raise bad()
    c.execute('UPDATE meta SET rev=?', (now,))
    return result

# ---------- Cameras: paused, muted and private ----------
def controls(c):
    """private: {Frigate's camera name: since when}. hidden: earlier private times that today's events can still touch."""
    rows = {r['name']: r['value'] for r in c.execute('SELECT * FROM controls')}; until = rows.get('paused_until', 0)
    return {'version': rows.get('version', 0), 'paused': until if until > time.time() else 0, **{kind: {name[len(kind) + 1:]: value for name, value in rows.items() if name.startswith(kind + ':')} for kind in ('muted', 'private')},
        'hidden': [tuple(r) for r in c.execute('SELECT camera, start, stop FROM hidden')]}
def concealed(now, camera, event):
    """Was this camera private at any moment of the event, or of the seconds around it that a clip can show? Then it stays hidden."""
    if camera.frigate in now['private']: return True
    return any(name == camera.frigate and event['begun'] - 15 < stop and (event['ended'] is None or event['ended'] + 15 > start) for name, start, stop in now['hidden'])
def keep(c, name, value):
    if value: c.execute('INSERT OR REPLACE INTO controls VALUES(?,?)', (name, value))
    else: c.execute('DELETE FROM controls WHERE name=?', (name,))

# ---------- The server ----------
def device(agent):
    """A few plain words for the list of devices. The rest of what the browser says is not kept."""
    agent = agent or ''
    kind = next((name for sign, name in (('iPhone', 'iPhone'), ('iPad', 'iPad'), ('Android', 'Android'), ('Windows', 'Windows'), ('Macintosh', 'Mac'), ('CrOS', 'Chromebook'), ('Linux', 'Linux')) if sign in agent), 'Device')
    app = next((name for sign, name in (('Edg', 'Edge'), ('Firefox', 'Firefox'), ('FxiOS', 'Firefox'), ('CriOS', 'Chrome'), ('Chrome', 'Chrome'), ('Safari', 'Safari')) if sign in agent), '')
    return kind + (', ' + app if app else '')

class Small(http.server.ThreadingHTTPServer):
    """Listens on this computer only, with room for so many requests at once and so many seconds for each."""
    daemon_threads, block_on_close, request_queue_size, allow_reuse_address = True, False, 32, os.name != 'nt'
    def __init__(self, port, handler, most):
        self.room, self.open, self.open_lock = threading.BoundedSemaphore(most), {}, threading.Lock(); super().__init__(('127.0.0.1', port), handler)
    def process_request(self, request, client):
        if not self.room.acquire(blocking=False): self.shutdown_request(request); return
        with self.open_lock: self.open[request] = time.monotonic() + CONNECTION_LASTS
        try: super().process_request(request, client)
        except BaseException: self.done_with(request); raise
    def process_request_thread(self, request, client):
        try: super().process_request_thread(request, client)
        finally: self.done_with(request)
    def done_with(self, request):
        with self.open_lock: known = self.open.pop(request, None)
        if known is not None: self.room.release()
    def longer(self, request, seconds):
        with self.open_lock:
            if request in self.open: self.open[request] = time.monotonic() + seconds
    def service_actions(self):
        """Hangs up on anyone who takes too long, also when they keep sending a little."""
        now = time.monotonic()
        with self.open_lock: slow = [request for request, end in self.open.items() if now > end]
        for request in slow:
            with contextlib.suppress(OSError): request.shutdown(socket.SHUT_RDWR)
    def handle_error(self, request, client): note('a connection failed: ' + type(sys.exc_info()[1]).__name__)

class House(Small):
    def __init__(self, data, port=8000, address='', programs=None):
        super().__init__(port, Handler, MAX_CONNECTIONS)
        self.programs, self.feed, self.plays = programs or {}, None, collections.Counter()
        for one in self.programs.values(): one.say = note
        self.data, self.guesses, self.code, self.secure = data, Guesses(), None, bool(address)
        if address: self.origins = {address}; name = address[8:]; self.hosts = {name: address, **({} if ':' in name.rpartition(']')[2] else {name + ':443': address})}
        else: self.hosts = {name + ':%d' % self.server_port: 'http://%s:%d' % (name, self.server_port) for name in ('127.0.0.1', 'localhost')}
        prefix = '__Host-porchleaf' if self.secure else 'porchleaf'; self.session_cookie, self.known_cookie = prefix, prefix + '-known'
        if 'chat' in self.programs: self.programs['chat'].data = data
        with data.write() as c: chat.wake(c)
        with data.read() as c:
            if not c.execute('SELECT 1 FROM people').fetchone(): self.code = ''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(12))
    def service_actions(self):
        super().service_actions()
        if 'cameras' in self.programs: self.programs['cameras'].tidy()
    def offer(self, port):
        """Starts the small list for TwoKnock."""
        self.feed = Feed(self.data, port); threading.Thread(target=self.feed.serve_forever, daemon=True).start()
    def server_close(self):
        super().server_close()
        if self.feed: self.feed.shutdown(); self.feed.server_close()
        for one in self.programs.values(): one.close()

def note(words): print(time.strftime('%Y-%m-%d %H:%M:%S ') + words, file=sys.stderr, flush=True)
ALWAYS = {'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; media-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY', 'Referrer-Policy': 'no-referrer', 'Cross-Origin-Resource-Policy': 'same-origin', 'Cross-Origin-Opener-Policy': 'same-origin', 'Connection': 'close'}

class Handler(http.server.BaseHTTPRequestHandler):
    timeout = QUIET_LASTS   # and HTTP/1.0, so one request for each connection
    def version_string(self): return 'PorchLeaf'
    route, quiet = '(not a page)', False
    def do_GET(self): self.answer()
    def do_HEAD(self): self.answer()
    def do_POST(self): self.answer()
    def log_message(self, *a): pass   # the standard log would print whole addresses
    def send_error(self, code, message=None, explain=None): self.reply(code, {'error': 'That request was not understood.', 'code': 'bad'})
    def reply(self, status, body, kind='application/json', cookies=(), keep='no-store', more=None):
        if isinstance(body, Play): return self.stream(status, body, more)
        if not isinstance(body, bytes): body = json.dumps(body, separators=(',', ':')).encode()
        if status >= 400 and not self.quiet: note('%d %s' % (status, self.route))   # never what was sent, who sent it or a token
        self.send_response(status)
        for name, value in {**ALWAYS, 'Content-Type': kind, 'Content-Length': str(len(body)), 'Cache-Control': keep, **(more or {})}.items(): self.send_header(name, value)
        for cookie in cookies: self.send_header('Set-Cookie', cookie)
        self.end_headers()
        if getattr(self, 'command', '') != 'HEAD': self.wfile.write(body)
    def stream(self, status, play, more):
        try:
            self.send_response(status)
            for name, value in {**ALWAYS, 'Content-Type': 'video/mp4', 'Content-Length': str(play.stop - play.start), 'Accept-Ranges': 'bytes', 'Cache-Control': 'no-store', **more}.items(): self.send_header(name, value)
            self.end_headers()
            for piece in play.pieces(): self.wfile.write(piece)
        finally: play.done()
    def answer(self):
        try: answer = self.work()
        except Refused as no: answer = (no.status, {'error': no.words, 'code': no.code, **no.more})
        except (ConnectionError, TimeoutError, socket.timeout): self.close_connection = True; return
        except sqlite3.Error as error: note('the data could not be used: ' + type(error).__name__); answer = (503, {'error': 'The server could not save or read its data.', 'code': 'data'})
        except Exception as error:
            trace = error.__traceback__
            while trace.tb_next: trace = trace.tb_next
            note('a mistake in the server: %s, line %d' % (type(error).__name__, trace.tb_lineno)); answer = (500, {'error': 'Something went wrong on the server.', 'code': 'server'})
        with contextlib.suppress(OSError): self.reply(*answer[:2], **(answer[2] if len(answer) > 2 else {}))
    def only(self, name):
        values = self.headers.get_all(name) or []
        if len(values) > 1: raise bad()
        return values[0].strip() if values else ''
    def work(self):
        path, _, query = self.path.partition('?')
        if path in FILES or path == SWITCH or path in ACTIONS: self.route = path   # only a known address gets into the log
        if self.request_version not in ('HTTP/1.0', 'HTTP/1.1'): raise bad()
        origin = self.server.hosts.get(self.only('Host').lower())
        if not origin: raise Refused(421, 'host', 'This server does not answer to that address. See "Use it on your phones" in the README.')
        if path in ACTIONS:
            method, limit, action = ACTIONS[path]
            if self.command != method: raise Refused(405, 'method', 'That is not possible here.')
            if self.only('Sec-Fetch-Site') not in ('', 'same-origin', 'none'): raise Refused(403, 'origin', 'Another website may not use this server.')
            if method == 'GET': return action(self, query)
            if self.only('Origin').lower() != origin: raise Refused(403, 'origin', 'Another website may not use this server.')
            if limit > SMALL_BODY:
                with self.server.data.read() as c: self.who(c)   # a stranger's big body is not even read
            return action(self, self.body(limit))
        if self.command == 'POST': raise Refused(404, 'missing', 'There is nothing here.')
        if path == SWITCH: return 200, b'export default true;\n', {'kind': JS}
        if path not in FILES: raise Refused(404, 'missing', 'There is nothing here.')
        if path in MEMBERS_ONLY:
            with self.server.data.read() as c: self.who(c)
        name, kind = FILES[path]
        try: return 200, (ROOT / name).read_bytes(), {'kind': kind, 'keep': 'no-store' if path in MEMBERS_ONLY else 'no-cache'}
        except OSError: raise Refused(404, 'missing', 'There is nothing here.') from None
    def body(self, limit):
        if self.headers.get('Transfer-Encoding') is not None: raise bad()
        if self.only('Content-Type').lower().replace(' ', '') not in ('application/json', 'application/json;charset=utf-8'): raise Refused(415, 'json', 'This server only takes JSON.')
        size = self.only('Content-Length')
        if not re.fullmatch(r'[0-9]{1,9}', size): raise Refused(411, 'size', 'That request was not understood.')
        if int(size) > limit: raise Refused(413, 'size', 'That is too much at once.')
        raw = self.rfile.read(int(size))
        if len(raw) != int(size): raise bad()
        def no(_): raise ValueError
        try: return json.loads(raw.decode('utf-8'), parse_constant=no)
        except (ValueError, RecursionError): raise bad() from None

    # ---------- Who is this? ----------
    def cookie(self, name):
        for part in '; '.join(self.headers.get_all('Cookie') or []).split(';'):
            key, _, value = part.strip().partition('=')
            if key == name and re.fullmatch(r'[\w-]{43}', value, re.ASCII): return value
        return ''
    def who(self, c, owner=False):
        """The person signed in on this device, checked in the same step as the work that follows."""
        now, token = int(time.time()), self.cookie(self.server.session_cookie)
        row = token and c.execute('SELECT s.id AS session, s.token, s.seen, s.created, p.id, p.name, p.owner, p.password FROM sessions s JOIN people p ON p.id=s.person WHERE s.token=?', (fingerprint(token),)).fetchone()
        if not row or now - row['seen'] > IDLE_LASTS or now - row['created'] > SESSION_LASTS: raise Refused(401, 'signed-out', SIGNED_OUT)
        if owner and not row['owner']: raise Refused(403, 'owner', 'Only the owner can do that.')
        return row
    def set_cookie(self, name, value, lasts): return '%s=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d%s' % (name, value, lasts, '; Secure' if self.server.secure else '')
    def begin(self, c, person):
        """Signs this device in. Any sign-in it had before ends."""
        now, token, known = int(time.time()), secrets.token_urlsafe(32), self.cookie(self.server.known_cookie)
        old = self.cookie(self.server.session_cookie)
        if old: c.execute('DELETE FROM sessions WHERE token=?', (fingerprint(old),))
        c.execute('DELETE FROM sessions WHERE seen<? OR created<?', (now - IDLE_LASTS, now - SESSION_LASTS))
        c.execute('INSERT INTO sessions VALUES(?,?,?,?,?,?)', (fingerprint(token), secrets.token_urlsafe(9), person, device(self.headers.get('User-Agent')), now, now))
        if not known or not c.execute('SELECT 1 FROM known WHERE token=? AND person=?', (fingerprint(known), person)).fetchone():
            known = secrets.token_urlsafe(32); c.execute('INSERT INTO known VALUES(?,?,?)', (fingerprint(known), person, now))
        for table in ('sessions', 'known'): c.execute('DELETE FROM %s WHERE person=? AND token NOT IN (SELECT token FROM %s WHERE person=? ORDER BY created DESC, rowid DESC LIMIT ?)' % (table, table), (person, person, MAX_DEVICES))
        return {'cookies': [self.set_cookie(self.server.session_cookie, token, SESSION_LASTS), self.set_cookie(self.server.known_cookie, known, 2 * SESSION_LASTS)]}

    # ---------- What the page can ask ----------
    def me(self, _):
        if self.server.code: return 200, {'setup': True, 'person': None}
        with self.server.data.read() as c:
            try: row = self.who(c)
            except Refused: return 200, {'setup': False, 'person': None}
        return 200, {'setup': False, 'person': {'id': row['id'], 'name': row['name'], 'owner': bool(row['owner'])}, **{kind: kind in self.server.programs for kind in ('cameras', 'calendar', 'weather', 'chat')}}
    def first_owner(self, body):
        code, name, password = shape(body, 'code', 'name', 'password'); want = self.server.code
        if not want: raise Refused(409, 'ready', 'This server already has an owner. Sign in, or ask the owner for an invite.')
        if not isinstance(code, str) or len(code) > 100: raise bad()
        self.server.guesses.take('setup')
        if not hmac.compare_digest(re.sub(r'[\W_]', '', code).upper().encode('utf-8', 'replace'), want.encode()): raise Refused(403, 'code', 'That is not the setup code. It is in the terminal where the server started.')
        self.server.guesses.good('setup'); name = person_name(name); stored = hash_password(new_password(password, name))
        with self.server.data.write() as c:
            if c.execute('SELECT 1 FROM people').fetchone(): raise Refused(409, 'ready', 'This server already has an owner. Sign in, or ask the owner for an invite.')
            person = self.join_house(c, name, stored, 1); cookies = self.begin(c, person)
        self.server.code = None
        return 200, {}, cookies
    def free(self, c, name):
        if c.execute('SELECT count(*) FROM people').fetchone()[0] >= MAX_PEOPLE: raise Refused(409, 'full', 'There is no room for more people.')
        if c.execute('SELECT 1 FROM people WHERE key=?', (name_key(name),)).fetchone(): raise Refused(409, 'name', 'Someone here already uses that name. Pick another one.')
    def join_house(self, c, name, stored, owner):
        self.free(c, name); person = secrets.token_urlsafe(9)
        c.execute('INSERT INTO people VALUES(?,?,?,?,?,?)', (person, name, name_key(name), stored, owner, int(time.time())))
        return person
    def join(self, body):
        invite, name, password = shape(body, 'invite', 'name', 'password')
        if not isinstance(invite, str) or not re.fullmatch(r'[\w-]{43}', invite, re.ASCII): raise INVITE_OVER()
        def valid(c):
            if not c.execute('SELECT 1 FROM invites WHERE token=? AND expires>?', (fingerprint(invite), int(time.time()))).fetchone(): raise INVITE_OVER()
        with self.server.data.read() as c: valid(c); name = person_name(name); self.free(c, name)   # first, so nobody can make this server do password work for nothing
        stored = hash_password(new_password(password, name))
        with self.server.data.write() as c:
            valid(c); person = self.join_house(c, name, stored, 0); c.execute('DELETE FROM invites WHERE token=?', (fingerprint(invite),)); return 200, {}, self.begin(c, person)
    def signin(self, body):
        name, password = shape(body, 'name', 'password'); password = typed_password(password)
        try: key = name_key(person_name(name))
        except Refused: key = ''
        known = self.cookie(self.server.known_cookie)
        with self.server.data.read() as c:
            row = c.execute('SELECT * FROM people WHERE key=?', (key,)).fetchone()
            friend = bool(row and known and c.execute('SELECT 1 FROM known WHERE token=? AND person=?', (fingerprint(known), row['id'])).fetchone())
        bucket = 'device:' + fingerprint(known) if friend else 'name:' + hashlib.sha256(key.encode()).hexdigest()
        self.server.guesses.take(bucket, stranger=not friend)
        if not right_password(password, row['password'] if row else NOBODY) or not row: raise Refused(403, 'wrong', 'That name and password don’t match.')
        self.server.guesses.good(bucket, stranger=not friend)
        with self.server.data.write() as c:
            if not c.execute('SELECT 1 FROM people WHERE id=? AND password=?', (row['id'], row['password'])).fetchone(): raise Refused(403, 'wrong', 'That name and password don’t match.')
            return 200, {}, self.begin(c, row['id'])
    def signout(self, body):
        shape(body)
        with self.server.data.write() as c: c.execute('DELETE FROM sessions WHERE token=?', (fingerprint(self.cookie(self.server.session_cookie)),))
        return 200, {}, {'cookies': [self.set_cookie(self.server.session_cookie, '', 0)]}
    def password(self, body):
        current, following = shape(body, 'current', 'new'); current = typed_password(current)
        with self.server.data.read() as c: row = self.who(c)
        bucket = 'change:' + row['id']; self.server.guesses.take(bucket)
        if not right_password(current, row['password']): raise Refused(403, 'wrong', 'That is not your current password.')
        self.server.guesses.good(bucket); stored = hash_password(new_password(following, row['name']))
        with self.server.data.write() as c:
            if self.who(c)['password'] != row['password']: raise Refused(409, 'changed', 'Your password was just changed on another device.')
            c.execute('UPDATE people SET password=? WHERE id=?', (stored, row['id']))
            for table in ('sessions', 'known'): c.execute('DELETE FROM %s WHERE person=?' % table, (row['id'],))
            return 200, {}, self.begin(c, row['id'])

    def state(self, query):
        now = int(time.time())
        with self.server.data.read() as c:
            row = self.who(c); since = query[6:] if query.startswith('since=') else ''
            answer = {'same': True} if since == '%s.%d' % (BOOT, rev(c)) else state(c)
        if now - row['seen'] > 300:
            with self.server.data.write() as c: c.execute('UPDATE sessions SET seen=? WHERE token=?', (now, row['token']))
        return 200, answer
    def change(self, body):
        if not isinstance(body, dict): raise bad()
        op, body, now = match(r'[\w-]{16,64}', body.get('op')), {k: v for k, v in body.items() if k != 'op'}, int(time.time())
        try: print_of = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        except RecursionError: raise bad() from None
        try:
            with self.server.data.write() as c:
                person = self.who(c)['id']; c.execute('DELETE FROM finished WHERE time<?', (now - (60 if body.get('do') == 'empty' else 3600),))   # these hold titles too, so they go with the Trash
                before = c.execute('SELECT body, result FROM finished WHERE person=? AND op=?', (person, op)).fetchone()   # the same change, sent again because the answer got lost
                if before and before['body'] != print_of: raise bad()
                if before: result = json.loads(before['result'])
                else:
                    result = change(c, body); c.execute('INSERT INTO finished VALUES(?,?,?,?,?)', (person, op, print_of, json.dumps(result), now))
                return 200, {'result': result, 'state': state(c)}
        except Refused as no:
            if no.status == 409:
                with self.server.data.read() as c: self.who(c); no.more['state'] = state(c)
            raise

    # The programs behind the extra blocks. Everyone signed in may see them; only an owner may change something.
    def services(self, _):
        with self.server.data.read() as c: self.who(c)
        return 200, {kind: one.look() for kind, one in self.server.programs.items() if kind in services.BLOCKS}
    def calendar(self, _): return self.one_of('calendar')
    def weather(self, _): return self.one_of('weather')
    def one_of(self, kind):
        with self.server.data.read() as c: self.who(c)
        one = self.server.programs.get(kind)
        if not one: raise Refused(409, 'unset', 'That is not set up on this server.')
        return 200, one.look()
    def adblock(self, body):
        self.owner_only(); minutes, seen = shape(body, 'minutes', 'seen')
        if type(minutes) is not int or minutes not in (0, 5, 30): raise bad()
        return self.switch('adblock', match(r'on|off|paused|brief', seen), minutes)
    def gamemode(self, body):
        self.owner_only(); games, seen = shape(body, 'games', 'seen')
        return self.switch('gamemode', match(r'ai|games|moving', seen), truth(games))
    def owner_only(self):
        with self.server.data.read() as c: self.who(c, owner=True)
    def switch(self, kind, seen, wanted):
        one = self.server.programs.get(kind)
        if not one: raise Refused(409, 'unset', 'That is not set up on this server.')
        try: return 200, one.change(seen, wanted)
        except services.Changed: raise Refused(409, 'changed', CHANGED, now=one.shown()) from None
        except services.Failed as error: raise Refused(502, 'program', services.WORDS[error.why] % one.name + ' Check whether it changed.', now=one.shown()) from None

    # Cameras. Every request asks again who this is and what is private, also after the picture has come in.
    def frigate(self):
        one = self.server.programs.get('cameras')
        if not one: raise Refused(409, 'unset', 'No cameras are set up on this server.')
        return one
    def asked(self, query, **patterns):
        with self.server.data.read() as c: self.who(c)
        try: pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True, max_num_fields=4, errors='strict')
        except ValueError: raise bad() from None
        got = dict(pairs); got.pop('t', None)   # "t" only keeps a browser from showing an older picture again
        if len(dict(pairs)) != len(pairs): raise bad()
        return [match(pattern, value) for pattern, value in zip(patterns.values(), shape(got, *patterns))]
    def camera(self, c, which):
        """A camera this person may see right now."""
        self.who(c); camera = self.frigate().cameras.get(which)
        if not camera: raise Refused(404, 'missing', 'There is no such camera.')
        if camera.frigate in controls(c)['private']: raise Refused(403, 'private', 'This camera is private right now.')
        return camera
    def event(self, c, which):
        """One of today's events from a camera in the settings file, unless it was private then. All refusals look the same."""
        self.who(c); one = self.frigate(); event = one.find(which)
        if not event or concealed(controls(c), one.cameras[event['camera']], event): raise Refused(404, 'missing', 'There is no such event.')
        return event
    def checked(self, find, which, work):
        with self.server.data.read() as c: found = find(c, which)
        try: got = work(found)
        except services.Failed as error: self.quiet = error.why in ('dark', 'missing'); raise Refused(404 if self.quiet else 502, 'program', services.WORDS[error.why].replace('%s', 'Frigate')) from None
        with self.server.data.read() as c: find(c, which)   # it may have become private while the picture was on its way
        return got
    def overview(self, now):
        one = self.frigate(); got, feed = one.look(), self.server.feed; read = got['state'] == 'read'; cams = []
        for camera in one.cameras.values():
            private = camera.frigate in now['private']; cams.append({'id': camera.id, 'name': camera.name, 'muted': camera.frigate in now['muted'], 'private': private})
            if not private: cams[-1].update({'live': read and got['live'].get(camera.id, False), 'since': int(one.last.get(camera.id, 0) * 1000)})
        events = [{**{name: event[name] for name in ('id', 'camera', 'kind', 'what', 'min', 'says')}, 'at': int(event['begun'] * 1000), 'going': event['ended'] is None, 'clip': one.clip_state(event)}
            for event in sorted(got['events'].values(), key=lambda event: (event['begun'], event['id'])) if not concealed(now, one.cameras[event['camera']], event)] if read else []
        return {'state': got['state'], 'clock': one.clock(), **{name: got[name] for name in ('why', 'age') if name in got}, 'version': now['version'], 'paused': -1 if now['paused'] >= FOREVER else now['paused'] * 1000,
            'feed': {'asked': int(time.monotonic() - feed.asked) if feed.asked else None} if feed else None, 'cameras': cams, 'events': events, 'more': read and got['more']}
    def cameras(self, _):
        with self.server.data.read() as c: self.who(c); now = controls(c)
        return 200, self.overview(now)
    def cameras_change(self, body):
        self.owner_only(); do = body.get('do') if isinstance(body, dict) else None; one, now = self.frigate(), int(time.time())
        if do == 'pause':
            _, version, minutes = shape(body, 'do', 'version', 'minutes'); name = 'paused_until'
            if minutes is not None and (type(minutes) is not int or minutes not in (0, 30, 60)): raise bad()
            value = FOREVER if minutes is None else minutes and now + minutes * 60
        elif do in ('muted', 'private'):
            _, version, which, on = shape(body, 'do', 'version', 'camera', 'on'); camera = one.cameras.get(match('[a-z0-9-]{1,40}', which)); value = now if truth(on) else 0
            if not camera: raise bad()
            name = do + ':' + camera.frigate
        else: raise bad()
        whole(version, 0, 2 ** 53)
        if do != 'private' and not self.server.feed: raise Refused(409, 'unset', 'TwoKnock isn’t connected, so there are no alerts to pause or mute.')
        with self.server.data.write() as c:
            self.who(c, owner=True); before = controls(c)
            if version != before['version']: raise Refused(409, 'changed', CHANGED, now=self.overview(before))
            if do == 'private':
                c.execute('DELETE FROM hidden WHERE stop<?', (now - 3 * DAY,)); since = before['private'].get(camera.frigate)
                if since and not on: c.execute('INSERT INTO hidden VALUES(?,?,?)', (camera.frigate, min(since, now), now + 1))
                value = value and since or value   # turned on twice: the first time counts
            keep(c, name, value); keep(c, 'version', version + 1); after = controls(c)
        if do == 'private' and on: one.forget(camera.id)
        return 200, self.overview(after)
    def camera_picture(self, query):
        which, size = self.asked(query, camera='[a-z0-9-]{1,40}', size='small|big'); one = self.frigate()
        raw, kind = self.checked(self.camera, which, lambda camera: one.picture(camera, size)); return 200, raw, {'kind': kind}
    def event_picture(self, query):
        which, size = self.asked(query, id=cameras.EVENT, size='small|big'); one = self.frigate()
        raw, kind = self.checked(self.event, which, lambda event: one.event_picture(event, size)); return 200, raw, {'kind': kind}
    def clip(self, query):
        which, one = self.asked(query, id=cameras.EVENT)[0], self.frigate()
        with self.server.data.read() as c: person = self.who(c)['id']; event = self.event(c, which)
        if one.clip_state(event) != 'yes': raise Refused(404, 'missing', 'There is no clip of this event yet.' if event['video'] else 'There is no clip of this event.')
        play = Play(self, which, person)   # takes one of the places
        try:
            self.server.longer(self.request, CLIP_LASTS); play.clip = self.checked(self.event, which, one.clip); size = play.clip.size
            wanted = re.fullmatch(r'bytes=([0-9]{0,15})-([0-9]{0,15})', '' if self.headers.get('If-Range') else self.only('Range').replace(' ', ''), re.ASCII); first, last = wanted.groups() if wanted else ('', '')
            if not first and not last or first and last and int(last) < int(first): play.start, play.stop = 0, size; return 200, play, {'more': {}}   # none, several or a senseless one: all of it
            start, stop = (int(first), min(size, int(last) + 1 if last else size)) if first else (max(0, size - int(last)), size)
            if start >= size: play.done(); return 416, b'', {'more': {'Content-Range': 'bytes */%d' % size}}
            play.start, play.stop = start, stop; return 206, play, {'more': {'Content-Range': 'bytes %d-%d/%d' % (start, stop - 1, size)}}
        except BaseException: play.done(); raise

    def people(self, _):
        with self.server.data.read() as c:
            me, now = self.who(c), int(time.time())
            answer = {'you': me['id'], 'owner': bool(me['owner']), 'people': [{'id': r['id'], 'name': r['name'], 'owner': bool(r['owner'])} for r in c.execute('SELECT * FROM people ORDER BY owner DESC, created, id')],
                'devices': [{'id': r['id'], 'name': r['device'], 'seen': r['seen'] * 1000, 'here': r['id'] == me['session']} for r in c.execute('SELECT * FROM sessions WHERE person=? AND seen>=? AND created>=? ORDER BY seen DESC, id', (me['id'], now - IDLE_LASTS, now - SESSION_LASTS))]}
            if me['owner']: answer['invites'] = [{'id': r['id'], 'expires': r['expires'] * 1000} for r in c.execute('SELECT * FROM invites WHERE expires>? ORDER BY expires', (now,))]
        return 200, answer
    def device_out(self, body):
        which = shape(body, 'id')[0]
        with self.server.data.write() as c: c.execute('DELETE FROM sessions WHERE id=? AND person=?', (match(r'[\w-]{1,40}', which), self.who(c)['id']))
        return 200, {}
    def invite(self, body):
        shape(body); token, now = secrets.token_urlsafe(32), int(time.time())
        with self.server.data.write() as c:
            me = self.who(c, owner=True); c.execute('DELETE FROM invites WHERE expires<=?', (now,))
            if c.execute('SELECT count(*) FROM invites').fetchone()[0] >= MAX_INVITES: raise Refused(409, 'full', 'There are too many open invites. Cancel one first.')
            c.execute('INSERT INTO invites VALUES(?,?,?,?)', (fingerprint(token), secrets.token_urlsafe(9), me['id'], now + INVITE_LASTS))
        return 200, {'secret': token}
    def invite_cancel(self, body):
        which = shape(body, 'id')[0]
        with self.server.data.write() as c: self.who(c, owner=True); c.execute('DELETE FROM invites WHERE id=?', (match(r'[\w-]{1,40}', which),))
        return 200, {}
    def person_out(self, body): return self.person(body, remove=False)
    def person_remove(self, body): return self.person(body, remove=True)
    def person(self, body, remove):
        which = match(r'[\w-]{1,40}', shape(body, 'id')[0])
        with self.server.data.write() as c:
            self.who(c, owner=True); row = c.execute('SELECT * FROM people WHERE id=?', (which,)).fetchone()
            if not row: raise Refused(409, 'gone', 'That person was already removed.')
            if remove:
                if row['owner'] and c.execute('SELECT count(*) FROM people WHERE owner=1').fetchone()[0] < 2: raise Refused(409, 'last', 'The last owner can’t be removed.')
                c.execute('DELETE FROM people WHERE id=?', (which,))
            else:
                for table in ('sessions', 'known'): c.execute('DELETE FROM %s WHERE person=?' % table, (which,))
        if remove and 'chat' in self.server.programs: self.server.programs['chat'].stop('gone', lambda job: job.person == which)
        return 200, {}

    # Chat. Every request looks for the chat among this person's own ones, the owner's requests too.
    def ai(self):
        one = self.server.programs.get('chat')
        if not one:
            with self.server.data.read() as c: self.who(c)   # a stranger isn't even told that
            raise Refused(409, 'unset', 'No AI is set up on this server.')
        return one
    def own(self, c, which):
        row = chat.own(c, self.who(c)['id'], match(r'[\w-]{1,40}', which))
        if not row: raise Refused(404, 'missing', 'This chat is not here anymore.')
        return row
    def seen(self, c, row, live=None, since=0, size=0): one = self.ai(); return 200, chat.view(c, row, one.live() if live is None else live, one.words, since, size)
    def chats(self, _):
        with self.server.data.read() as c: return 200, {'chats': chat.every(c, self.who(c)['id']), 'cloud': self.ai().cloud()}
    def chat_seen(self, query):
        which, since, size = self.asked(query, id=r'[\w-]{1,40}', since='[0-9]{1,15}', size='[0-9]{1,7}'); live = self.ai().live()   # read before the data: an answer that ends right now is complete there
        with self.server.data.read() as c: return self.seen(c, self.own(c, which), live, int(since), int(size))
    def chat_ask(self, body):
        op, which, words = shape(body, 'op', 'chat', 'text'); match(r'[\w-]{16,64}', op); words = text(words, chat.MAX_WORDS); one = self.ai()
        if not words: raise bad('Type a message first.')
        words = chat.letters(words)
        with self.server.data.write() as c:
            person = self.who(c)['id']; before = c.execute('SELECT chat FROM messages JOIN chats ON chats.id=messages.chat WHERE person=? AND op=?', (person, op)).fetchone()   # the same question, sent again because the answer got lost
            if before: return self.seen(c, self.own(c, before['chat']))
            row = which is not None and self.own(c, which); self.room(c, person, row)
            if not row: row = chat.own(c, person, chat.fresh(c, person, services.plain(words, 60) or 'Chat', int(time.time())))
            chat.add(c, row['id'], 'you', words, op=op); return self.write(c, person, row)
    def chat_again(self, body):
        which, message = shape(body, 'chat', 'message'); whole(message, 0, 2 ** 53)
        with self.server.data.write() as c:
            row = self.own(c, which); last = c.execute('SELECT * FROM messages WHERE chat=? ORDER BY id DESC LIMIT 1', (row['id'],)).fetchone()
            if not last or last['id'] != message or last['who'] != 'ai': raise Refused(409, 'changed', 'This chat went on in the meantime.')
            self.room(c, row['person'], None); c.execute('DELETE FROM messages WHERE id=?', (message,)); return self.write(c, row['person'], row)
    def room(self, c, person, row):
        """May this person ask something now? Checked in the same step as the saving, so nobody slips through."""
        one = self.ai(); going = c.execute("SELECT messages.id, person FROM messages JOIN chats ON chats.id=messages.chat WHERE state='going'").fetchall(); live = one.live()
        for r in going:
            if r['id'] not in live: c.execute("UPDATE messages SET state='cut' WHERE id=?", (r['id'],))   # its end could not be saved
        if any(r['person'] == person and r['id'] in live for r in going): raise Refused(409, 'writing', 'Your last answer is still being written. Wait for it, or stop it.')
        if sum(r['id'] in live for r in going) >= chat.MAX_ANSWERS: raise Refused(429, 'busy', 'The AI is busy with other people’s questions. Try again in a moment.')
        if row is not None:
            if row and c.execute('SELECT count(*) FROM messages WHERE chat=?', (row['id'],)).fetchone()[0] + 2 > chat.MAX_MESSAGES: raise Refused(409, 'full', 'This chat is full. Start a new one.')
            if not row and c.execute('SELECT count(*) FROM chats WHERE person=?', (person,)).fetchone()[0] >= chat.MAX_CHATS: raise Refused(409, 'full', 'You have %d chats, and that is the most. Delete some first.' % chat.MAX_CHATS)
        if c.execute('SELECT coalesce(sum(length(text)), 0) FROM messages JOIN chats ON chats.id=messages.chat WHERE person=?', (person,)).fetchone()[0] > chat.STORED_MOST: raise Refused(409, 'full', 'Your chats take up too much room. Delete some first.')
    def write(self, c, person, row):
        one = self.ai()
        try:
            before, left_out = one.fitting(chat.talk(c, row['id'])); message = chat.add(c, row['id'], 'ai', '', 'going', left_out); c.execute('UPDATE chats SET changed=? WHERE id=?', (int(time.time()), row['id']))
            one.begin(chat.Job(person, row['id'], message), before)   # it can save only after this step is saved
        except services.Failed as error: raise Refused(413 if error.why == 'too-long' else 503, error.why, one.words(error.why)) from None
        return self.seen(c, row)
    def chat_stop(self, body):
        which = shape(body, 'chat')[0]; one = self.ai()
        with self.server.data.read() as c: row = self.own(c, which)
        one.stop('stopped', lambda job: job.chat == row['id'])
        with self.server.data.read() as c: return self.seen(c, self.own(c, which))
    def chat_remove(self, body):
        which = shape(body, 'chat')[0]; one = self.ai()
        with self.server.data.write() as c: row = self.own(c, which); c.execute('DELETE FROM chats WHERE id=?', (row['id'],))
        one.stop('gone', lambda job: job.chat == row['id']); return 200, {}
    def chat_clear(self, body):
        shape(body); one = self.ai()
        with self.server.data.write() as c: person = self.who(c)['id']; c.execute('DELETE FROM chats WHERE person=?', (person,))
        one.stop('gone', lambda job: job.person == person); return 200, {}
class Play:
    """One clip on its way to one person. It stops within a second when the camera becomes private or the person is signed out."""
    def __init__(self, handler, which, person):
        self.handler, self.which, self.person, self.house, self.clip, self.start, self.stop = handler, which, person, handler.server, None, 0, 0
        with self.house.open_lock:
            if self.house.plays[person] >= MAX_PLAYS_EACH or sum(self.house.plays.values()) >= MAX_PLAYS: self.person = None; raise Refused(429, 'busy', 'Too many clips are playing. Close one and try again.')
            self.house.plays[person] += 1
    def pieces(self):
        checked = time.monotonic()
        while self.start < self.stop:
            if time.monotonic() - checked > .5:
                try:
                    with self.house.data.read() as c: self.handler.event(c, self.which)
                except (Refused, sqlite3.Error): return
                checked = time.monotonic()
            piece = self.clip.piece(self.start, min(PIECE, self.stop - self.start)); self.start += len(piece)
            if not piece: return
            yield piece
    def done(self):
        self.clip = None   # lets go of the file
        with self.house.open_lock:
            if self.person: self.house.plays[self.person] -= 1; self.person = None; self.house.plays += collections.Counter()   # forgets the zeros
def INVITE_OVER(): return Refused(403, 'invite', 'This invite was already used or is too old. Ask the owner for a new one.')
ACTIONS = {'/api/me': ('GET', 0, Handler.me), '/api/state': ('GET', 0, Handler.state), '/api/people': ('GET', 0, Handler.people), '/api/services': ('GET', 0, Handler.services), '/api/cameras': ('GET', 0, Handler.cameras), '/api/calendar': ('GET', 0, Handler.calendar), '/api/weather': ('GET', 0, Handler.weather), '/api/chats': ('GET', 0, Handler.chats), '/api/chat': ('GET', 0, Handler.chat_seen), '/api/chat/ask': ('POST', CHAT_BODY, Handler.chat_ask),
    '/api/cameras/picture': ('GET', 0, Handler.camera_picture), '/api/cameras/event': ('GET', 0, Handler.event_picture), '/api/cameras/clip': ('GET', 0, Handler.clip), '/api/change': ('POST', BIG_BODY, Handler.change),
    **{'/api/' + path: ('POST', SMALL_BODY, action) for path, action in {'setup': Handler.first_owner, 'join': Handler.join, 'signin': Handler.signin, 'signout': Handler.signout, 'password': Handler.password, 'device/signout': Handler.device_out,
        'invite': Handler.invite, 'invite/cancel': Handler.invite_cancel, 'person/signout': Handler.person_out, 'person/remove': Handler.person_remove, 'adblock': Handler.adblock, 'gamemode': Handler.gamemode, 'cameras/change': Handler.cameras_change,
        'chat/again': Handler.chat_again, 'chat/stop': Handler.chat_stop, 'chat/remove': Handler.chat_remove, 'chat/clear': Handler.chat_clear}.items()}}

# ---------- The list for TwoKnock ----------
class Feed(Small):
    """Says what is paused, muted or private, in the format TwoKnock reads. TwoKnock asks without a password, so every program on
    this computer can read it: a time and Frigate's camera names, nothing else. A browser gets nothing."""
    def __init__(self, data, port): self.data, self.asked = data, 0; super().__init__(port, FeedHandler, 8)
class FeedHandler(http.server.BaseHTTPRequestHandler):
    timeout = 5
    def version_string(self): return 'PorchLeaf'
    def log_message(self, *a): pass
    def say(self, status, words):
        raw = json.dumps(words).encode(); self.send_response(status)
        for name, value in {'Content-Type': 'application/json', 'Content-Length': str(len(raw)), 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Cross-Origin-Resource-Policy': 'same-origin', 'Connection': 'close'}.items(): self.send_header(name, value)
        self.end_headers(); self.wfile.write(raw)
    def send_error(self, code, message=None, explain=None): self.say(code, {'error': 'That request was not understood.'})
    def do_GET(self):
        hosts = ['%s:%d' % (name, self.server.server_port) for name in ('127.0.0.1', 'localhost')]
        if (self.headers.get_all('Host') or []) not in [[host] for host in hosts] or any(self.headers.get(name) for name in ('Origin', 'Sec-Fetch-Site', 'Sec-Fetch-Mode')): return self.say(403, {'error': 'This is only for TwoKnock.'})
        if self.path != '/alerts': return self.say(404, {'error': 'There is nothing here.'})
        try:
            with self.server.data.read() as c: now = controls(c)
        except (sqlite3.Error, OSError) as error: note('the list for TwoKnock could not be read: ' + type(error).__name__); return self.say(503, {'error': 'The settings could not be read.'})   # never an empty list
        self.server.asked = time.monotonic(); self.say(200, {'paused_until': now['paused'], 'muted': sorted(now['muted']), 'privacy': sorted(now['private'])})

# ---------- The terminal ----------
def backup(data, target):
    target = Path(target).expanduser().resolve()
    if ROOT == target or ROOT in target.parents: raise Trouble('Keep backups outside the project folder.')
    try: os.close(os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError: raise Trouble('%s already exists. Choose a new name, so an older backup is never lost.' % target) from None
    except OSError as error: raise Trouble('%s could not be written: %s.' % (target, error.strerror)) from None
    try:
        with contextlib.closing(data.connect()) as source, contextlib.closing(sqlite3.connect(str(target), isolation_level=None)) as copy:
            source.backup(copy)
            there = {r[0] for r in copy.execute('SELECT name FROM sqlite_master')}
            for table in ('sessions', 'known', 'invites', 'finished', 'messages', 'chats'): copy.execute('DELETE FROM ' + table) if table in there else None   # so a stolen or restored copy signs nobody in. Chats are private, and a deleted one shouldn't live on in a backup
            copy.execute('VACUUM')
            if copy.execute('PRAGMA integrity_check').fetchone()[0] != 'ok': raise sqlite3.DatabaseError('the copy is damaged')
    except BaseException as error:
        with contextlib.suppress(OSError): target.unlink()
        if isinstance(error, sqlite3.Error): raise Trouble('No backup was made: %s.' % error) from None
        raise
    print('Saved to %s. It holds your lists, reminders, names, scrambled passwords and which cameras are private, so keep it private. Chats with the AI aren’t in it.' % target)
def reset_password(data, name):
    with data.read() as c: people = c.execute('SELECT * FROM people ORDER BY created').fetchall()
    row = next((r for r in people if name and r['key'] == name_key(person_name(name))), None)
    if not row: raise Trouble('Say whose password, like: reset-password "%s". People here: %s.' % (people[0]['name'] if people else 'Sam', ', '.join(r['name'] for r in people) or 'nobody yet'))
    first = getpass.getpass('New password for %s: ' % row['name'])
    if getpass.getpass('The same again: ') != first: raise Trouble('Those were not the same. Nothing was changed.')
    stored = hash_password(new_password(first, row['name']))
    with data.write() as c:
        if not c.execute('UPDATE people SET password=? WHERE id=?', (stored, row['id'])).rowcount: raise Trouble('That person was just removed.')
        for table in ('sessions', 'known'): c.execute('DELETE FROM %s WHERE person=?' % table, (row['id'],))
    print('Done. %s is signed out everywhere and can sign in with the new password.' % row['name'])
def clean_address(value):
    if not value: return ''
    try: parts = urlsplit(value.lower()); port = parts.port
    except ValueError: parts = port = None
    if not parts or parts.scheme != 'https' or not re.fullmatch(r'[a-z0-9.-]+', parts.hostname or '') or parts.username or parts.path not in ('', '/') or parts.query or parts.fragment: raise Trouble('The address must look like https://home.example.net. Plain http is only for this computer.')
    return 'https://' + parts.hostname + (':%d' % port if port and port != 443 else '')
def data_place():
    base = os.environ.get('LOCALAPPDATA') if os.name == 'nt' else os.environ.get('XDG_DATA_HOME')
    return Path(base or Path.home() / '.local' / 'share') / 'porchleaf' / 'home.db'
def check(path):
    found = services.read_settings(path, ROOT)
    if not found: raise Trouble('Nothing is set up. The settings file goes here: %s. The README has an example.' % path)
    if not services.check(found, print): sys.exit(1)
def main(words=None):
    ask = argparse.ArgumentParser(description='PorchLeaf’s home server: a sign-in and shared lists for one household.')
    ask.add_argument('do', nargs='?', default='start', choices=['start', 'backup', 'reset-password', 'check']); ask.add_argument('what', nargs='?', default='', help='the new file for backup, or the name for reset-password')
    ask.add_argument('--data', default=str(data_place()), help='where the data is kept (%(default)s)'); ask.add_argument('--port', type=int, default=8000)
    ask.add_argument('--services', default='', help='the settings file for what you connect (services.ini next to the data)')
    ask.add_argument('--address', default='', help='the private https address your phones open'); said = ask.parse_args(words); os.umask(0o077)
    try:
        if said.do == 'backup':
            if not said.what: raise Trouble('Say where the backup should go, like: backup ~/porchleaf-backup.db')
            return backup(Data(said.data, create=False), said.what)
        if said.do == 'reset-password': return reset_password(Data(said.data, create=False), said.what)
        path = said.services or str(Path(said.data).expanduser().resolve().parent / 'services.ini')
        if said.do == 'check': return check(path)
        address = clean_address(said.address); programs = services.read_settings(path, ROOT); data = Data(said.data)
        try: house = House(data, said.port, address, programs)
        except (OSError, OverflowError) as error: raise Trouble('Port %d can’t be used: %s. Choose another one with --port.' % (said.port, getattr(error, 'strerror', None) or error)) from None
        watching = programs.get('cameras')
        if watching and watching.feed:
            try: house.offer(watching.feed)
            except OSError as error: raise Trouble('The feed port %d can’t be used: %s. Choose another one in the settings file.' % (watching.feed, error.strerror)) from None
    except (Trouble, services.Trouble) as error: sys.exit(str(error))
    except Refused as error: sys.exit(error.words)
    except sqlite3.Error as error: sys.exit('The data could not be used: %s.' % error)
    print('PorchLeaf is at %s' % (address or 'http://127.0.0.1:%d' % house.server_port) + ('  (this server listens on http://127.0.0.1:%d)' % house.server_port if address else ''))
    print('Data: %s' % data.path)
    if watching:
        with data.read() as c: now = controls(c)
        left = sorted({*now['muted'], *now['private']} - {one.frigate for one in watching.cameras.values()})
        if watching.feed: print('List for TwoKnock: http://127.0.0.1:%d/alerts' % watching.feed)
        if left: print('Still muted or private, but no longer in the settings file: %s. List them again to change that.' % ', '.join(left))
    if programs: print('Connected: %s, set up in %s' % (', '.join(programs), path)); signal.signal(signal.SIGTERM, signal.default_int_handler)   # so a stop from outside also gives the Pi-hole sign-in back
    if house.code: print('\nNobody lives here yet. Open the page and use this setup code to become the owner:\n\n    %s\n' % '-'.join(house.code[i:i + 4] for i in (0, 4, 8)))
    print('Press Ctrl+C to stop.', flush=True)
    with contextlib.suppress(KeyboardInterrupt): house.serve_forever()
    house.server_close()
if __name__ == '__main__': main()
