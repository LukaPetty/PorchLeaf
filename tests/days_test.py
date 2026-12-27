"""Checks the links to the internet: calendars and the weather, with stand-ins that also misbehave. Nothing here leaves this computer.
   python3 tests/days_test.py"""
import contextlib, datetime, io, json, os, shutil, socket, ssl, subprocess, threading, time, types, unittest
from unittest import mock
from server_test import Base, Phone, ROOT, leaf
import days, ics, services
from fakes import Shelf, Sky, event, file

SECRET = '/calendar/ical/sam%40home.example/private-0123456789abcdef/basic.ics?token=s3cr3t'
def soon(hours=1): return time.strftime(':%Y%m%dT%H%M%SZ', time.gmtime(time.time() + hours * 3600))
class Days(Base):
    def setUp(self):
        self.shelf, self.sky = Shelf(), Sky()
        for one in (self.shelf, self.sky): self.addCleanup(one.stop)
        for kind, name, value in ((days.Link, 'LASTS', 1.2), (days.Weather, 'LASTS', 1.2), (days.Weather, 'FROM', self.sky.where)): p = mock.patch.object(kind, name, value); p.start(); self.addCleanup(p.stop)
        self.shelf.files[SECRET] = file(event('Dinner with Alex', soon(1), soon(2))); super().setUp(); self.sam = self.owner(); self.alex = self.member(self.sam)
    def calendar(self, *links, **more): return days.Calendar('calendar', None, {**{'calendar c%d' % n: link if ', ' in link else 'Family, ' + link for n, link in enumerate(links or [self.shelf.link(SECRET)])}, **more})
    def weather(self, **more): return days.Weather('Open-Meteo', None, {'latitude': '48.8566', 'longitude': '-2.3522', 'place': 'Anytown', 'unit': 'C', **more})
    def start(self):
        super().start(); self.use(calendar=self.calendar(), weather=self.weather())
    def use(self, **programs):
        self.house.programs = programs
        for one in programs.values(): one.say = self.log.append
    def see(self, kind='calendar', want=lambda got: got['state'] != 'waiting' and not got['looking'], phone=None):
        end = time.monotonic() + 6
        while time.monotonic() < end:
            got = (phone or self.alex).ask('/api/' + kind)[1]
            if want(got): return got
            time.sleep(.02)
        self.fail('%s stayed %s' % (kind, got))
    def later(self, seconds):
        """Lets time pass, for the readings too."""
        self.ahead += seconds
        for one in [self.house.programs.get('weather')] + (self.house.programs['calendar'].links if 'calendar' in self.house.programs else []):
            if one: one.read_at -= seconds; one.failed_at -= seconds
    def why(self, said, kind='calendar'):
        """What the page says when the provider answers like this."""
        self.shelf.files[SECRET] = said if not callable(said) else None; self.shelf.trick = said if callable(said) else None; self.use(calendar=self.calendar()); got = self.see(); self.assertEqual((got['state'], got['events']), ('unknown', [])); return got['calendars'][0]['why']

class Who(Days):
    def test_only_members_see_them(self):
        stranger = Phone(self.house); self.assertEqual([stranger.ask('/api/' + kind)[0] for kind in ('calendar', 'weather')], [401, 401]); self.assertEqual((self.shelf.asked, self.sky.asked), ([], [])); self.assertEqual([self.alex.ask('/api/' + kind, {})[0] for kind in ('calendar', 'weather')], [405, 405])
        self.assertEqual(self.see()['events'][0]['title'], 'Dinner with Alex'); me = self.alex.ask('/api/me')[1]; self.assertEqual((me['calendar'], me['weather'], me['cameras']), (True, True, False)); self.assertEqual(self.alex.ask('/api/services'), (200, {}))
    def test_off_until_it_is_set_up(self):
        self.use(); me = self.alex.ask('/api/me')[1]; self.assertEqual((me['calendar'], me['weather']), (False, False)); self.assertEqual([self.alex.ask('/api/' + kind)[1]['code'] for kind in ('calendar', 'weather')], ['unset', 'unset']); self.assertNotIn('calendar', Phone(self.house).ask('/api/me')[1])
    def test_nothing_is_asked_until_someone_looks(self): self.alex.ask('/api/state'); time.sleep(.2); self.assertEqual((self.shelf.asked, self.sky.asked), ([], [])); self.see(); self.assertEqual((len(self.shelf.asked), self.sky.asked), (1, []))
    def test_many_phones_make_one_request(self):
        for _ in range(30): self.sam.ask('/api/calendar'); self.alex.ask('/api/weather')
        self.see(); self.see('weather'); self.assertEqual((len(self.shelf.asked), len(self.sky.asked)), (1, 1))

class Secret(Days):
    HIDDEN = ('s3cr3t', 'private-0123', 'sam%40', 'basic.ics', '127.0.0.1', 'hidden')
    def test_the_link_is_nowhere(self):
        """Not in what the page gets, not in the log, not in an error and not in a backup."""
        said = [json.dumps(self.see())]
        for wrong in ('rubbish', lambda h: h.send(404, b'hidden words'), lambda h: h.send(302, b'', Location='http://hidden.example/' + SECRET), lambda h: h.send(500, b'hidden words'), lambda h: h.wfile.write(b'hidden\r\n\r\n')): self.why(wrong); said.append(json.dumps(self.alex.ask('/api/calendar')[1]))
        with contextlib.redirect_stdout(io.StringIO()) as out: leaf.backup(self.house.data, str(self.dir / 'b.db')); services.check({'calendar': self.calendar(), 'weather': self.weather()}, print)
        self.assertTrue(self.log); said += [*self.log, out.getvalue(), (self.dir / 'b.db').read_bytes().decode('latin-1')]
        for hidden in self.HIDDEN:
            for one in said[:-1] if hidden == 'hidden' else said: self.assertNotIn(hidden, one)   # a backup has a table with that name
    def test_a_mistake_inside_says_only_its_kind(self):
        with mock.patch.object(ics, 'Reader', side_effect=RuntimeError(SECRET)): self.assertIn('odd answer', self.why('x'))
        self.assertIn('RuntimeError', '\n'.join(self.log)); self.assertNotIn('s3cr3t', '\n'.join(self.log))
    def test_the_page_gets_only_these_fields(self):
        got = self.see(); self.assertEqual(set(got), {'state', 'clock', 'looking', 'events', 'more', 'calendars'}); self.assertEqual(set(got['calendars'][0]), {'name', 'state', 'age', 'unread'}); self.assertEqual(set(got['events'][0]), {'title', 'whole', 'from', 'to', 'first', 'last', 'calendar'})
        got = self.see('weather'); self.assertEqual(set(got), {'looking', 'state', 'age', 'clock', 'place', 'unit', 'now', 'hours', 'high', 'low', 'rain'}); self.assertNotIn('48.', json.dumps(got)); self.assertNotIn('Hidden/Place', json.dumps(got))
    def test_titles_are_only_text(self): self.shelf.files[SECRET] = file(event('<img src=x onerror=alert(1)>', soon(1)), event('a‮b\x07c', soon(2)), event('x' * 900, soon(3)), event('', soon(4), uid='u')); self.assertEqual([one['title'] for one in self.see()['events']], ['<img src=x onerror=alert(1)>', 'a b c', 'x' * 120, 'No title'])

class Provider(Days):
    def test_answers_that_are_no_calendar(self):
        good = file(event('A', soon()))
        for said, want in (('<html>Sign in</html>', 'didn’t send a whole calendar'), (good[:-15], 'whole calendar'), ('', 'whole calendar'), (lambda h: h.send(404, b''), 'replaced or turned off'), (lambda h: h.send(403, b''), 'turned off'), (lambda h: h.send(429, b''), 'no more questions'), (lambda h: h.send(503, b''), 'doesn’t answer'), (lambda h: h.send(204, b''), 'odd answer'), (lambda h: h.send(200, good.encode(), Content_Encoding='gzip'), 'odd answer'),
            (lambda h: h.send(200, good.encode(), Content_Length='99999'), 'whole calendar|odd answer|too long|doesn’t answer'), (lambda h: h.wfile.write(b'rubbish') or True, 'doesn’t answer'), (lambda h: h.connection.close() or True, 'doesn’t answer')): self.assertRegex(self.why(said if not callable(said) else lambda h, said=said: said(h) or True), want)
    def test_too_big_or_too_much_work(self):
        with mock.patch.object(days, 'FILE_MOST', 5000): self.assertIn('too big', self.why(file(event('A' * 6000, soon()))))
        with mock.patch.object(ics, 'ALL_STEPS', 30): self.assertIn('too big', self.why(file(*(event('A%d' % n, soon()) for n in range(9)))))
    def test_slow_and_endless_answers(self):
        def drip(h):
            h.send_response(200); h.end_headers()
            for _ in range(200): h.wfile.write(b'X'); time.sleep(.05)
            return True
        def flood(h):
            h.send_response(200); h.end_headers()
            while True: h.wfile.write(b'X' * 65536)
        for trick, want in ((drip, 'too long'), (flood, 'too big'), (lambda h: time.sleep(3) or True, 'too long')): began = time.monotonic(); self.assertIn(want, self.why(trick)); self.assertLess(time.monotonic() - began, 4)
        self.assertEqual(self.alex.ask('/api/state')[0], 200)
    def test_two_calendars_and_one_is_broken(self):
        self.shelf.files['/b'] = file(event('School fair', soon(3))); self.use(calendar=self.calendar(self.shelf.link('/none'), 'School, ' + self.shelf.link('/b'))); got = self.see(); self.assertEqual((got['state'], [one['title'] for one in got['events']], [one['state'] for one in got['calendars']]), ('read', ['School fair'], ['unknown', 'read'])); self.assertEqual((got['events'][0]['calendar'], got['calendars'][0]['why']), (1, 'The calendar “Family” can’t be opened. The link may have been replaced or turned off.'))
    def test_the_last_answer_stays_for_a_day_and_says_its_age(self):
        self.see(); self.shelf.files.clear(); self.later(700); got = self.see(want=lambda got: 'why' in got['calendars'][0]); self.assertEqual((len(got['events']), got['calendars'][0]['state']), (1, 'read')); self.assertGreaterEqual(got['calendars'][0]['age'], 700)
        self.later(86400); got = self.see(); self.assertEqual((got['events'], got['state']), ([], 'unknown'))
    def test_when_it_asks_again(self):
        self.see(); self.later(500); self.see(); self.assertEqual(len(self.shelf.asked), 1); self.later(120); self.see(want=lambda got: len(self.shelf.asked) == 2 and not got['looking'])
        self.shelf.files.clear(); self.later(700); self.see(want=lambda got: 'why' in got['calendars'][0]); self.assertEqual(len(self.shelf.asked), 3)
        for wait in (60, 120, 240, 480, 960, 1920, 3600, 3600):   # after each failure twice as long
            before = len(self.shelf.asked); self.later(wait - 10); self.see(); time.sleep(.05); self.assertEqual(len(self.shelf.asked), before, wait); self.later(11); self.see(want=lambda got: len(self.shelf.asked) == before + 1 and not got['looking'])
    def test_a_computer_that_slept(self): self.see(); self.ahead += 4000; self.assertGreaterEqual(self.alex.ask('/api/calendar')[1]['calendars'][0]['age'], 4000); self.see(want=lambda got: len(self.shelf.asked) == 2 and not got['looking'] and got['calendars'][0]['age'] < 5)

class Away(Days):
    """Where the server goes, and where not."""
    PUBLIC = ('8.8.8.8', '2001:4860:4860::8888', '64:ff9b::808:808', '::ffff:8.8.8.8')
    HOME = ('127.0.0.1', '10.0.0.1', '192.168.1.1', '172.16.0.1', '169.254.169.254', '100.64.0.1', '0.0.0.0', '224.0.0.1', '255.255.255.255', '240.0.0.1', '::1', '::', 'fe80::1%lo', 'fc00::1', 'fd12::1', 'fec0::1', 'ff02::1', '::ffff:127.0.0.1', '::ffff:192.168.1.1', '64:ff9b::7f00:1', '64:ff9b::a00:1', '2002:7f00:1::', '2002:c0a8:101::1', '::127.0.0.1')
    def test_which_addresses_are_on_the_internet(self): self.assertEqual([a for a in self.PUBLIC if not days.public(a)] + [a for a in self.HOME if days.public(a)], [])
    def pretend(self, names, outside=()):
        """Names and what they lead to. All of it really ends at the stand-in; "outside" says which addresses count as the internet."""
        real, met = socket.socket.connect, []
        def look(host, port, *a, **k): return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, port)) for address in (names[host]() if callable(names[host]) else names[host])]
        def connect(wire, where): met.append(where[0]); return real(wire, self.shelf.where[1:] if where[0] in {a for n in names.values() if not callable(n) for a in n} | {'8.8.8.8', '127.0.0.1', '10.0.0.5'} and where[1] != self.house.server_port else where)
        for p in (mock.patch.object(services.socket, 'getaddrinfo', look), mock.patch.object(socket.socket, 'connect', connect)): p.start(); self.addCleanup(p.stop)
        return met
    def fetch(self, address, hops=3):
        one = days.Link('Family', days.link(address), types.SimpleNamespace(zone=None))
        try: return one.fetch(one.to, time.monotonic() + 5, 10000, hops)[1]
        except services.Failed as error: return error.why
    def plain_tls(self):
        """https without the s, so the test needs no certificate that the world trusts."""
        class Same:
            def wrap_socket(self, wire, **k): wire.do_handshake = lambda: None; return wire
        class Wire(socket.socket):
            def do_handshake(self): pass
        p = mock.patch.object(days.Web, 'trust', lambda one: Same()); p.start(); self.addCleanup(p.stop); p = mock.patch.object(services.socket, 'socket', Wire); p.start(); self.addCleanup(p.stop)
    def test_http_only_at_home(self):
        met = self.pretend({'cal.example': ['8.8.8.8'], 'nas.lan': ['10.0.0.5'], 'both.example': ['8.8.8.8', '10.0.0.5']}); self.shelf.files['/a'] = 'words'
        self.assertEqual(self.fetch('http://cal.example/a'), 'locked'); self.assertEqual(met, []); self.assertEqual(self.fetch('http://nas.lan/a'), b'words'); met.clear(); self.assertEqual(self.fetch('http://both.example/a'), b'words'); self.assertEqual(met, ['10.0.0.5'])
    def test_redirects(self):
        self.plain_tls(); names = {'cal.example': ['8.8.8.8'], 'files.example': ['8.8.8.8'], 'trap.example': ['10.0.0.5'], 'both.example': ['10.0.0.5', '8.8.8.8'], 'nas.lan': ['10.0.0.5'], '127.0.0.1': ['127.0.0.1'], '::ffff:127.0.0.1': ['::ffff:127.0.0.1']}; met = self.pretend(names); self.shelf.files['/there'] = 'words'
        for to, want in (('https://files.example/there', b'words'), ('/there', b'words'), ('there', b'words'), ('//files.example/there#x', b'words'), ('http://files.example/there', 'away'), ('http://nas.lan/there', 'away'), ('https://trap.example/there', 'away'), ('https://127.0.0.1/there', 'away'), ('https://[::ffff:127.0.0.1]/there', 'away'), ('https://user:pass@files.example/there', 'away'), ('ftp://files.example/there', 'away'), ('file:///etc/passwd', 'away'), ('', 'away'), ('https://', 'away'), ('https://[::1/x', 'away'), ('https://files.example:0/there', 'away'), ('https://both.example/there', b'words'), ('/a', 'away')):
            met.clear(); self.shelf.asked.clear(); self.shelf.to['/a'] = to; self.assertEqual(self.fetch('https://cal.example/a'), want, to); self.assertEqual(set(met), {'8.8.8.8'}, to)
        self.assertEqual(len(self.shelf.asked), 4)   # the last one went round and round: once and three more
        self.shelf.to['/a'] = 'https://nas.lan/there'; self.assertEqual(self.fetch('https://nas.lan/a'), b'words'); self.shelf.to['/a'] = 'https://files.example/b'; self.shelf.to['/b'] = 'https://nas.lan/there'; self.assertEqual(self.fetch('https://nas.lan/a'), 'away'); self.assertEqual(self.fetch('https://cal.example/a', hops=0), 'away')
    def test_a_name_that_changes_its_address(self):
        """The first look finds the internet, the next one this home. Only the address that was checked is used."""
        self.plain_tls(); turns = iter((['8.8.8.8'], ['8.8.8.8'], ['10.0.0.5'])); met = self.pretend({'cal.example': lambda: next(turns)}); self.shelf.files['/b'] = 'words'; self.shelf.to['/a'] = 'https://cal.example/b'
        self.assertEqual(self.fetch('https://cal.example/a'), b'words'); self.assertEqual(met, ['8.8.8.8', '8.8.8.8'])
    @unittest.skipUnless(shutil.which('openssl'), 'needs openssl')
    def test_certificates(self):
        made = [str(self.dir / name) for name in ('key.pem', 'cert.pem')]; subprocess.run(['openssl', 'req', '-new', '-newkey', 'rsa:2048', '-nodes', '-x509', '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost', '-keyout', made[0], '-out', made[1], '-days', '2'], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.load_cert_chain(made[1], made[0]); self.shelf.server.socket = context.wrap_socket(self.shelf.server.socket, server_side=True); self.shelf.server.handle_error = lambda *a: None; self.shelf.files['/a'] = 'words'; port = self.shelf.where[2]
        self.assertEqual(self.fetch('https://localhost:%d/a' % port), 'certificate'); self.assertEqual(self.shelf.asked, [])
        with mock.patch.object(days.Web, 'trust', lambda one: ssl.create_default_context(cafile=made[1])): self.assertEqual(self.fetch('webcal://localhost:%d/a' % port), b'words'); self.assertEqual(self.fetch('https://127.0.0.1:%d/a' % port), 'certificate')
    def test_a_handshake_that_never_ends(self):
        quiet = socket.create_server(('127.0.0.1', 0)); self.addCleanup(quiet.close); began = time.monotonic(); one = days.Link('Family', days.link('https://127.0.0.1:%d/a' % quiet.getsockname()[1]), None)
        with self.assertRaises(services.Failed) as got: one.fetch(one.to, time.monotonic() + 1, 1000)
        self.assertEqual(got.exception.why, 'slow'); self.assertLess(time.monotonic() - began, 2.5)
    def test_a_handshake_one_letter_at_a_time(self):
        slow = socket.create_server(('127.0.0.1', 0)); self.addCleanup(slow.close)
        def drip():
            wire, _ = slow.accept()
            with wire, contextlib.suppress(OSError):
                for letter in b'\x16\x03\x03\x40\x00' + b'\x02' * 60: wire.sendall(bytes([letter])); time.sleep(.1)
        threading.Thread(target=drip, daemon=True).start(); began = time.monotonic(); one = days.Link('Family', days.link('https://127.0.0.1:%d/a' % slow.getsockname()[1]), None)
        with self.assertRaises(services.Failed) as got: one.fetch(one.to, time.monotonic() + 1, 1000)
        self.assertEqual(got.exception.why, 'slow'); self.assertLess(time.monotonic() - began, 2.5)

class WeatherTest(Days):
    def test_what_it_asks_and_shows(self):
        got = self.see('weather'); self.assertEqual(len(self.sky.asked), 1); asked = self.sky.asked[0][1]; self.assertIn('latitude=48.9&longitude=-2.4&', asked); self.assertIn('temperature_unit=celsius', asked); self.assertNotIn('Anytown', asked); self.assertNotIn('48.85', asked)
        self.assertEqual((got['place'], got['unit'], got['now'], got['high'], got['low'], got['rain'], len(got['hours'])), ('Anytown', 'C', {'temp': 12, 'sky': 'part', 'night': False}, 15, 3, 40, 12)); self.assertEqual([one['sky'] for one in got['hours']], ['part', 'part', 'cloudy', 'cloudy', 'rain', 'rain', 'rain', 'cloudy', 'clear', 'clear', 'clear', 'clear']); self.assertEqual([one['night'] for one in got['hours']], [False] * 5 + [True] * 7)
        self.assertLessEqual(got['hours'][0]['at'], time.time() * 1000); self.assertGreater(got['hours'][1]['at'], time.time() * 1000)
    def test_every_sky(self):
        for code in (0, 1, 2, 3, 45, 48, 51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 71, 73, 75, 77, 80, 81, 82, 85, 86, 95, 96, 97, 99): self.assertIn(days.SKIES[code], ('clear', 'part', 'cloudy', 'rain', 'snow', 'storm', 'fog'))
    def test_odd_answers_show_nothing(self):
        def bad(**change):
            said = self.sky.said()
            for path, value in change.items():
                spot = said; *way, last = path.split('__')
                for step in way: spot = spot[step]
                spot[last] = value
            return said
        good = self.sky.said(); hourly = good['hourly']
        for said in (b'<html>', b'[]', b'{"error": true, "reason": "hidden"}', b'null', b'{"a":' * 9000, bad(current__temperature_2m='12'), bad(current__temperature_2m=None), bad(current__temperature_2m=1e9), bad(current__weather_code=4), bad(current__weather_code=True), bad(current__weather_code='2'), bad(current__is_day=None), bad(current__time=time.time() - 9000), bad(current__time=time.time() + 9000), bad(current_units__temperature_2m='°F'), bad(hourly__time=hourly['time'][:9]), bad(hourly__temperature_2m=[]), bad(hourly__temperature_2m={}), bad(hourly__time=[0] * 48), bad(hourly__time=[t + 86400 for t in hourly['time']]), bad(hourly__precipitation_probability=[101] * 48), bad(daily__time=[0, 1]), bad(daily__temperature_2m_max=[1]), bad(hourly={}), bad(hourly__is_day=[2] * 48), bad(hourly__time=[t * 2 for t in hourly['time']]), bad(hourly__time=[t + 3600 * (at > 40) for at, t in enumerate(hourly['time'])])):
            self.use(weather=self.weather()); self.sky.trick = lambda h: h.send(200, said) or True; got = self.see('weather'); self.assertEqual((got['state'], got.get('why')), ('unknown', 'Open-Meteo sent an odd answer.'), str(said)[:300]); self.assertNotIn('now', got)
        for status, want in ((429, 'no more questions'), (500, 'doesn’t answer'), (400, 'odd'), (302, 'doesn’t go')): self.use(weather=self.weather()); self.sky.trick = lambda h: h.send(status, b'hidden', Location='https://elsewhere.example/') or True; self.assertIn(want, self.see('weather')['why'])
    def test_no_chance_of_rain_is_not_the_same_as_none_given(self): said = self.sky.said(); said['daily']['precipitation_probability_max'] = [None, None]; self.sky.trick = lambda h: h.send(200, said) or True; self.assertIsNone(self.see('weather')['rain'])
    def test_old_weather_goes_away(self):
        first = self.see('weather'); self.sky.trick = lambda h: h.send(500, b'') or True; self.later(1900); got = self.see('weather', lambda got: 'why' in got); self.assertEqual(got['state'], 'read'); self.assertGreaterEqual(got['age'], 1900); self.later(1750); got = self.see('weather'); self.assertEqual(got['state'], 'unknown'); self.assertNotIn('hours', got)
    def test_the_hours_move_on(self): first = self.see('weather'); step = first['hours'][1]['at'] / 1000 - time.time() + 1; self.sky.trick = lambda h: h.send(500, b'') or True; self.later(min(step, 3590)); got = self.alex.ask('/api/weather')[1]; self.assertEqual(got['hours'][0]['at'], first['hours'][1]['at']); self.assertEqual(len(got['hours']), 12)
    def test_at_most_twice_an_hour(self):
        for _ in range(12): self.see('weather'); self.later(300)
        self.assertEqual(len(self.sky.asked), 2)
    def test_around_midnight_there(self):
        """The day is the day at the place, whatever the hour is here."""
        for ahead in range(-12 * 3600, 14 * 3600 + 1, 5400): self.sky.ahead = ahead; self.use(weather=self.weather()); got = self.see('weather'); self.assertEqual((got['state'], got['high'], len(got['hours'])), ('read', 15, 12), ahead)

class Settings(Days):
    def put(self, words): path = self.dir / 'services.ini'; path.write_text(words); path.chmod(0o600); return path
    GOOD = '[calendar]\ncalendar one = Family, https://cal.example/a,b%20c.ics?x=1%2B2#x\ncalendar two = School, webcal://p1-calendars.example/published/2/AbC\ntimezone = Asia/Kathmandu\n[weather]\nlatitude = -33.8688\nlongitude = 151.2093\nplace = Our town\nunit = f\n'
    def test_reading_the_file(self):
        got = services.read_settings(self.put(self.GOOD), ROOT); self.assertEqual([(one.shown_name, one.to) for one in got['calendar'].links], [('Family', ('https', 'cal.example', 443, '/a,b%20c.ics?x=1%2B2')), ('School', ('https', 'p1-calendars.example', 443, '/published/2/AbC'))]); self.assertEqual((got['weather'].at, got['weather'].unit, got['weather'].place, str(got['weather'].zone)), ((-33.9, 151.2), 'F', 'Our town', 'Asia/Kathmandu'))
    def test_one_clock_for_the_home(self):
        cams = '[cameras]\naddress = http://127.0.0.1:5000\ncamera one = a, A\n'; both = lambda words: [str(one.zone) for one in services.read_settings(self.put(words), ROOT).values()]
        self.assertEqual(both(self.GOOD + cams), ['Asia/Kathmandu'] * 3); self.assertEqual(both(self.GOOD.replace('timezone = Asia/Kathmandu\n', '') + cams + 'timezone = Europe/Paris\n'), ['Europe/Paris'] * 3); self.assertEqual(both(self.GOOD.replace('timezone = Asia/Kathmandu\n', '')), ['None', 'None'])
    def test_mistakes_are_named_without_the_link(self):
        for old, new in (('Family, https', 'https'), ('https://cal.example', 'ftp://cal.example'), ('https://cal.example', 'https://sam:s3cr3t@cal.example'), ('https://cal.example/a', 'https:///a'), ('https://cal.example', 'cal.example'), ('/a,b', '/a b'), ('/a,b', '/ä'), ('Family,', ','), ('Family, https://cal.example/a,b%20c.ics?x=1%2B2#x', 'https://cal.example/s3cr3t, Family'), ('calendar one', 'link'), ('Asia/Kathmandu', 'Mars/Base'), ('Asia/Kathmandu', '../x'), ('[weather]', '[weather]\nkey = s3cr3t'), ('-33.8688', '-91'), ('-33.8688', 'north'), ('-33.8688', 'nan'), ('-33.8688', 'inf'), ('151.2093', '181'), ('151.2093', ''), ('Our town', ''), ('unit = f', 'unit = K'), ('unit = f', '')):
            self.assertIn(old, self.GOOD)
            with self.assertRaises(services.Trouble, msg=new) as got: services.read_settings(self.put(self.GOOD.replace(old, new)), ROOT)
            for secret in ('s3cr3t', 'cal.example', '%20c', '33.8'): self.assertNotIn(secret, str(got.exception))
        for words in ('[calendar]\n', '[calendar]\ntimezone = Europe/Paris\n', '[weather]\n', '[calendar]\n' + ''.join('calendar %d = A, https://a.example/%d\n' % (n, n) for n in range(11))):
            with self.assertRaises(services.Trouble): services.read_settings(self.put(words), ROOT)
    def check(self, words):
        self.put(words); out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try: leaf.main(['check', '--data', str(self.dir / 'home.db')]); code = 0
            except SystemExit as error: code = error.code
        return code, out.getvalue()
    def test_the_check_command(self):
        self.shelf.files['/two'] = file(event('A', soon()), event('B', ';TZID=Nowhere' + soon()[:-1])); words = '[calendar]\ncalendar one = Family, %s\ncalendar two = School, %s\n[weather]\nlatitude = 48.8566\nlongitude = 2.3522\nplace = Anytown\nunit = C\n' % (self.shelf.link(SECRET), self.shelf.link('/two'))
        code, said = self.check(words); self.assertEqual(code, 0, said)
        for want in ('[calendar] Works. “Family” has 1 event in the next 9 days.', 'Note: 1 in “School” can’t be read for sure.', '[weather] Works. It is 12°C in Anytown. Open-Meteo was asked about 48.9, 2.4.'): self.assertIn(want, said)
        self.shelf.files.pop('/two'); self.sky.trick = lambda h: h.send(500, b'') or True; code, said = self.check(words); self.assertEqual(code, 1); self.assertIn('[calendar] Works. “Family”', said); self.assertIn('[calendar] Not working. The calendar “School” can’t be opened.', said); self.assertIn('[weather] Not working. Open-Meteo doesn’t answer.', said); self.assertNotIn('s3cr3t', said)
if __name__ == '__main__': unittest.main()
