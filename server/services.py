"""Small, optional links from the home server to programs you already run: Uptime Kuma, Pi-hole and llama-swap here, Frigate
in cameras.py, calendars and the weather in days.py, and your AI in chat.py.

Only these four files talk to them. The page gets a few checked words and numbers, never an address, a password or what a
program really answered. Everything they send is treated as text from a stranger. Nothing here runs a command."""
import collections, configparser, contextlib, datetime, http.client, ipaddress, json, math, os, re, socket, ssl, threading, time
from pathlib import Path
from urllib.parse import urlsplit

KINDS = {'checks': ('Uptime Kuma', {'address', 'page'}), 'adblock': ('Pi-hole', {'address', 'password'}), 'gamemode': ('llama-swap', {'address', 'key'})}
BLOCKS = tuple(KINDS)                            # the ones that share one address on the home server
LINES = {'cameras': 'camera '}                      # parts that take several lines, each beginning with this
ONE_ASK, ONE_JOB, MOST = 4, 7, 2097152          # seconds for one request, seconds for everything one tap needs, bytes in one answer
FORGET = 90                                     # a reading older than this many seconds is not shown as the state of things
WORDS = {
    'no-answer': '%s doesn’t answer.', 'slow': '%s takes too long to answer.', 'moved': '%s sends visitors to another address. Put the exact address in the settings file.', 'certificate': 'The certificate of %s can’t be trusted.',
    'secret': '%s didn’t accept the password or key in the settings file.', 'busy': '%s allows no more sign-ins right now. This tries again by itself.', 'missing': '%s doesn’t have what this block needs. Check the settings file and its version.', 'odd': '%s sent an odd answer.',
    'dark': '%s has no picture from this camera right now.', 'big': 'This clip is too big to show here. Open it in %s.', 'full': 'Other clips are being fetched from %s right now. Try again in a moment.'}

class Trouble(Exception):
    """Something is wrong with the settings file. Its words never repeat an address or a secret."""
class Failed(Exception):
    """A program could not be read or changed. "why" is one of the WORDS."""
    def __init__(self, why): super().__init__(why); self.why = why
class Moved(Failed):
    """The answer is at another address. Only days.py ever goes there."""
    def __init__(self, to): super().__init__('moved'); self.to = to
class Changed(Exception):
    """What the person was looking at is no longer true."""

# ---------- The settings file ----------
def address(value):
    try: parts = urlsplit(value); port = parts.port
    except ValueError: return None
    host = (parts.hostname or '').lower()
    if parts.scheme not in ('http', 'https') or not re.fullmatch(r'[a-z0-9.-]{1,253}|[0-9a-f:.]{2,45}', host) or '@' in parts.netloc or port == 0 or parts.path not in ('', '/') or '?' in value or '#' in value: return None
    return parts.scheme, host, port or (443 if parts.scheme == 'https' else 80)
def read_settings(path, project):
    """The programs named in the settings file, or none when there is no such file."""
    path = Path(path).expanduser().resolve()
    if project == path or project in path.parents: raise Trouble('Keep the settings file outside the project folder.')
    try:
        with open(str(path), 'rb') as file:
            facts = os.fstat(file.fileno())
            if os.name != 'nt' and facts.st_mode & 0o077: raise Trouble('Other people on this computer can open %s. Run: chmod 600 "%s"' % (path, path))
            if os.name != 'nt' and facts.st_uid != os.getuid(): raise Trouble('%s belongs to someone else on this computer.' % path)
            raw = file.read(65537)
    except FileNotFoundError: return {}
    except OSError as error: raise Trouble('%s could not be read: %s.' % (path, error.strerror)) from None
    if len(raw) > 65536: raise Trouble('%s is too big for a settings file.' % path)
    said = configparser.ConfigParser(interpolation=None, default_section='\0', delimiters=('=',), comment_prefixes=('#',), empty_lines_in_values=False)
    try: said.read_string(raw.decode('utf-8-sig'))
    except (configparser.Error, UnicodeDecodeError) as error: raise Trouble('%s can’t be understood%s. See the example in the README.' % (path, ' near line %d' % error.lineno if getattr(error, 'lineno', None) else '')) from None
    found = {}
    for kind in said.sections():
        if kind not in KINDS: raise Trouble('The settings file has a part this server doesn’t know. The parts are %s.' % ', '.join('[%s]' % one for one in KINDS))
        name, allowed = KINDS[kind]; values = dict(said[kind])
        if not {line for line in values if not (kind in LINES and line.startswith(LINES[kind]))} <= allowed: raise Trouble('[%s] has a line this server doesn’t know. It takes: %s.' % (kind, ', '.join(sorted(allowed))))
        if kind in ('calendar', 'weather', 'chat'): found[kind] = MAKE[kind](name, None, values); continue   # these check their own lines
        where = address(values.get('address', ''))
        if not where: raise Trouble('[%s] needs an address like http://127.0.0.1:8080, with nothing after it.' % kind)
        if kind == 'checks' and not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', values.get('page', '')): raise Trouble('[checks] needs page = the last part of your status page’s address, in small letters.')
        secret = values.get('key' if kind == 'gamemode' else 'password', '')
        if kind == 'adblock' and not secret: raise Trouble('[adblock] needs password = an app password made in Pi-hole.')
        if len(secret) > 500 or not all(' ' < letter <= '~' for letter in secret): raise Trouble('The password or key in [%s] has a space or a letter that can’t be used.' % kind)
        found[kind] = MAKE[kind](name, where, values if kind == 'cameras' else values.get('page') or secret)
    zone = next((found[kind].zone for kind in ('calendar', 'cameras') if kind in found and found[kind].zone), None)   # a home has one clock
    for one in found.values():
        if getattr(one, 'zone', zone) is None: one.zone = zone
    return found
def home_clock(zone, back, on):
    """The home's clock, so a phone in another time zone shows the same times: [[since when, minutes ahead of UTC], ...] in
    milliseconds, from so many days ago until so many days from now. Without a zone it is this computer's clock."""
    def ahead(at): there = datetime.datetime.fromtimestamp(at, zone); return int((there if zone else there.astimezone()).utcoffset().total_seconds() // 60)
    now, step = int(time.time()), 21600; first = now - back * 86400; steps = [[first * 1000, ahead(first)]]
    for end in range(first + step, now + on * 86400 + 1, step):
        if ahead(end) == steps[-1][1]: continue
        low, high = end - step, end   # the clocks change in here
        while high - low > 1: middle = (low + high) // 2; low, high = (middle, high) if ahead(middle) == steps[-1][1] else (low, middle)
        steps.append([high * 1000, ahead(high)])
    return steps

# ---------- Which addresses ----------
def public(address):
    """Is this address on the open internet? Addresses that carry another one inside count as that one."""
    ip = ipaddress.ip_address(address.partition('%')[0])
    if ip.version == 6:
        inner = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None) or (ipaddress.ip_address(int(ip) & 0xffffffff) if ip in ipaddress.ip_network('64:ff9b::/96') else None)
        if inner: ip = inner
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.version == 6 and ip.is_site_local)
def home(address):
    """Is this address this computer or in the house? Tailscale's private addresses (100.64.0.0/10) count too."""
    ip = ipaddress.ip_address(address.partition('%')[0]); ip = getattr(ip, 'ipv4_mapped', None) or ip
    return any(ip.version == net.version and ip in net for net in HOME)
HOME = [ipaddress.ip_network(net) for net in ('127.0.0.0/8', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '100.64.0.0/10', '::1/128', 'fc00::/7', 'fe80::/10')]
def reach(host, port, left, allowed, why):
    """Connects to an address that is allowed, and gives (the connection, the address). It checks the address itself and not only
    the name, so a name can't point somewhere else a moment later."""
    end, found = time.monotonic() + left, []
    for family, kind, proto, _, where in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
        if where not in [one[3] for one in found]: found.append((family, kind, proto, where))
    may = [one for one in found if allowed(one[3][0])][:4]
    if not may: raise Failed(why)
    for at, (family, kind, proto, where) in enumerate(may):
        wire = socket.socket(family, kind, proto)
        try: wire.settimeout(max(.1, (end - time.monotonic()) / (len(may) - at))); wire.connect(where); return wire, where[0]
        except OSError:
            wire.close()
            if at == len(may) - 1: raise

# ---------- Asking one program ----------
def plain(value, longest=80):
    """Text from outside, without line breaks, hidden characters or tricks with the reading direction."""
    return re.sub(r'\s+', ' ', ''.join(letter if letter.isprintable() else ' ' for letter in value[:1000])).strip()[:longest] if isinstance(value, str) else ''
def number(value, low, high):
    if type(value) not in (int, float) or not low <= value <= high or not math.isfinite(value): raise Failed('odd')
    return value
def part(value, name, kind):
    """One piece of an answer, only if it is there and of the right kind."""
    if not isinstance(value, dict) or not isinstance(value.get(name), kind): raise Failed('odd')
    return value[name]
def understood(raw):
    try: return json.loads(raw.decode('utf-8'))
    except (ValueError, RecursionError): raise Failed('odd') from None

class Service:
    """One program. Pages always get the last reading at once and never wait for the program itself. At most one
    request job runs at a time, however many phones are looking."""
    FRESH = 10
    def __init__(self, name, where, secret):
        self.name, self.where, self.secret = name, where, secret
        self.job, self.lock, self.closed = threading.Lock(), threading.Lock(), False
        self.reading, self.read_at, self.why, self.failed_at, self.began = None, -math.inf, '', -math.inf, 0   # never
        self.say = lambda words: None
    @contextlib.contextmanager
    def open(self, method, path, until, body=None, headers=None, lasts=None, connect=None):
        """One request to exactly the address in the settings file. It follows no redirect, uses no proxy and ends at "until"."""
        left = min(lasts or ONE_ASK, until - time.monotonic())
        if left <= 0: raise Failed('slow')
        end = time.monotonic() + left; line = cut = None
        try:
            line = (connect or self.line)(left); wire = line.sock; self.met(wire)
            def stop():
                with contextlib.suppress(Exception): wire.shutdown(socket.SHUT_RDWR)   # also ends an answer that arrives one letter at a time
            cut = threading.Timer(max(0, end - time.monotonic()), stop); cut.daemon = True; cut.start()
            line.request(method, path, None if body is None else json.dumps(body), {'Accept-Encoding': 'identity', 'User-Agent': 'PorchLeaf', **({} if body is None else {'Content-Type': 'application/json'}), **(headers or {})})
            answer = line.getresponse()
            if 300 <= answer.status < 400: raise Moved(answer.headers.get('Location') or '')
            yield answer
            if time.monotonic() >= end: raise Failed('slow')   # cut off, so what came in may be half an answer
        except Failed as error:
            if error.why == 'odd' and time.monotonic() >= end: raise Failed('slow') from None
            raise
        except ssl.SSLCertVerificationError: raise Failed('certificate') from None
        except (socket.timeout, TimeoutError): raise Failed('slow') from None
        except (OSError, http.client.HTTPException, ValueError, AttributeError): raise Failed('slow' if time.monotonic() >= end else 'no-answer') from None
        finally:
            if cut: cut.cancel()
            if line: line.close()
    def line(self, left):
        scheme, host, port = self.where
        line = http.client.HTTPSConnection(host, port, timeout=left, context=self.trust()) if scheme == 'https' else http.client.HTTPConnection(host, port, timeout=left)
        line.connect(); return line
    def trust(self): return ssl.create_default_context()
    def met(self, wire): pass   # a place to look at who answered, before anything is sent
    @staticmethod
    def all(answer, most):
        """A whole answer. One that is too long, or that ends before its own length, counts as odd."""
        raw = answer.read(most + 1)
        if len(raw) > most or answer.length: raise Failed('odd')
        return raw
    def ask(self, method, path, until, body=None, headers=None):
        with self.open(method, path, until, body, headers) as answer: return answer.status, self.all(answer, MOST)
    def get(self, path, until, headers=None):
        status, raw = self.ask('GET', path, until, headers=headers)
        if status in (401, 403): raise Failed('secret')
        if status == 404: raise Failed('missing')
        if status != 200: raise Failed('odd')
        return understood(raw)
    # What a page sees
    def look(self):
        """The last reading, right away. An old one starts a new reading in the background."""
        with self.lock:
            now = time.monotonic(); newest = max(self.read_at, self.failed_at); start = not self.closed and not self.began and (now - newest >= self.pause() or self.over(now))
            if start: self.began = now
        if start:
            try: threading.Thread(target=self.refresh, daemon=True).start()
            except RuntimeError: self.began = 0
        return self.shown()
    def pause(self): return self.FRESH   # seconds until the next reading
    def over(self, now): return False
    def shown(self):
        with self.lock:
            now = time.monotonic()
            if self.why and now - self.failed_at < FORGET: return {'state': 'unknown', 'why': WORDS[self.why] % self.name, **({'age': int(now - self.read_at)} if self.reading else {})}
            if self.reading and not self.why and now - self.read_at < FORGET: return {**self.show(self.reading, now - self.read_at), 'age': int(now - self.read_at)}
            if self.began and now - self.began > ONE_JOB + 3: return {'state': 'unknown', 'why': WORDS['slow'] % self.name}
            return {'state': 'waiting'}
    def show(self, reading, age): return reading
    def refresh(self):
        try:
            with self.job: self.renew(time.monotonic() + ONE_JOB)
        finally: self.began = 0
    def renew(self, until):
        """Reads the program and keeps what it said. Call it only while holding "job"."""
        if self.closed: return
        try: reading, why = self.read(until), ''
        except Failed as error: reading, why = None, error.why
        except Exception as error: self.say('%s: a mistake while reading: %s' % (self.name, type(error).__name__)); reading, why = None, 'odd'
        with self.lock:
            if why and why != self.why: self.say('%s: %s' % (self.name, why))
            self.why, now = why, time.monotonic()
            if why: self.failed_at = now
            else: self.reading, self.read_at = reading, now
    def switch(self, work):
        """Runs one change for an owner: reads first, changes, and reads again. It gives what is true afterwards."""
        until = time.monotonic() + ONE_JOB
        if not self.job.acquire(timeout=2): raise Failed('slow')
        try:
            if self.closed: raise Failed('no-answer')
            self.renew(until)
            if self.why: raise Failed(self.why)
            try: work(self.reading, until)
            except Changed: raise   # nothing was sent, and the reading is a moment old
            except Failed: self.renew(until); raise
            self.renew(until)
            if self.why: raise Failed(self.why)
            return self.shown()
        finally: self.job.release()
    def help(self, say): pass
    def close(self): self.closed = True

# ---------- Uptime Kuma: a published status page, read without a password ----------
class Checks(Service):
    FRESH = 30
    STATES = {0: 'down', 1: 'up', 2: 'pending', 3: 'care'}
    def read(self, until):
        page, beats = self.get('/api/status-page/' + self.secret, until), part(self.get('/api/status-page/heartbeat/' + self.secret, until), 'heartbeatList', dict)
        found, now = collections.OrderedDict(), time.time()
        for group in part(page, 'publicGroupList', list):
            for one in part(group, 'monitorList', list):
                which, name = part(one, 'id', int), plain(one.get('name'))
                if len(found) >= 200: raise Failed('odd')
                found.setdefault(which, {'name': name or 'No name', **self.last(beats.get(str(which)), now)})
        return {'state': 'read', 'checks': list(found.values())}
    def last(self, beats, now):
        """The state of one check. A check that was paused keeps its last state in Uptime Kuma, so a state counts only while new ones keep coming."""
        if beats is None or beats == []: return {'is': 'never'}
        if not isinstance(beats, list): raise Failed('odd')
        times = [self.moment(part(beat, 'time', str)) for beat in beats[-12:]]; steps = sorted(abs(b - a) for a, b in zip(times, times[1:])); ago = now - times[-1]
        state = self.STATES.get(part(beats[-1], 'status', int))
        if not state or ago < -300: raise Failed('odd')
        return {'is': 'old' if ago > (steps[len(steps) // 2] * 2.5 + 180 if steps else 600) else state, 'ago': max(0, int(ago))}
    @staticmethod
    def moment(said):
        got = re.fullmatch(r'(\d{4})-(\d\d)-(\d\d)[ T](\d\d):(\d\d):(\d\d)(\.\d+)?Z?', said, re.ASCII)
        try: return datetime.datetime(*map(int, got.groups()[:6]), tzinfo=datetime.timezone.utc).timestamp()
        except (AttributeError, ValueError, OverflowError): raise Failed('odd') from None
    def show(self, reading, age): return {**reading, 'checks': [{**one, **({'ago': one['ago'] + int(age)} if 'ago' in one else {})} for one in reading['checks']]}

# ---------- Pi-hole 6: its state, and pausing with its own timer ----------
class AdBlock(Service):
    """Signs in with an app password and keeps that one sign-in. After a refusal it waits before it tries again."""
    sid, wait_until, wait_why = None, 0, ''
    def sign_in(self, until):
        if time.monotonic() < self.wait_until: raise Failed(self.wait_why)
        status, raw = self.ask('POST', '/api/auth', until, {'password': self.secret})
        if status in (401, 403, 429): self.wait_why, pause = ('busy', 60) if status == 429 else ('secret', 300); self.wait_until = time.monotonic() + pause; raise Failed(self.wait_why)
        if status == 404: raise Failed('missing')
        if status != 200: raise Failed('odd')
        session = part(understood(raw), 'session', dict); sid = session.get('sid')
        if session.get('valid') is not True or not (sid is None or isinstance(sid, str) and re.fullmatch(r'[\x21-\x7e]{1,200}', sid)): raise Failed('odd')
        self.sid = sid or ''   # a Pi-hole without a password needs none
    def signed(self, method, path, until, body=None):
        for turn in (1, 2):
            if self.sid is None: self.sign_in(until)
            status, raw = self.ask(method, path, until, body, {'X-FTL-SID': self.sid} if self.sid else None)
            if status != 401: break
            self.sid = None
        if status == 401: self.wait_until, self.wait_why = time.monotonic() + 300, 'secret'   # it signs in but doesn't count, so don't fill Pi-hole with sign-ins
        if status in (401, 403): raise Failed('secret')
        if status == 404: raise Failed('missing')
        if status == 429: raise Failed('busy')
        if status != 200: raise Failed('odd')
        return understood(raw)
    def read(self, until):
        now = self.signed('GET', '/api/dns/blocking', until); blocking, timer = part(now, 'blocking', str), now.get('timer')
        if blocking not in ('enabled', 'disabled'): raise Failed('odd')
        if timer is not None: number(timer, 0, 10 ** 9)
        counted = part(self.signed('GET', '/api/stats/summary', until), 'queries', dict); total = number(counted.get('total'), 0, 10 ** 15)
        state = ('on' if timer is None else 'brief') if blocking == 'enabled' else 'off' if timer is None else 'paused'   # brief: on, but only until a timer ends
        return {'state': state, **({} if timer is None else {'left': timer}), **({'share': round(number(counted.get('percent_blocked'), 0, 100), 1)} if total else {})}
    def over(self, now): return bool(self.reading and self.reading.get('left') is not None and now - self.read_at >= self.reading['left'] and self.failed_at < self.read_at)
    def show(self, reading, age): return {**reading, 'left': max(0, math.ceil(reading['left'] - age))} if 'left' in reading else reading
    def change(self, seen, minutes):
        """minutes: how long to pause, or 0 to turn blocking on. Only blocking that is simply on can be paused: a timer
        on top of anything else would make Pi-hole turn it on, or off, for good when the timer ends."""
        def work(now, until):
            if now['state'] != seen or minutes and seen != 'on': raise Changed()
            if not minutes and seen == 'on': return
            self.signed('POST', '/api/dns/blocking', until, {'blocking': not minutes, 'timer': minutes * 60 or None})
        got = self.switch(work)
        if got['state'] != ('paused' if minutes else 'on'): raise Changed()
        return got
    def close(self):
        """Gives the sign-in back, because Pi-hole only has room for a few."""
        self.closed = True
        if self.job.acquire(timeout=ONE_ASK + 1):
            try:
                if self.sid: self.ask('DELETE', '/api/auth', time.monotonic() + 2, headers={'X-FTL-SID': self.sid})
            except Failed: pass
            finally: self.sid = None; self.job.release()

# ---------- llama-swap: pause its models, and let them back ----------
class GameMode(Service):
    FRESH = 5
    def headers(self): return {'Authorization': 'Bearer ' + self.secret} if self.secret else None
    def read(self, until):
        """llama-swap tells whether it is paused only at the start of its stream of events. This reads that far and hangs up."""
        got = {}
        try: self.listen(got, until)
        except Failed as error: raise Failed('missing' if error.why == 'slow' and 'modelStatus' in got else error.why) from None   # an older one never says it
        if not isinstance(got['modelStatus'], list): raise Failed('odd')
        mine = [part(one, 'state', str) for one in got['modelStatus'] if isinstance(one, dict) and not one.get('peerID')]   # a peer is another computer
        loaded = sum(state not in ('stopped', 'shutdown') for state in mine); paused = part(got['pauseChanged'], 'paused', bool); held = got['pauseChanged'].get('models')
        return {'state': 'moving' if paused and loaded else 'games' if paused else 'ai', 'loaded': loaded, 'held': sum(on is True for on in held.values()) if isinstance(held, dict) else 0}
    def listen(self, got, until):
        size = 0
        with self.open('GET', '/api/events', until, headers=self.headers()) as answer:
            if answer.status in (401, 403): raise Failed('secret')
            if answer.status == 404: raise Failed('missing')
            if answer.status != 200 or not answer.headers.get_content_type() == 'text/event-stream': raise Failed('odd')
            while not {'modelStatus', 'pauseChanged'} <= set(got):
                line = answer.readline(MOST); size += len(line)
                if not line or size >= MOST: raise Failed('odd')
                if line.startswith(b'data:'):
                    event = understood(line[5:]); kind = part(event, 'type', str)
                    if kind in ('modelStatus', 'pauseChanged'): got[kind] = understood(part(event, 'data', str).encode('utf-8', 'replace'))
    def change(self, seen, games):
        def work(now, until):
            if now['state'] != seen: raise Changed()
            if games == (now['state'] != 'ai'): return
            try: status, _ = self.ask('POST', '/api/models/' + ('pause' if games else 'resume'), min(until, time.monotonic() + ONE_ASK), headers=self.headers())
            except Failed as error:
                if error.why == 'slow': return   # stopping a model can take a while; what is true gets read right after this
                raise
            if status in (401, 403): raise Failed('secret')
            if status in (404, 405): raise Failed('missing')
            if status != 200: raise Failed('odd')
        got = self.switch(work)
        if (got['state'] == 'ai') == games: raise Failed('odd')
        return got
MAKE = {'checks': Checks, 'adblock': AdBlock, 'gamemode': GameMode}

# ---------- For the terminal ----------
def check(found, say):
    """Reads each program once and says in plain words what came back. It changes nothing."""
    fine = True
    for kind, one in found.items():
        if kind in ('calendar', 'weather', 'chat'): fine = one.check(say) and fine; one.close(); continue
        scheme, host, _ = one.where
        if (one.secret if kind != 'cameras' else one.user) and kind != 'checks' and scheme == 'http' and not (host == 'localhost' or host.startswith('127.') or host == '::1'): say('[%s] Note: over plain http, others on that network could read your password or key.' % kind)
        one.renew(time.monotonic() + ONE_JOB); now = one.shown()
        if now['state'] == 'unknown': fine = False; say('[%s] Not working. %s' % (kind, now['why'])); one.help(say)
        elif kind == 'cameras': fine = one.check(now, say) and fine
        elif kind == 'checks': say('[checks] Works. %d on the page, %d up, %d down, %d other.' % (len(now['checks']), *(sum(c['is'] == state for c in now['checks']) for state in ('up', 'down')), sum(c['is'] not in ('up', 'down') for c in now['checks'])))
        elif kind == 'adblock': say('[adblock] Works. Blocking is %s.' % {'on': 'on', 'off': 'turned off without a timer', 'paused': 'paused', 'brief': 'on until a timer ends'}[now['state']])
        else: say('[gamemode] Works. The models are %s, %d loaded.' % ('allowed' if now['state'] == 'ai' else 'paused', now['loaded']))
        one.close()
    return fine
