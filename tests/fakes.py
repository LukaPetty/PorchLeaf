"""Stand-ins for Uptime Kuma, Pi-hole and llama-swap, for the tests. They answer like the real ones and can be told to misbehave."""
import http.server, json, threading, time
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
