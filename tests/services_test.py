"""Checks the part that talks to Uptime Kuma, Pi-hole and llama-swap, with stand-ins that also misbehave.
   python3 tests/services_test.py"""
import concurrent.futures, contextlib, io, json, os, socket, sys, threading, time, types, unittest
from unittest import mock
from server_test import Base, Phone, ROOT, leaf
import services as programs
from fakes import Kuma, Hole, Swap

class Blocks(Base):
    def setUp(self):
        self.kuma, self.hole, self.swap = Kuma(), Hole(), Swap()
        for one in (self.kuma, self.hole, self.swap): self.addCleanup(one.stop)
        for name, value in {'ONE_ASK': .8, 'ONE_JOB': 1.6}.items(): p = mock.patch.object(programs, name, value); p.start(); self.addCleanup(p.stop)
        for kind in map(programs.MAKE.get, programs.BLOCKS): p = mock.patch.object(kind, 'FRESH', 0); p.start(); self.addCleanup(p.stop)
        super().setUp(); self.sam = self.owner(); self.alex = self.member(self.sam)
    def start(self):
        super().start(); self.house.programs = {'checks': programs.Checks('Uptime Kuma', self.kuma.where, 'home'), 'adblock': programs.AdBlock('Pi-hole', self.hole.where, self.hole.password), 'gamemode': programs.GameMode('llama-swap', self.swap.where, self.swap.key)}
        for one in self.house.programs.values(): one.say = self.log.append
    def see(self, kind, want=lambda got: got['state'] != 'waiting', phone=None):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            got = (phone or self.alex).ask('/api/services')[1][kind]
            if want(got): return got
            time.sleep(.02)
        self.fail('%s stayed %s' % (kind, got))
    def why(self, kind, words): return self.see(kind, lambda got: words in got.get('why', ''))
    def pause(self, minutes=5, seen='on', phone=None): return (phone or self.sam).ask('/api/adblock', {'minutes': minutes, 'seen': seen})
    def games(self, games=True, seen='ai', phone=None): return (phone or self.sam).ask('/api/gamemode', {'games': games, 'seen': seen})
    def changes(self): return [a for one in (self.hole, self.swap) for a in one.asked if a[0] == 'POST' and a[1] != '/api/auth']

class Who(Blocks):
    def test_strangers_see_nothing_and_members_change_nothing(self):
        stranger = Phone(self.house); self.assertEqual(stranger.ask('/api/services')[0], 401); self.assertEqual([self.pause(phone=stranger)[0], self.games(phone=stranger)[0]], [401, 401])
        self.assertEqual([self.pause(phone=self.alex)[1]['code'], self.games(phone=self.alex)[1]['code']], ['owner', 'owner']); self.assertEqual(self.changes(), []); self.assertEqual(self.see('adblock')['state'], 'on')
    def test_other_websites_change_nothing(self):
        for headers, status in (({'Origin': 'https://evil.example'}, 403), ({'Origin': None}, 403), ({'Sec-Fetch-Site': 'cross-site'}, 403), ({'Content-Type': 'text/plain'}, 415)):
            for path, body in (('/api/adblock', {'minutes': 5, 'seen': 'on'}), ('/api/gamemode', {'games': True, 'seen': 'ai'})): self.assertEqual(self.sam.ask(path, body, headers=headers)[0], status)
        self.assertEqual(self.sam.ask('/api/adblock')[0], 405); self.assertEqual(self.changes(), [])
    def test_only_the_offered_changes(self):
        for body in ({}, {'minutes': 5}, {'minutes': 6, 'seen': 'on'}, {'minutes': True, 'seen': 'on'}, {'minutes': 5.0, 'seen': 'on'}, {'minutes': -5, 'seen': 'on'}, {'minutes': '5', 'seen': 'on'}, {'minutes': 5, 'seen': 'x'}, {'minutes': 5, 'seen': ['on']}, {'minutes': 5, 'seen': 'on', 'address': 'http://evil.example'}): self.assertEqual(self.sam.ask('/api/adblock', body)[0], 400, body)
        for body in ({}, {'games': 1, 'seen': 'ai'}, {'games': 'true', 'seen': 'ai'}, {'games': True, 'seen': 'unknown'}, {'games': True, 'seen': 'ai', 'cmd': 'x'}): self.assertEqual(self.sam.ask('/api/gamemode', body)[0], 400, body)
        self.assertEqual(self.changes(), [])
    def test_nothing_is_set_up(self):
        self.house.programs = {}; self.assertEqual(self.sam.ask('/api/services'), (200, {})); self.assertEqual([self.pause()[1]['code'], self.games()[1]['code']], ['unset', 'unset'])
    def test_the_page_gets_only_the_checked_fields(self):
        for kind in ('checks', 'adblock', 'gamemode'): self.see(kind)
        self.pause(); said = json.dumps(self.sam.ask('/api/services')[1])
        for hidden in ('hidden', 'http', '127.0.0.1', self.hole.password, 'sid', self.swap.key, 'elsewhere', str(self.hole.where[2])): self.assertNotIn(hidden, said)
        self.assertEqual(set(self.see('adblock')), {'state', 'left', 'share', 'age'}); self.assertEqual(set(self.see('gamemode')), {'state', 'loaded', 'held', 'age'}); self.assertEqual(set(self.see('checks')['checks'][0]), {'name', 'is', 'ago'})

class KumaTest(Blocks):
    def states(self): return {c['name']: c['is'] for c in self.see('checks', lambda got: got['state'] == 'read' and len(got['checks']) == len(self.kuma.checks))['checks']}
    def test_every_state(self):
        self.kuma.checks = [('A', 1, 10), ('B', 0, 10), ('C', 2, 10), ('D', 3, 10), ('E', 1, 4000), ('F', 0, 4000), ('G', None, 0)]
        self.assertEqual(self.states(), {'A': 'up', 'B': 'down', 'C': 'pending', 'D': 'care', 'E': 'old', 'F': 'old', 'G': 'never'})
    def test_names_are_only_text(self):
        self.kuma.checks = [('a‮b\x00c\n d', 1, 5), ('x' * 5000, 1, 5), ('', 1, 5), ('<b>hi</b>', 1, 5)]; self.assertEqual([len(n) for n in self.states()], [7, 80, 7, 9])
    def test_a_name_that_is_no_text_or_half_a_letter(self):
        def trick(h):
            if 'heartbeat' in h.path: return False
            h.send(200, b'{"publicGroupList":[{"monitorList":[{"id":0,"name":{"a":1}},{"id":1,"name":"\\ud800x"}]}]}'); return True
        self.kuma.trick = trick; self.assertEqual([c['name'] for c in self.see('checks')['checks']], ['No name', 'x'])
    def test_a_status_that_makes_no_sense(self):
        for status in (7, '1', 1.5, []): self.kuma.checks = [('A', status, 5)]; self.why('checks', 'odd answer')
        self.kuma.checks = [('A', 1, -900)]; self.why('checks', 'odd answer')
    def test_a_computer_that_just_started(self):
        """Its clock for waiting begins near zero then, which must not look like a fresh reading."""
        one = programs.Checks('Uptime Kuma', ('http', '127.0.0.1', 1), 'home'); asked = threading.Event()
        with mock.patch.object(programs, 'time', types.SimpleNamespace(monotonic=lambda: 3.0, time=time.time)), mock.patch.object(programs.Checks, 'FRESH', 30), mock.patch.object(one, 'refresh', asked.set): self.assertEqual(one.look(), {'state': 'waiting'}); self.assertTrue(asked.wait(3))
    def test_a_reading_gets_old(self):
        still = mock.patch.object(programs.Checks, 'FRESH', 1000); still.start(); self.addCleanup(still.stop); self.see('checks'); one = self.house.programs['checks']
        with one.lock: one.read_at -= 40
        got = self.alex.ask('/api/services')[1]['checks']; self.assertEqual((got['age'], got['checks'][0]['ago'] >= 70), (40, True))
        with one.lock: one.read_at -= 60
        with mock.patch.object(one, 'refresh', lambda: None): self.assertEqual(self.alex.ask('/api/services')[1]['checks']['state'], 'waiting')   # never an old "up"
    def test_many_phones_make_few_requests(self):
        with mock.patch.object(programs.Checks, 'FRESH', 30):
            self.see('checks')
            with concurrent.futures.ThreadPoolExecutor(12) as pool: list(pool.map(lambda _: self.alex.ask('/api/services'), range(120)))
        self.assertEqual(len(self.kuma.asked), 2)

class Misbehaving(Blocks):
    """The same bad answers from all three."""
    def all(self, trick, words):
        for one in (self.kuma, self.hole, self.swap): one.trick = trick
        for kind in ('checks', 'adblock', 'gamemode'): self.why(kind, words)
    def test_odd_answers(self):
        for body in (b'', b'hello', b'[]', b'null', b'7', b'{"a":', b'[' * 100000, b'\xff\xfe', b'{"heartbeatList":[],"publicGroupList":{},"session":[],"blocking":1}', b'9' * 9000, b'{"session":{"valid":true,"sid":"a\\r\\nX: y"}}'): self.all(lambda h, body=body: h.send(200, body) or True, 'odd answer')
    def test_bad_status(self): self.all(lambda h: h.send(500, {'error': 'hidden'}) or True, 'odd answer'); self.assertNotIn('hidden', ''.join(self.log))
    def test_not_there(self): self.all(lambda h: h.send(404, {}) or True, 'doesn’t have')
    def test_redirects_are_not_followed(self):
        trap = Kuma(); self.addCleanup(trap.stop)
        for status in (301, 302, 303, 307, 308): self.all(lambda h, status=status: h.send(status, b'', Location='http://127.0.0.1:%d%s' % (trap.where[2], h.path)) or True, 'another address')
        self.assertEqual(trap.asked, [])
    def test_huge(self):
        def endless(h):
            h.send_response(200); h.send_header('Content-Type', 'text/event-stream' if 'events' in h.path else 'application/json'); h.end_headers(); sent = 0
            while sent < 50e6: h.wfile.write(b'"' + b'x' * 65536); sent += 65537
            self.fail('it read everything')
        with mock.patch.multiple(programs, ONE_ASK=4, ONE_JOB=6): self.all(endless, 'odd answer')
    def test_slow_and_one_letter_at_a_time(self):
        def silent(h): time.sleep(3); return True
        def drip(h):
            h.wfile.write(b'HTTP/1.0 200 OK\r\nContent-Type: text/event-stream\r\n\r\n')
            for _ in range(60): h.wfile.write(b' '); h.wfile.flush(); time.sleep(.05)
            return True
        def drip_head(h):
            h.wfile.write(b'HTTP/1.0 200 OK\r\nX: ')
            for _ in range(60): h.wfile.write(b'a'); h.wfile.flush(); time.sleep(.05)
            return True
        for trick in (silent, drip, drip_head): self.all(trick, 'too long')
    def test_hangs_up_or_is_not_running(self):
        self.all(lambda h: h.connection.shutdown(socket.SHUT_RDWR) or True, 'doesn’t answer')
        for one in (self.kuma, self.hole, self.swap): one.server.shutdown(); one.server.server_close()
        for one in self.house.programs.values(): one.why = ''
        for kind in ('checks', 'adblock', 'gamemode'): self.why(kind, 'doesn’t answer')
    def test_a_slow_program_holds_nothing_up(self):
        for one in (self.kuma, self.hole, self.swap): one.trick = lambda h: time.sleep(2) or True
        start = time.monotonic()
        for _ in range(10): self.alex.ask('/api/services'); self.assertEqual(self.alex.add('Milk')[0], 200); self.alex.ask('/api/state')
        self.assertLess(time.monotonic() - start, 1); self.assertLessEqual(sum(t.name.startswith('Thread') and 'refresh' in t.name for t in threading.enumerate()), 3)
    def test_no_proxy_from_the_environment(self):
        with mock.patch.dict(os.environ, {'http_proxy': 'http://127.0.0.1:9', 'HTTP_PROXY': 'http://127.0.0.1:9', 'ALL_PROXY': 'http://127.0.0.1:9'}): self.assertEqual(self.see('adblock')['state'], 'on')
    def test_it_comes_back(self):
        self.kuma.trick = lambda h: h.send(500, {}) or True; self.why('checks', 'odd answer'); self.kuma.trick = None; self.see('checks', lambda got: got['state'] == 'read')

class PiHole(Blocks):
    def test_pause_and_resume(self):
        for minutes in (5, 30):
            status, got = self.pause(minutes); self.assertEqual((status, got['state']), (200, 'paused')); self.assertAlmostEqual(got['left'], minutes * 60, delta=2); self.assertFalse(self.hole.on); self.assertAlmostEqual(self.hole.left(), minutes * 60, delta=2)
            self.assertEqual(self.pause(0, 'paused')[1]['state'], 'on'); self.assertEqual((self.hole.on, self.hole.timer), (True, None))
        self.assertEqual(self.hole.made, 1)
    def test_off_for_good_never_becomes_a_timer(self):
        self.hole.on = False; self.assertEqual(self.see('adblock')['state'], 'off')
        for seen in ('on', 'off', 'paused'): self.assertEqual(self.pause(5, seen)[0], 409)
        self.assertEqual((self.hole.on, self.hole.timer, self.changes()), (False, None, [])); self.assertEqual(self.pause(0, 'off')[1]['state'], 'on')
    def test_on_until_a_timer_ends(self):
        self.hole.timer = time.time() + 60; self.assertEqual(self.see('adblock')['state'], 'brief'); self.assertEqual(self.pause(5, 'brief')[0], 409); self.assertEqual(self.changes(), []); self.assertEqual(self.pause(0, 'brief')[1]['state'], 'on'); self.assertIsNone(self.hole.timer)
    def test_two_phones_at_once(self):
        two = self.sign_in('Sam', 'green kettle on tuesday')[0]
        with concurrent.futures.ThreadPoolExecutor(2) as pool: got = list(pool.map(lambda a: self.pause(*a), [(5, 'on', self.sam), (30, 'on', two)]))
        self.assertEqual(sorted(g[0] for g in got), [200, 409]); self.assertEqual([g[1]['now']['state'] for g in got if g[0] == 409], ['paused']); self.assertEqual(len(self.changes()), 1)
    def test_a_wrong_password_is_not_tried_again_and_again(self):
        self.hole.password = 'another'; self.why('adblock', 'password')
        for _ in range(20): self.alex.ask('/api/services'); time.sleep(.01)
        self.assertEqual(self.pause()[0], 502); self.assertEqual(self.hole.asked.count(('POST', '/api/auth')), 1)
    def test_no_room_for_a_sign_in(self):
        self.hole.seats = 0; self.why('adblock', 'no more sign-ins'); time.sleep(.1); self.alex.ask('/api/services'); self.assertEqual(self.hole.asked.count(('POST', '/api/auth')), 1)
        self.hole.seats = 16; self.house.programs['adblock'].wait_until = 0; self.see('adblock', lambda got: got['state'] == 'on')
    def test_a_sign_in_that_ended_is_renewed_once(self):
        self.see('adblock'); self.hole.sids.clear(); self.assertEqual(self.pause()[0], 200); self.assertEqual(self.hole.made, 2)
        self.hole.trick = lambda h: h.path != '/api/auth' and (h.send(401, {}) or True); self.why('adblock', 'password'); made = self.hole.made
        for _ in range(20): self.alex.ask('/api/services'); time.sleep(.01)
        self.assertEqual(self.hole.made, made); self.assertLessEqual(made, 4)   # it doesn't use up every sign-in
    def test_stopping_gives_the_sign_in_back(self): self.see('adblock'); self.assertEqual(len(self.hole.sids), 1); self.stop(); self.stop = None; self.assertEqual(self.hole.sids, set())
    def test_nothing_asked_lately(self): self.hole.total = 0; self.assertNotIn('share', self.see('adblock'))
    def test_numbers_that_make_no_sense(self):
        for share in ('5', -1, 101, True, None, float('nan'), float('inf'), 10 ** 400):
            self.hole.trick = lambda h, share=share: 'summary' in h.path and (h.send(200, {'queries': {'total': 5, 'percent_blocked': share}}) or True); self.why('adblock', 'odd answer')
        self.hole.trick = None; self.see('adblock', lambda got: got['state'] == 'on')
        for timer in ('5', -1, float('nan'), []): self.hole.trick = lambda h, timer=timer: 'blocking' in h.path and (h.send(200, {'blocking': 'disabled', 'timer': timer}) or True); self.why('adblock', 'odd answer')

class Swapping(Blocks):
    def test_games_and_back(self):
        got = self.see('gamemode'); self.assertEqual((got['state'], got['loaded']), ('ai', 1)); self.assertEqual(self.games()[1]['state'], 'games'); self.assertTrue(self.swap.paused); self.assertEqual(self.see('gamemode')['state'], 'games'); self.assertEqual(self.games(False, 'games')[1]['state'], 'ai'); self.assertFalse(self.swap.paused)
    def test_what_is_true_counts_and_not_what_was_asked(self):
        self.swap.trick = lambda h: 'pause' in h.path and (h.send(200, {'paused': True}) or True); self.assertEqual(self.games()[0], 502); self.assertEqual(self.see('gamemode')['state'], 'ai')
    def test_models_that_take_long_to_stop(self):
        def trick(h):
            if 'pause' not in h.path: return False
            self.swap.paused, self.swap.state = True, 'stopping'; time.sleep(3); return True
        self.swap.trick = trick
        with mock.patch.object(programs, 'ONE_JOB', 3): status, got = self.games()
        self.assertEqual((status, got['state'], got['loaded']), (200, 'moving', 1)); self.swap.trick = None; self.swap.state = 'stopped'; self.see('gamemode', lambda got: got['state'] == 'games')
    def test_an_old_view(self): self.swap.paused = True; self.swap.state = 'stopped'; status, got = self.games(); self.assertEqual((status, got['now']['state']), (409, 'games')); self.assertEqual(self.changes(), [])
    def test_a_model_paused_on_its_own(self): self.swap.held = {'hidden-model': True}; self.assertEqual(self.see('gamemode')['held'], 1)
    def test_an_older_version(self): self.swap.old = True; self.why('gamemode', 'version')
    def test_a_wrong_key(self): self.swap.key = 'another'; self.why('gamemode', 'password or key'); self.assertEqual(self.games()[0], 502)

class Settings(Base):
    GOOD = '# mine\n[checks]\naddress = http://127.0.0.1:3001\npage = home\n\n[adblock]\naddress = https://pi.example.net\npassword = a%b#c=d\n\n[gamemode]\naddress = http://[::1]:8080\n'
    def put(self, words, mode=0o600): self.file = self.dir / 'services.ini'; self.file.write_text(words); self.file.chmod(mode); return self.file
    def test_a_good_file(self):
        got = programs.read_settings(self.put(self.GOOD), ROOT); self.assertEqual({k: (v.where, v.secret) for k, v in got.items()}, {'checks': (('http', '127.0.0.1', 3001), 'home'), 'adblock': (('https', 'pi.example.net', 443), 'a%b#c=d'), 'gamemode': (('http', '::1', 8080), '')})
        self.assertEqual(programs.read_settings(self.dir / 'none.ini', ROOT), {}); self.assertEqual(programs.read_settings(self.put(''), ROOT), {})
    def no(self, words=None, path=None, mode=0o600):
        with self.assertRaises(programs.Trouble) as got: programs.read_settings(path or self.put(words, mode), ROOT)
        self.assertNotIn('secret', str(got.exception)); return str(got.exception)
    def test_who_can_read_it(self):
        for mode in (0o640, 0o604, 0o660, 0o644): self.assertIn('chmod 600', self.no(self.GOOD, mode=mode))
        self.assertIn('outside', self.no(path=ROOT / 'services.ini')); link = self.dir / 'link.ini'; link.symlink_to(ROOT / 'config.js'); self.assertIn('outside', self.no(path=link)); self.assertIn('could not be read', self.no(path=self.dir))
    def test_bad_lines(self):
        for words in ('secret', '[checks', '[checks]\nsecret', '[checks]\naddress=http://a\naddress=http://b\npage=x', '[secret]\n', '[checks]\naddress = http://127.0.0.1:3001\npage = home\ncommand = secret', '[checks]\naddress = http://127.0.0.1:3001\npage = ../secret', '[checks]\naddress = http://127.0.0.1:3001', '[adblock]\naddress = http://127.0.0.1', '[adblock]\naddress = http://127.0.0.1\npassword = secret word', '[gamemode]\naddress = http://a\nkey = sécret', '[adblock]\naddress = http://a\npassword = ' + 'secret' * 100, '#' * 70000): self.no(words)
        for where in ('', 'secret', 'ftp://secret', 'file:///secret', 'http://', 'http://me:secret@pi', 'http://@pi', 'http://pi/secret', 'http://pi?secret', 'http://pi#secret', 'http://pi:99999', 'http://pi:0', 'http://p i', 'http://pi\\secret', 'javascript:secret', 'unix:/secret'): self.no('[gamemode]\naddress = ' + where)
        self.file.write_bytes(b'\xff\xfe\x00'); self.no(path=self.file)
    def test_the_check_command(self):
        kuma, hole, swap = Kuma(), Hole(), Swap(); out = io.StringIO(); [self.addCleanup(one.stop) for one in (kuma, hole, swap)]
        self.put('[checks]\naddress = http://127.0.0.1:%d\npage = home\n[adblock]\naddress = http://127.0.0.1:%d\npassword = %s\n[gamemode]\naddress = http://127.0.0.1:%d\nkey = wrong-secret\n' % (kuma.where[2], hole.where[2], hole.password, swap.where[2]))
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop: leaf.main(['check', '--services', str(self.file)])
        said = out.getvalue(); self.assertEqual(stop.exception.code, 1); self.assertEqual(said.count('Works'), 2); self.assertIn('[gamemode] Not working', said); self.assertEqual(hole.sids, set()); self.assertEqual([a for a in hole.asked + swap.asked if a[0] == 'POST'], [('POST', '/api/auth')])
        for hidden in ('127.0.0.1', hole.password, 'secret'): self.assertNotIn(hidden, said)
        with self.assertRaises(SystemExit) as stop: leaf.main(['check', '--data', str(self.dir / 'elsewhere' / 'home.db')])
        self.assertIn('services.ini', stop.exception.code); self.assertFalse((self.dir / 'elsewhere').exists())

if __name__ == '__main__': unittest.main()
