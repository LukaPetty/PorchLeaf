"""Stand-ins for Uptime Kuma, Pi-hole, llama-swap, Frigate, a calendar provider, Open-Meteo and an AI, for the tests. They answer like the real ones and can be told to misbehave."""
import http.server, json, re, threading, time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
MEDIA = Path(__file__).resolve().parent / 'media'   # a drawn test pattern, no real place
def stamp(ago): return time.strftime('%Y-%m-%d %H:%M:%S.000', time.gmtime(time.time() - ago))
class Fake:
    """trick(handler) may answer instead; it returns True when it did."""
    def __init__(self):
        fake, self.asked, self.trick = self, [], None
        class Answers(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def send(self, status, body, kind='application/json', **more):
                raw = body if isinstance(body, bytes) else json.dumps(body).encode(); self.send_response(status)
                for name, value in {'Content-Type': kind, 'Content-Length': str(len(raw)), **{k.replace('_', '-'): v for k, v in more.items()}}.items(): self.send_header(name, value)
                self.end_headers(); self.wfile.write(raw)
            def any(self):
                self.said = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'null'); fake.asked.append((self.command, self.path))
                try:
                    if not (fake.trick and fake.trick(self)): fake.answer(self)
                except OSError: pass
            do_GET = do_POST = do_DELETE = any
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Answers); self.server.daemon_threads = True; self.server.block_on_close = False
        self.where = ('http', '127.0.0.1', self.server.server_port); threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02}, daemon=True).start()
    def stop(self): self.server.shutdown(); self.server.server_close()
class Kuma(Fake):
    def __init__(self): super().__init__(); self.checks = [('Photo album', 1, 30), ('Recipe box', 1, 50), ('Music player', 1, 20)]   # name, state, seconds ago; no state: never checked
    def answer(self, h):
        if h.path == '/api/status-page/home': return h.send(200, {'config': {'title': 'Home'}, 'publicGroupList': [{'id': 1, 'monitorList': [{'id': n, 'name': c[0], 'url': 'http://hidden.example'} for n, c in enumerate(self.checks)]}]})
        if h.path == '/api/status-page/heartbeat/home': return h.send(200, {'heartbeatList': {str(n): [] if c[1] is None else [{'status': c[1], 'time': stamp(c[2] + 60 * back), 'msg': 'hidden words'} for back in (3, 2, 1, 0)] for n, c in enumerate(self.checks)}, 'uptimeList': {}})
        h.send(404, {'msg': 'Status Page Not Found'})
class Hole(Fake):
    password, on, timer, seats, total = 'lab-app-password', True, None, 16, 1200
    def __init__(self): super().__init__(); self.sids, self.made = set(), 0
    def left(self):
        if self.timer and time.time() >= self.timer: self.on, self.timer = not self.on, None
        return self.timer and self.timer - time.time()
    def answer(self, h):
        if h.path == '/api/auth' and h.command == 'POST':
            if h.said != {'password': self.password}: return h.send(401, {'session': {'valid': False, 'sid': None}})
            if len(self.sids) >= self.seats: return h.send(429, {'error': {'key': 'api_seats_exceeded'}})
            self.made += 1; sid = 'sid+%d=' % self.made; self.sids.add(sid); return h.send(200, {'session': {'valid': True, 'sid': sid, 'csrf': 'x', 'validity': 1800}})
        if h.headers.get('X-FTL-SID') not in self.sids: return h.send(401, {'error': {'key': 'unauthorized'}})
        if h.path == '/api/auth': self.sids.discard(h.headers['X-FTL-SID']); h.send_response(204); return h.end_headers()
        if h.path == '/api/stats/summary': return h.send(200, {'queries': {'total': self.total, 'blocked': self.total // 4, 'percent_blocked': 24.96 if self.total else 0}})
        if h.command == 'POST': self.on, self.timer = h.said['blocking'], h.said['timer'] and time.time() + h.said['timer']
        left = self.left(); h.send(200, {'blocking': 'enabled' if self.on else 'disabled', 'timer': left, 'took': 0})
class Swap(Fake):
    key, paused, state, held, old, peer = 'lab-key', False, 'ready', {}, False, True
    def answer(self, h):
        if h.headers.get('Authorization') != 'Bearer ' + self.key: return h.send(401, {'error': 'unauthorized'})
        if h.path == '/api/models/pause': self.paused, self.state = True, 'stopped'; return h.send(200, {'paused': True})
        if h.path == '/api/models/resume': self.paused = False; return h.send(200, {'paused': False})
        if h.path != '/api/events': return h.send(404, b'404 page not found', 'text/plain')
        h.send_response(200); h.send_header('Content-Type', 'text/event-stream'); h.end_headers()
        models = [{'id': 'hidden-model', 'state': self.state, 'peerID': ''}] + ([{'id': 'far', 'state': 'ready', 'peerID': 'elsewhere'}] if self.peer else [])
        for kind, data in (('modelStatus', models), ('uiConfig', {}), *(() if self.old else (('pauseChanged', {'paused': self.paused, 'models': self.held}),))): h.wfile.write(b'event:message\ndata:' + json.dumps({'type': kind, 'data': json.dumps(data)}).encode() + b'\n\n')
        h.wfile.flush(); time.sleep(1.5 if self.old else 20)
class Frigate(Fake):
    """Three cameras, and "attic", which is never in PorchLeaf's settings. With a user it wants a sign-in, like Frigate's own port 8971."""
    user, password, role, sees, turn, sloppy = 'porchleaf', 'lab-view-password', 'viewer', None, 0, False
    def __init__(self, signed=False):
        super().__init__(); self.signed, self.tokens, self.logins, self.fps = signed, set(), 0, {'front_gate': 5.0, 'veg_patch': 5.1, 'shed_cam': 4.9, 'attic': 5.0}
        self.picture, self.video, self.events = (MEDIA / 'picture.jpg').read_bytes(), (MEDIA / 'clip.mp4').read_bytes(), []
    def add(self, camera, label, ago=3600, lasts=20, says='', clip=True, still=True, **more):
        """An event that began so many seconds ago. lasts=None: still going on."""
        self.turn += 1; begun = time.time() - ago; event = {'id': '%.6f-ab%04d' % (begun, self.turn), 'camera': camera, 'label': label, 'sub_label': 'hidden name', 'zones': ['hidden_zone'], 'start_time': begun, 'end_time': None if lasts is None else begun + lasts, 'has_clip': clip, 'has_snapshot': still, 'data': {'description': says, 'score': .8}, **more}
        self.events.append(event); return event['id']
    def answer(self, h):
        parts = urlsplit(h.path); path, query = parts.path, {k: v[0] for k, v in parse_qs(parts.query).items()}
        if path == '/api/login' and h.command == 'POST':
            self.logins += 1
            if h.said != {'user': self.user, 'password': self.password}: return h.send(401, {'message': 'Login failed'})
            token = 'aaa%d.bbb.ccc' % self.logins; self.tokens.add(token); return h.send(200, b'', 'text/plain', Set_Cookie='frigate_token=%s; HttpOnly; Max-Age=86400; Path=/' % token)
        if self.signed and path != '/api/login' and (h.headers.get('Authorization') or '')[7:] not in self.tokens: return h.send(401, b'', 'text/plain', location='/login')
        sees = self.sees or list(self.fps); no = lambda status=404: h.send(status, {'success': False, 'message': 'hidden words'})
        if path == '/api/version': return h.send(200, b'0.18.4-e078001', 'text/plain')
        if path == '/api/profile': return h.send(200, {'username': self.user, 'role': self.role, 'allowed_cameras': sees})
        if path == '/api/stats': return h.send(200, {'cameras': {name: {'camera_fps': fps, 'ffmpeg_pid': 7} for name, fps in self.fps.items() if name in sees}, 'service': {'version': 'hidden'}})
        if path == '/api/events':
            found = [e for e in self.events if e['camera'] in query['cameras'].split(',') and e['camera'] in sees and e['label'] in query['labels'].split(',') and (self.sloppy or e['start_time'] > float(query['after']))]
            return h.send(200, sorted(found, key=lambda e: -e['start_time'])[:int(query['limit'])])
        latest = re.fullmatch('/api/([a-z_]+)/latest.jpg', path)
        if latest: return no() if latest[1] not in self.fps else no(403) if latest[1] not in sees else h.send(200, self.picture, 'image/jpeg', X_Hidden='yes', **({} if self.fps[latest[1]] else {'X_Frigate_Offline': 'true'}))
        one = re.fullmatch('/api/events/([^/]+)/(thumbnail.jpg|snapshot.jpg|clip.mp4)', path); event = one and next((e for e in self.events if e['id'] == one[1]), None)
        if not event: return no()
        if event['camera'] not in sees: return no(403)
        if one[2] != 'clip.mp4': return h.send(200, self.picture, 'image/jpeg')
        if not event['has_clip']: return no()
        h.send_response(200); h.send_header('Content-Type', 'video/mp4'); h.end_headers(); h.wfile.write(self.video)   # like Frigate: no size and no pieces
class Shelf(Fake):
    """A calendar provider: {path: the file, or a function that gives it}. "to" sends visitors on, {path: address}."""
    def __init__(self): super().__init__(); self.files, self.to = {}, {}
    def link(self, path): return 'http://127.0.0.1:%d%s' % (self.where[2], path)
    def answer(self, h):
        if h.path in self.to: return h.send(302, b'', 'text/plain', Location=self.to[h.path])
        said = self.files.get(h.path); said = said() if callable(said) else said
        h.send(404, b'hidden words') if said is None else h.send(200, said.encode() if isinstance(said, str) else said, 'text/calendar')
def event(title, start, end='', *more, uid=''):
    """One event as lines. start and end are what comes after DTSTART and DTEND, like ;VALUE=DATE:20260105"""
    return ['BEGIN:VEVENT', 'UID:' + (uid or title), 'SUMMARY:' + title, 'DTSTART' + start, *(['DTEND' + end] if end else []), 'LOCATION:hidden place', 'DESCRIPTION:hidden notes', 'ATTENDEE;CN=hidden guest:mailto:guest@hidden.example', 'URL:https://hidden.example/room', *more,
        'BEGIN:VALARM', 'TRIGGER:-PT10M', 'DURATION:PT5M', 'SUMMARY:hidden alarm', 'END:VALARM', 'END:VEVENT']
def file(*events, more=()): return '\r\n'.join(['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//PorchLeaf tests//EN', *more, *(line for one in events for line in one), 'END:VCALENDAR', ''])
class Sky(Fake):
    """Open-Meteo, with a day that is made up around the present hour."""
    temp, code, day, ahead = 12.4, 2, 1, 0
    codes = [2, 2, 3, 3, 61, 61, 80, 3, 1, 0, 0, 0]
    def said(self):
        now = time.time(); midnight = (now + self.ahead) // 86400 * 86400 - self.ahead; hours = [int(midnight + 3600 * n) for n in range(48)]; first = int((now - midnight) // 3600)
        return {'latitude': 1.0, 'longitude': 2.0, 'timezone': 'Hidden/Place', 'current_units': {'temperature_2m': '°C'}, 'current': {'time': int(now // 900 * 900), 'interval': 900, 'temperature_2m': self.temp, 'weather_code': self.code, 'is_day': self.day},
            'hourly': {'time': hours, 'temperature_2m': [round(self.temp - abs(n - first) * .7, 1) for n in range(48)], 'precipitation_probability': [40 if n - first in (4, 5, 6) else 0 for n in range(48)], 'weather_code': [self.codes[(n - first) % 12] for n in range(48)], 'is_day': [int(n - first < 5) for n in range(48)]},
            'daily': {'time': [int(midnight), int(midnight + 86400)], 'temperature_2m_max': [14.6, 15.0], 'temperature_2m_min': [3.4, 4.0], 'precipitation_probability_max': [40, 10]}}
    def answer(self, h): h.send(200, self.said())
def said(text='', finish=None, **more): return {'id': 'x', 'object': 'chat.completion.chunk', 'model': 'hidden-model', 'choices': [{'index': 0, 'delta': {**({'content': text} if text else {}), **more}, 'finish_reason': finish}]}
def line(what): return b'data: ' + (what if isinstance(what, bytes) else json.dumps(what).encode()) + b'\n\n'
class Brain(Fake):
    """Answers like llama.cpp, Ollama or LM Studio, without any model. "plan" is what it sends: words, whole pieces, raw bytes, or seconds to wait."""
    key, models = '', ['pretend-model:latest', 'other-model']
    def __init__(self): super().__init__(); self.plan, self.hung_up, self.wants, self.end = ['Hello', ' there', '.'], threading.Event(), [], True
    def answer(self, h):
        if self.key and h.headers.get('Authorization') != 'Bearer ' + self.key: return h.send(401, {'error': {'message': 'Invalid API Key: hidden', 'type': 'authentication_error', 'code': 401}})
        if h.path == '/v1/models': return h.send(200, {'object': 'list', 'data': [{'id': one, 'object': 'model'} for one in self.models]})
        if h.path != '/v1/chat/completions': return h.send(404, {'error': 'hidden'})
        self.wants.append(h.said); self.stream(h, self.plan(h.said) if callable(self.plan) else self.plan)
    def stream(self, h, plan):
        h.send_response(200); h.send_header('Content-Type', 'text/event-stream'); h.end_headers()
        try:
            h.wfile.write(line(said(role='assistant')))
            for one in plan:
                if isinstance(one, (int, float)): self.wait(h, one); continue
                h.wfile.write(one if isinstance(one, bytes) else line(one if isinstance(one, dict) else said(one))); h.wfile.flush()
            if self.end: h.wfile.write(line(said(finish='stop')) + line(b'[DONE]'))
        except OSError: self.hung_up.set()
    def wait(self, h, seconds):
        """Waits, and notices when the other side hangs up, like the real programs do."""
        h.connection.settimeout(seconds)
        try:
            if not h.connection.recv(1): self.hung_up.set(); raise ConnectionError()
        except TimeoutError: h.connection.settimeout(None)
        except OSError as error:
            if 'timed out' in str(error): h.connection.settimeout(None)
            else: raise
