"""Checks the home server from the outside, like a browser or a stranger would, with invented people and a data file that is thrown away.
   python3 tests/server_test.py"""
import concurrent.futures, contextlib, hashlib, http.client, io, json, os, re, shutil, socket, sqlite3, stat, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True; sys.path.insert(0, str(ROOT / 'server'))
import porchleaf as leaf

REAL_N = leaf.SCRYPT_N
SAM, ALEX = 'green kettle on tuesday', 'three quiet umbrellas'
OP = iter(range(10 ** 15, 10 ** 16))

class Phone:
    """A very small browser: it keeps cookies and says where it comes from."""
    def __init__(self, house, agent='Mozilla/5.0 (iPhone) Safari/604'): self.house, self.jar, self.agent = house, {}, agent
    def ask(self, path, body=None, method=None, headers=None, raw=None):
        c = http.client.HTTPConnection('127.0.0.1', self.house.server_port, timeout=20); host, origin = next(iter(self.house.hosts.items()))
        head = {'Host': host, 'User-Agent': self.agent}
        if self.jar: head['Cookie'] = '; '.join(k + '=' + v for k, v in self.jar.items())
        data = raw if raw is not None else None if body is None else json.dumps(body).encode()
        if data is not None: head.update({'Origin': origin, 'Content-Type': 'application/json'})
        head = {k: v for k, v in {**head, **(headers or {})}.items() if v is not None}
        try:
            c.request(method or ('GET' if data is None else 'POST'), path, data, head); r = c.getresponse(); content = r.read()
            self.headers = r.headers; self.cookies = r.headers.get_all('Set-Cookie') or []
            for line in self.cookies:
                k, v = line.split(';')[0].split('=', 1)
                if v: self.jar[k] = v
                else: self.jar.pop(k, None)
            try: return r.status, json.loads(content)
            except ValueError: return r.status, content
        finally: c.close()
    def change(self, **what): return self.ask('/api/change', {'op': str(next(OP)), **what})
    def add(self, *titles, where='shopping'): return self.change(do='add', part='lists', list=where, rows=[{'title': t, 'quantity': '', 'notes': ''} for t in titles])
    def edit(self, row, where='shopping', **fields): return self.change(do='edit', part='lists', list=where, id=row['id'], version=row['stamp'], fields=fields)
    def items(self, where='shopping'): return self.ask('/api/state')[1]['lists'].get(where, [])

class Base(unittest.TestCase):
    address = ''
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.dir)
        for name, value in {'SCRYPT_N': 1024, 'NOBODY': 'scrypt$1024$8$1$' + '00' * 16 + '$' + '00' * 32}.items(): p = mock.patch.object(leaf, name, value); p.start(); self.addCleanup(p.stop)
        self.log = []; p = mock.patch.object(leaf, 'note', self.log.append); p.start(); self.addCleanup(p.stop)
        self.ahead = 0; p = mock.patch.object(leaf.time, 'time', lambda real=time.time: real() + self.ahead); p.start(); self.addCleanup(p.stop)
        self.start()
    def start(self):
        self.house = leaf.House(leaf.Data(self.dir / 'data' / 'home.db'), 0, self.address); self.tick = 0
        self.house.guesses.clock = lambda: time.monotonic() + self.tick
        thread = threading.Thread(target=self.house.serve_forever, kwargs={'poll_interval': .05}, daemon=True); thread.start(); house = self.house
        def stop(): house.shutdown(); house.server_close(); thread.join()
        self.stop = stop; self.addCleanup(lambda: self.stop and self.stop())
    def restart(self): self.stop(); self.stop = None; leaf.BOOT = os.urandom(6).hex(); self.start()
    def owner(self):
        sam = Phone(self.house); self.assertEqual(sam.ask('/api/setup', {'code': self.house.code, 'name': 'Sam', 'password': SAM})[0], 200); return sam
    def member(self, sam, name='Alex', password=ALEX):
        alex = Phone(self.house, 'Mozilla/5.0 (Linux; Android 15) Chrome/140'); secret = sam.ask('/api/invite', {})[1]['secret']; self.assertEqual(alex.ask('/api/join', {'invite': secret, 'name': name, 'password': password}), (200, {})); return alex
    def sign_in(self, name, password, phone=None): phone = phone or Phone(self.house); return phone, phone.ask('/api/signin', {'name': name, 'password': password})
    def rows(self, sql, *values):
        with contextlib.closing(sqlite3.connect(str(self.house.data.path))) as c: return c.execute(sql, values).fetchall()

class Door(Base):
    def test_setup_needs_the_code_and_works_once(self):
        code, stranger = self.house.code, Phone(self.house); self.assertEqual(stranger.ask('/api/me')[1], {'setup': True, 'person': None})
        self.assertEqual(stranger.ask('/api/setup', {'code': 'AAAA-BBBB-CCCC', 'name': 'Eve', 'password': SAM})[1]['code'], 'code')
        sam = Phone(self.house); self.assertEqual(sam.ask('/api/setup', {'code': '-'.join([code[:4], code[4:8], code[8:]]).lower(), 'name': 'Sam', 'password': SAM})[0], 200); self.assertTrue(sam.ask('/api/me')[1]['person']['owner'])
        self.assertEqual(stranger.ask('/api/setup', {'code': code, 'name': 'Eve', 'password': SAM})[1]['code'], 'ready'); self.restart(); self.assertIsNone(self.house.code)
    def test_two_setups_at_once_make_one_owner(self):
        code = self.house.code
        with concurrent.futures.ThreadPoolExecutor(4) as pool: got = list(pool.map(lambda n: Phone(self.house).ask('/api/setup', {'code': code, 'name': 'Sam%d' % n, 'password': SAM})[0], range(4)))
        self.assertEqual(sorted(got), [200, 409, 409, 409]); self.assertEqual(self.rows('SELECT count(*) FROM people'), [(1,)])
    def test_guessing_the_setup_code_slows_down(self):
        got = [Phone(self.house).ask('/api/setup', {'code': 'WRONG%d' % n, 'name': 'Eve', 'password': SAM})[0] for n in range(7)]; self.assertEqual(got, [403] * 5 + [429] * 2)
    def test_an_invite_works_once(self):
        sam = self.owner(); secret = sam.ask('/api/invite', {})[1]['secret']
        self.assertEqual(Phone(self.house).ask('/api/join', {'invite': secret, 'name': 'sAM ', 'password': ALEX})[1]['code'], 'name')   # a taken name does not use it up
        self.assertEqual(Phone(self.house).ask('/api/join', {'invite': secret, 'name': 'Alex', 'password': 'short'})[0], 400)
        alex = Phone(self.house); self.assertEqual(alex.ask('/api/join', {'invite': secret, 'name': 'Alex', 'password': ALEX})[0], 200); self.assertFalse(alex.ask('/api/me')[1]['person']['owner'])
        self.assertEqual(Phone(self.house).ask('/api/join', {'invite': secret, 'name': 'Eve', 'password': ALEX})[1]['code'], 'invite')
    def test_one_invite_used_by_many_at_once(self):
        secret = self.owner().ask('/api/invite', {})[1]['secret']
        with concurrent.futures.ThreadPoolExecutor(6) as pool: got = list(pool.map(lambda n: Phone(self.house).ask('/api/join', {'invite': secret, 'name': 'P%d' % n, 'password': ALEX})[0], range(6)))
        self.assertEqual(sorted(got), [200] + [403] * 5)
    def test_invites_expire_and_can_be_canceled(self):
        sam = self.owner(); secret = sam.ask('/api/invite', {})[1]['secret']; self.ahead = leaf.DAY + 1; self.assertEqual(Phone(self.house).ask('/api/join', {'invite': secret, 'name': 'Alex', 'password': ALEX})[1]['code'], 'invite'); self.assertEqual(sam.ask('/api/people')[1]['invites'], [])
        secret = sam.ask('/api/invite', {})[1]['secret']; which = sam.ask('/api/people')[1]['invites'][0]['id']; self.assertEqual(sam.ask('/api/invite/cancel', {'id': which})[0], 200); self.assertEqual(Phone(self.house).ask('/api/join', {'invite': secret, 'name': 'Alex', 'password': ALEX})[1]['code'], 'invite')
        for n in range(leaf.MAX_INVITES): self.assertEqual(sam.ask('/api/invite', {})[0], 200)
        self.assertEqual(sam.ask('/api/invite', {})[0], 409)
    def test_wrong_invites_cost_no_password_work(self):
        sam = self.owner(); good = sam.ask('/api/invite', {})[1]['secret']
        with mock.patch.object(leaf, 'hash_password', side_effect=AssertionError):
            self.assertEqual(Phone(self.house).ask('/api/join', {'invite': good, 'name': 'SAM', 'password': ALEX})[1]['code'], 'name')
            for invite in ('x' * 43, '', None, 7, 'é' * 43): self.assertEqual(Phone(self.house).ask('/api/join', {'invite': invite, 'name': 'Eve', 'password': ALEX})[0], 403)
    def test_only_fingerprints_are_kept(self):
        sam = self.owner(); secret = sam.ask('/api/invite', {})[1]['secret']; dump = '\n'.join(map(str, [self.rows('SELECT * FROM ' + t) for t in ('people', 'sessions', 'known', 'invites')]))
        for hidden in (secret, SAM, *sam.jar.values()): self.assertNotIn(hidden, dump)
        self.assertIn(hashlib.sha256(secret.encode()).hexdigest(), dump)
    def test_passwords(self):
        for no in ('short', 'x' * 11, 'a' * 40, 'password1234', '123456789012', 'abcdefghijklm', 'Sam123456789', 'x1y2z' * 41, '', None, 5, 'ab\ud800' + 'cdefghijkl'):
            with self.assertRaises(leaf.Refused, msg=repr(no)): leaf.new_password(no, 'Sam')
        for yes in (SAM, 'ünïcode is fine 1', 'x1y2z' * 40): leaf.new_password(yes, 'Sam')
        one, two = leaf.hash_password(SAM), leaf.hash_password(SAM); self.assertNotEqual(one, two); self.assertTrue(leaf.right_password(SAM, one)); self.assertFalse(leaf.right_password(SAM + ' ', one))
    def test_the_real_password_setting(self):
        self.assertEqual((REAL_N, leaf.SCRYPT_R, leaf.SCRYPT_P), (2 ** 17, 8, 1))
        with mock.patch.object(leaf, 'SCRYPT_N', REAL_N): stored = leaf.hash_password(SAM); self.assertTrue(stored.startswith('scrypt$131072$8$1$')); self.assertTrue(leaf.right_password(SAM, stored)); self.assertFalse(leaf.right_password(ALEX, stored))
    def test_never_more_than_two_password_checks_at_once(self):
        now, most, lock = [0], [0], threading.Lock()
        def slow(*a, **k):
            with lock: now[0] += 1; most[0] = max(most[0], now[0])
            time.sleep(.03)
            with lock: now[0] -= 1
            return b'0' * 32
        with mock.patch.object(leaf.hashlib, 'scrypt', slow), concurrent.futures.ThreadPoolExecutor(12) as pool: list(pool.map(lambda _: leaf.hash_password(SAM), range(24)))
        self.assertEqual(most[0], 2)
        with mock.patch.object(leaf, 'HASH_WAIT', .05), leaf.HASH_SLOTS, leaf.HASH_SLOTS, self.assertRaises(leaf.Refused) as no: leaf.hash_password(SAM)
        self.assertEqual(no.exception.status, 503)

class SignIn(Base):
    def test_in_and_out(self):
        sam = self.owner(); phone, got = self.sign_in(' sam', SAM); self.assertEqual(got[0], 200); self.assertEqual(phone.ask('/api/state')[0], 200)
        old = dict(phone.jar); self.assertEqual(phone.ask('/api/signout', {})[0], 200); phone.jar = old; self.assertEqual(phone.ask('/api/state')[0], 401); self.assertEqual(sam.ask('/api/state')[0], 200)
    def test_unknown_names_look_like_wrong_passwords(self):
        self.owner(); real = leaf.scrypt; used = []
        with mock.patch.object(leaf, 'scrypt', lambda *a: used.append(a[2:]) or real(*a)): a, b, c = self.sign_in('Sam', 'x' * 20)[1], self.sign_in('Nobody', 'x' * 20)[1], self.sign_in('‮bad', 'x' * 20)[1]
        self.assertEqual(a, b); self.assertEqual(a, c); self.assertEqual(a[0], 403); self.assertEqual(used, [used[0]] * 3)
    def test_guessing_slows_down_but_a_known_phone_still_gets_in(self):
        sam = self.owner(); got = [self.sign_in('Sam', 'guess number %d' % n)[1][0] for n in range(8)]; self.assertEqual(got, [403] * 5 + [429] * 3)
        self.assertEqual(self.sign_in('Sam', SAM)[1][0], 429); sam.ask('/api/signout', {}); self.assertEqual(self.sign_in('Sam', SAM, sam)[1][0], 200)
        self.tick = 16; self.assertEqual(self.sign_in('Sam', SAM)[1][0], 200)                       # a new phone only had to wait
        self.assertEqual([self.sign_in('Nobody', 'guess number %d' % n)[1][0] for n in range(6)], [403] * 5 + [429])   # unknown names are slowed the same way
    def test_the_wait_grows_and_never_passes_five_minutes(self):
        g = leaf.Guesses(lambda: now[0]); now, waits = [0], []
        for n in range(14):
            g.take('x')
            try: g.take('x')
            except leaf.Refused: waits.append(g.tries['x'][1] - now[0]); now[0] = g.tries['x'][1]
        self.assertEqual(waits[-1], 300); self.assertEqual(max(waits), 300); now[0] += 3601; g.take('y'); self.assertEqual(list(g.tries), ['y'])
    def test_many_guesses_at_the_same_moment(self):
        self.owner()
        with concurrent.futures.ThreadPoolExecutor(20) as pool: got = list(pool.map(lambda n: self.sign_in('Sam', 'guess number %d' % n)[1][0], range(20)))
        self.assertEqual(got.count(403), 5); self.assertEqual(got.count(429), 15)
    def test_all_strangers_together_are_limited_too(self):
        sam = self.owner(); got = [self.sign_in('name %d' % n, 'x' * 20)[1][0] for n in range(62)]; self.assertEqual(got.count(403), 60); self.assertEqual(self.sign_in('Sam', SAM)[1][0], 429); self.assertEqual(self.sign_in('Sam', SAM, sam)[1][0], 200)
        self.tick = 901; self.assertEqual(self.sign_in('Sam', SAM)[1][0], 200)
    def test_someone_elses_known_phone_is_a_stranger(self):
        alex = self.member(self.owner()); got = [self.sign_in('Sam', 'guess number %d' % n, alex)[1][0] for n in range(6)]; self.assertEqual(got[-1], 429)
    def test_sessions_end_on_the_server(self):
        sam = self.owner(); self.ahead = 29 * leaf.DAY; self.assertEqual(sam.ask('/api/state')[0], 200); self.ahead = 58 * leaf.DAY; self.assertEqual(sam.ask('/api/state')[0], 200); self.ahead = 89 * leaf.DAY; self.assertEqual(sam.ask('/api/state')[0], 401)
        self.ahead = 0; sam = self.sign_in('Sam', SAM)[0]
        for day in (*range(20, 180, 20), 179): self.ahead = day * leaf.DAY; got = sam.ask('/api/state')[0]
        self.assertEqual(got, 200); self.ahead = 181 * leaf.DAY; self.assertEqual(sam.ask('/api/state')[0], 401)
    def test_changing_the_password(self):
        sam = self.owner(); other = self.sign_in('Sam', SAM)[0]; before = dict(sam.jar); new = 'purple ladder by the sea'
        self.assertEqual(sam.ask('/api/password', {'current': 'not my password', 'new': new})[0], 403); self.assertEqual(sam.ask('/api/password', {'current': SAM, 'new': 'short'})[0], 400); self.assertEqual(sam.ask('/api/password', {'current': SAM, 'new': new})[0], 200)
        self.assertEqual(sam.ask('/api/state')[0], 200); self.assertEqual(other.ask('/api/state')[0], 401); stolen = Phone(self.house); stolen.jar = before; self.assertEqual(stolen.ask('/api/state')[0], 401)
        self.assertEqual(self.sign_in('Sam', SAM)[1][0], 403); self.assertEqual(self.sign_in('Sam', new)[1][0], 200)
    def test_guessing_the_current_password_slows_down(self):
        sam = self.owner(); got = [sam.ask('/api/password', {'current': 'guess %d' % n, 'new': ALEX})[0] for n in range(6)]; self.assertEqual(got, [403] * 5 + [429])
    def test_devices(self):
        sam = self.owner(); alex = self.member(sam); second = self.sign_in('Alex', ALEX, Phone(self.house, 'Mozilla/5.0 (Windows NT 10.0) Chrome/140'))[0]
        devices = alex.ask('/api/people')[1]['devices']; self.assertEqual({d['name'] for d in devices}, {'Android, Chrome', 'Windows, Chrome'}); there = next(d for d in devices if not d['here'])
        self.assertEqual(sam.ask('/api/device/signout', {'id': there['id']})[0], 200); self.assertEqual(second.ask('/api/state')[0], 200)   # not Sam's device, so nothing happens
        self.assertEqual(alex.ask('/api/device/signout', {'id': there['id']})[0], 200); self.assertEqual(second.ask('/api/state')[0], 401); self.assertEqual(alex.ask('/api/state')[0], 200)
    def test_removing_and_signing_out_a_person(self):
        sam = self.owner(); alex = self.member(sam); people = sam.ask('/api/people')[1]['people']; who = {p['name']: p['id'] for p in people}
        self.assertEqual(sam.ask('/api/person/signout', {'id': who['Alex']})[0], 200); self.assertEqual(alex.ask('/api/state')[0], 401); alex = self.sign_in('Alex', ALEX, alex)[0]; self.assertEqual(alex.add('Tea')[0], 200)
        self.assertEqual(sam.ask('/api/person/remove', {'id': who['Alex']})[0], 200)
        for got in (alex.ask('/api/state'), alex.add('Jam'), self.sign_in('Alex', ALEX)[1]): self.assertIn(got[0], (401, 403))
        self.assertEqual([i['title'] for i in sam.items()], ['Tea']); self.assertEqual(sam.ask('/api/person/remove', {'id': who['Sam']})[1]['code'], 'last'); self.assertEqual(sam.ask('/api/state')[0], 200)
    def test_a_person_removed_during_sign_in_stays_out(self):
        sam = self.owner(); self.member(sam); who = next(p['id'] for p in sam.ask('/api/people')[1]['people'] if p['name'] == 'Alex'); real = leaf.right_password
        def meanwhile(*a): ok = real(*a); sam.ask('/api/person/remove', {'id': who}); return ok
        with mock.patch.object(leaf, 'right_password', meanwhile): phone, got = self.sign_in('Alex', ALEX)
        self.assertEqual(got[0], 403); self.assertNotIn('porchleaf', phone.jar)

class Lists(Base):
    def setUp(self): super().setUp(); self.sam = self.owner(); self.alex = self.member(self.sam)
    def test_both_see_the_same(self):
        self.sam.add('Milk', 'Rice'); self.alex.add('Jam'); self.assertEqual([i['title'] for i in self.sam.items()], ['Jam', 'Milk', 'Rice']); self.assertEqual(self.sam.items(), self.alex.items())
        now = self.sam.ask('/api/state')[1]; self.assertEqual(self.alex.ask('/api/state?since=%s.%d' % (now['boot'], now['rev']))[1], {'same': True}); self.assertIn('lists', self.alex.ask('/api/state?since=other.%d' % now['rev'])[1])
    def test_doubles_are_named(self): self.sam.add('Milk'); self.assertEqual(self.alex.add('milk', 'Tea', 'tea')[1]['result']['already'], ['milk', 'tea'])
    def test_an_outdated_change_is_refused(self):
        row = self.sam.add('Milk')[1]['result']['added'][0]; self.assertEqual(self.sam.edit(row, notes='Cold')[0], 200); got = self.alex.edit(row, title='Oat milk')
        self.assertEqual((got[0], got[1]['code'], got[1]['state']['lists']['shopping'][0]['notes']), (409, 'changed', 'Cold')); self.assertEqual(self.sam.items()[0]['title'], 'Milk')
        self.assertEqual(self.alex.change(do='remove', part='lists', list='shopping', rows=[{'id': row['id'], 'version': row['stamp']}])[0], 409); self.assertEqual(self.alex.edit(self.alex.items()[0], title='Oat milk')[0], 200)
    def test_many_at_once_and_nothing_is_lost(self):
        row = self.sam.add('Milk')[1]['result']['added'][0]
        with concurrent.futures.ThreadPoolExecutor(12) as pool:
            edits = [pool.submit(p.edit, row, notes='%d' % n) for n, p in enumerate([self.sam, self.alex] * 6)]; adds = [pool.submit(p.add, 'Thing %d' % n) for n, p in enumerate([self.sam, self.alex] * 10)]
        self.assertEqual(sorted(e.result()[0] for e in edits), [200] + [409] * 11); self.assertEqual({a.result()[0] for a in adds}, {200}); self.assertEqual(len(self.sam.items()), 21)
    def test_the_same_change_sent_twice_counts_once(self):
        body = {'op': 'a' * 32, 'do': 'add', 'part': 'reminders', 'rows': [{'title': 'Call Alex', 'at': 1893456000000, 'repeat': ''}]}
        with concurrent.futures.ThreadPoolExecutor(5) as pool: got = list(pool.map(lambda _: self.sam.ask('/api/change', body), range(5)))
        self.assertEqual({g[0] for g in got}, {200}); self.assertEqual(len({json.dumps(g[1]['result']) for g in got}), 1); self.assertEqual(len(self.alex.ask('/api/state')[1]['reminders']), 1)
        self.assertEqual(self.sam.ask('/api/change', {**body, 'rows': [{'title': 'Other', 'at': 1, 'repeat': ''}]})[0], 400); self.assertEqual(self.alex.ask('/api/change', body)[0], 200); self.assertEqual(len(self.alex.ask('/api/state')[1]['reminders']), 2)   # another person's change is another change
    def test_emptying_trash_spares_what_came_later(self):
        a, b, c = self.sam.add('A', 'B', 'C')[1]['result']['added']; seen = self.sam.edit(a, deleted=True)[1]['state']; self.alex.edit(b, deleted=True)
        self.assertEqual(self.sam.change(do='empty', part='lists', list='shopping', boot=seen['boot'], seen=seen['rev'])[0], 200); self.assertEqual([i['title'] for i in self.sam.items()], ['B', 'C']); self.assertEqual(self.sam.change(do='empty', part='lists', list='shopping', boot='older', seen=99)[0], 409)
    def test_what_is_emptied_is_gone_from_the_file(self):
        row = self.sam.add('Erased words')[1]['result']['added'][0]; now = self.sam.edit(row, deleted=True)[1]['state']; self.ahead = 61; self.assertIn(b'Erased words', self.house.data.path.read_bytes())
        self.sam.change(do='empty', part='lists', list='shopping', boot=now['boot'], seen=now['rev']); self.assertNotIn(b'Erased words', self.house.data.path.read_bytes())
    def test_a_refusal_shows_nothing_to_someone_just_removed(self):
        row = self.alex.add('Milk')[1]['result']['added'][0]; self.sam.edit(row, notes='x'); who = next(p['id'] for p in self.sam.ask('/api/people')[1]['people'] if p['name'] == 'Alex'); real = leaf.change
        def meanwhile(c, body):
            try: return real(c, body)
            except leaf.Refused: later.append(1); raise
        later, read = [], self.house.data.read
        def then():
            if later: later.clear(); self.sam.ask('/api/person/remove', {'id': who})
            return read()
        with mock.patch.object(leaf, 'change', meanwhile), mock.patch.object(self.house.data, 'read', then): got = self.alex.edit(row, title='y')
        self.assertEqual(got[0], 401); self.assertNotIn('state', got[1])
    def test_reminders(self):
        row = self.sam.change(do='add', part='reminders', rows=[{'title': 'Trash', 'at': 1893456000000, 'repeat': 'weekly'}])[1]['result']['added'][0]; move = dict(do='edit', part='reminders', id=row['id'], version=row['stamp'], fields={'at': 1894060800000})
        self.assertEqual([self.sam.change(**move)[0], self.alex.change(**move)[0]], [200, 409])   # two people tick it at once: it moves on one week, not two
        now = self.alex.ask('/api/state')[1]['reminders'][0]; self.assertEqual(self.alex.change(do='remove', part='reminders', rows=[{'id': now['id'], 'version': now['stamp']}])[0], 200); self.assertEqual(self.sam.change(**move)[1]['code'], 'gone')
        self.assertEqual(self.alex.change(do='add', part='reminders', rows=[{'title': 'Trash', 'at': now['at'], 'repeat': 'weekly', 'done': True}])[1]['result']['added'][0]['done'], True)
    def test_every_field_is_checked(self):
        row = self.sam.add('Milk')[1]['result']['added'][0]; good = {'title': 'x', 'quantity': '', 'notes': ''}; before = self.sam.ask('/api/state')[1]
        for fields in ({'title': ''}, {'title': ' ﻿ '}, {'title': 'x' * 201}, {'title': '😀' * 101}, {'title': 5}, {'title': None}, {'title': 'a\ud800'}, {'quantity': 'x' * 81}, {'notes': 'x' * 501}, {'done': 1}, {'deleted': 'yes'}, {'version': 5}, {'id': 'x'}, {'list': 'errands'}, {'title=1--': 'x'}, {}, [], None):
            self.assertEqual(self.sam.edit(row, **fields)[0] if isinstance(fields, dict) else self.sam.change(do='edit', part='lists', list='shopping', id=row['id'], version=row['stamp'], fields=fields)[0], 400, fields)
        for what in (dict(do='add', part='lists', list='shopping', rows=[]), dict(do='add', part='lists', list='shopping', rows=[good] * 26), dict(do='add', part='lists', list='shopping', rows=[{**good, 'done': True}]), dict(do='add', part='lists', list='../x', rows=[good]), dict(do='add', part='lists', list='x' * 41, rows=[good]), dict(do='add', part='lists', rows=[good]), dict(do='add', part='people', list='x', rows=[good]), dict(do='add', part=['lists'], list='x', rows=[good]),
            dict(do='drop', part='lists', list='shopping'), dict(do='edit', part='lists', list='shopping', id="' OR 1=1", version=1, fields={'done': True}), dict(do='edit', part='lists', list='shopping', id=row['id'], version=True, fields={'done': True}), dict(do='edit', part='lists', list='shopping', id=row['id'], version='2', fields={'done': True}), dict(do='empty', part='reminders'), dict(do='add', part='lists', list='shopping', rows=[good], extra=1),
            *[dict(do='add', part='reminders', rows=[{'title': 'x', 'at': at, 'repeat': ''}]) for at in (1.5, '5', None, 10 ** 16, True, 1e300)], dict(do='add', part='reminders', rows=[{'title': 'x', 'at': 5, 'repeat': 'monthly'}]), dict(do='add', part='reminders', rows=[{'title': 'x', 'at': 5, 'repeat': []}])): self.assertEqual(self.sam.change(**what)[0], 400, what)
        self.assertEqual(self.sam.ask('/api/state')[1], before); self.assertEqual(self.sam.edit(row, title='😀' * 100, notes='<b>&\'"; DROP TABLE items;--')[0], 200); self.assertEqual(self.sam.edit({**row, 'stamp': self.sam.items()[0]['stamp']}, where='errands', done=True)[1]['code'], 'gone')
    def test_a_half_wrong_add_saves_nothing(self): self.assertEqual(self.sam.change(do='add', part='lists', list='shopping', rows=[{'title': 'ok', 'quantity': '', 'notes': ''}, {'title': '', 'quantity': '', 'notes': ''}])[0], 400); self.assertEqual(self.sam.items(), [])
    def test_full(self):
        for n in range(20): self.sam.add(*['%d-%d' % (n, i) for i in range(25)])
        self.assertEqual(self.sam.add('one more')[1]['code'], 'full'); self.assertEqual(self.sam.add('Post office', where='errands')[0], 200)
        for n in range(48): self.sam.add('x', where='list%d' % n)
        self.assertEqual(self.sam.add('x', where='toomany')[0], 400)
    def test_it_survives_a_restart(self):
        self.sam.add('Milk'); old = self.sam.ask('/api/state')[1]; jar = self.sam.jar; self.restart(); sam = Phone(self.house); sam.jar = jar; now = sam.ask('/api/state?since=%s.%d' % (old['boot'], old['rev']))[1]; self.assertEqual(now['lists'], old['lists'])
    def test_a_failed_save_says_so_and_changes_nothing(self):
        self.sam.add('Milk')
        with mock.patch.object(leaf, 'change', side_effect=sqlite3.OperationalError('disk is full')): got = self.sam.add('Tea')
        self.assertEqual((got[0], got[1]['code']), (503, 'data')); self.assertEqual(len(self.sam.items()), 1); self.assertNotIn('Tea', ' '.join(self.log))

class Walls(Base):
    def test_every_action_without_and_with_too_little_sign_in(self):
        sam = self.owner(); alex = self.member(sam); alone = Phone(self.house); bodies = {'/api/change': {'op': 'a' * 32, 'do': 'add'}, '/api/password': {'current': 'x', 'new': 'y'}, '/api/invite': {}, '/api/signout': {}, '/api/chat/ask': {'op': 'a' * 32, 'chat': None, 'text': 'Hi'}, '/api/chat/again': {'chat': 'abc', 'message': 1}, '/api/chat/stop': {'chat': 'abc'}, '/api/chat/remove': {'chat': 'abc'}, '/api/chat/clear': {}}; public = {'/api/me', '/api/setup', '/api/join', '/api/signin', '/api/signout'}
        for path, (method, _, _) in leaf.ACTIONS.items():
            if path in public: continue
            body = None if method == 'GET' else bodies.get(path, {'id': 'abc'}); self.assertEqual(alone.ask(path, body)[0], 401, path)
            forged = Phone(self.house); forged.jar = {'porchleaf': 'x' * 43}; self.assertEqual(forged.ask(path, body)[0], 401, path)
            if path in ('/api/invite', '/api/invite/cancel', '/api/person/signout', '/api/person/remove'): self.assertEqual(alex.ask(path, body)[1]['code'], 'owner', path)
        self.assertNotIn('invites', alex.ask('/api/people')[1]); self.assertEqual({p['name'] for p in alex.ask('/api/people')[1]['people']}, {'Sam', 'Alex'})
        for path in ('/config.js', '/sample-data.js'): self.assertEqual(alone.ask(path)[0], 401); self.assertEqual(alex.ask(path)[0], 200)
    def test_only_listed_files(self):
        sam = self.owner(); (self.dir / 'data' / 'x').write_text('x')
        for path in ('/server/porchleaf.py', '/.git/config', '/.git/HEAD', '/.gitignore', '/README.md', '/package.json', '/tests/server_test.py', '/app/', '/app', '/app/../config.js', '/../data/home.db', '/%2e%2e/etc/passwd', '/app/%2e%2e/README.md', '/..%2f..%2fetc/passwd', '//etc/passwd', '/app\\..\\README.md', '/home.db', '/app/main.js/', '/app/main.js%00', '/APP/main.js', 'http://127.0.0.1/README.md', '/api', '/api/', '/api/me/', '/api/people/..'): self.assertEqual(sam.ask(path)[0], 404, path)
        used = {'/index.html', '/icon.svg', '/icon-phone.png', *('/' + str(p.relative_to(ROOT)) for folder in ('app', 'style', 'fonts') for p in (ROOT / folder).rglob('*') if p.is_file())}; self.assertEqual({p for p in used if sam.ask(p)[0] != 200}, set())   # nothing the page needs is missing
        self.assertEqual(set(leaf.FILES) - used - {'/', '/config.js', '/sample-data.js'}, set()); self.assertEqual(sam.ask('/app/has-server.js')[1], b'export default true;\n'); self.assertEqual(sam.ask('/app/main.js?x=1')[0], 200)
    def test_other_websites_are_refused(self):
        sam = self.owner()
        for headers in ({'Origin': None}, {'Origin': 'null'}, {'Origin': 'https://evil.example'}, {'Origin': 'http://127.0.0.1'}, {'Origin': 'http://localhost:%d' % self.house.server_port}, {'Sec-Fetch-Site': 'cross-site'}, {'Sec-Fetch-Site': 'same-site'}): self.assertEqual(sam.ask('/api/invite', {}, headers=headers)[0], 403, headers)
        for kind in ('text/plain', 'application/x-www-form-urlencoded', 'multipart/form-data', None, 'application/json; charset=utf-16'): self.assertEqual(sam.ask('/api/invite', {}, headers={'Content-Type': kind})[0], 415, kind)
        for path in ('/', '/api/me', '/api/state'):
            for host in ('evil.example', '127.0.0.1', 'localhost:1', '', None): self.assertIn(sam.ask(path, headers={'Host': host} if host is not None else {'Host': ''})[0], (421,), host)
        self.assertEqual(sam.ask('/api/state', headers={'Sec-Fetch-Site': 'cross-site'})[0], 403); self.assertEqual(sam.ask('/api/invite')[0], 405); self.assertEqual(sam.ask('/api/me', {})[0], 405); self.assertEqual(sam.ask('/', {})[0], 404)
        for method in ('PUT', 'DELETE', 'OPTIONS', 'TRACE'): self.assertEqual(sam.ask('/api/state', method=method)[0], 501)
        sam.ask('/api/state'); self.assertIsNone(sam.headers.get('Access-Control-Allow-Origin'))
    def test_forwarded_headers_change_nothing(self):
        stranger = Phone(self.house); self.owner(); fake = {'X-Forwarded-For': '127.0.0.1', 'X-Forwarded-Host': 'evil.example', 'X-Forwarded-Proto': 'https', 'Tailscale-User-Login': 'sam@example.com', 'Forwarded': 'for=127.0.0.1'}
        self.assertEqual(stranger.ask('/api/state', headers=fake)[0], 401); self.assertEqual([stranger.ask('/api/signin', {'name': 'Sam', 'password': 'guess %d' % n}, headers={**fake, 'X-Forwarded-For': '10.0.0.%d' % n})[0] for n in range(6)][-1], 429)
    def test_strange_bodies(self):
        sam = self.owner()
        for raw in (b'', b'{', b'[]', b'null', b'7', b'"x"', b'\xff\xfe', b'[' * 4000, b'{"op":NaN}', b'{"a":' * 600 + b'1' + b'}' * 600): self.assertEqual(sam.ask('/api/change', raw=raw)[0], 400, raw[:20]); self.assertEqual(sam.ask('/api/invite', raw=raw)[0], 400, raw[:20])
        for raw in (b'[' * 131000, b'9' * 131000): self.assertEqual(sam.ask('/api/change', raw=raw)[0], 400)
        self.assertEqual(sam.ask('/api/invite', raw=b' ' * 5000)[0], 413); self.assertEqual(sam.ask('/api/change', raw=b' ' * 131073)[0], 413); self.assertEqual(sam.ask('/api/me')[0], 200)
    def test_the_headers_on_every_answer(self):
        sam = self.owner()
        for path in ('/', '/app/main.js', '/api/me', '/api/nothing', '/config.js'):
            sam.ask(path); h = sam.headers; self.assertIn("default-src 'none'", h['Content-Security-Policy']); self.assertIn("connect-src 'self';", h['Content-Security-Policy']); self.assertNotIn('unsafe', h['Content-Security-Policy']); self.assertEqual((h['X-Content-Type-Options'], h['X-Frame-Options'], h['Cross-Origin-Resource-Policy']), ('nosniff', 'DENY', 'same-origin')); self.assertEqual(h['Server'], 'PorchLeaf')
            self.assertEqual(h['Cache-Control'], 'no-cache' if path in ('/', '/app/main.js') else 'no-store')
    def test_cookies_on_this_computer(self):
        sam = self.owner(); self.assertEqual(len(sam.cookies), 2)
        for line in sam.cookies: self.assertRegex(line, r'^porchleaf(-known)?=[\w-]{43}; Path=/; HttpOnly; SameSite=Strict; Max-Age=\d+$')
    def talk(self, sent, wait=3):
        with socket.create_connection(('127.0.0.1', self.house.server_port), timeout=wait) as s:
            s.sendall(sent); got = b''
            with contextlib.suppress(OSError):
                while True:
                    more = s.recv(65536)
                    if not more: break
                    got += more
            return got
    def test_broken_requests(self):
        host = b'Host: 127.0.0.1:%d\r\n' % self.house.server_port; post = b'POST /api/signin HTTP/1.1\r\n' + host + b'Origin: http://127.0.0.1:%d\r\nContent-Type: application/json\r\n' % self.house.server_port
        for sent, status in ((b'GET / HTTP/1.1\r\n\r\n', b'421'), (b'GET / HTTP/1.1\r\n' + host * 2 + b'\r\n', b'400'), (b'GET /' + b'a' * 70000 + b' HTTP/1.1\r\n\r\n', b'414'), (b'GET / HTTP/1.1\r\n' + b'A: b\r\n' * 200 + b'\r\n', b'431'),
            (post + b'\r\n', b'411'), (post + b'Content-Length: -1\r\n\r\n', b'411'), (post + b'Content-Length: 5\r\nContent-Length: 5\r\n\r\n{"a"}', b'400'), (post + b'Transfer-Encoding: chunked\r\n\r\n0\r\n\r\n', b'400'), (post + b'Content-Length: 2\r\n\r\n{}GET /api/me HTTP/1.1\r\n' + host + b'\r\n', b'400')):
            got = self.talk(sent); self.assertEqual(got.count(b'HTTP/1.0 '), 1, sent[:60]); self.assertEqual(got.split()[1], status, sent[:60])
        
        for sent in (b'nonsense\r\n\r\n', b'GET / HTTP/9.9\r\n\r\n', b'GET /\r\n\r\n'): self.assertNotIn(b'<', self.talk(sent))
    def test_slow_and_many_connections(self):
        with mock.patch.object(leaf, 'CONNECTION_LASTS', .6):
            with socket.create_connection(('127.0.0.1', self.house.server_port), timeout=5) as s:
                start = time.monotonic(); s.sendall(b'GET / HTTP/1.1\r\n')
                with contextlib.suppress(OSError):
                    while time.monotonic() - start < 4: s.sendall(b'A'); time.sleep(.1)
                self.assertLess(time.monotonic() - start, 3)
        idle = [socket.create_connection(('127.0.0.1', self.house.server_port)) for _ in range(leaf.MAX_CONNECTIONS)]; time.sleep(.5); self.assertEqual(len(self.house.open), leaf.MAX_CONNECTIONS)
        with self.assertRaises((OSError, http.client.HTTPException)): Phone(self.house).ask('/api/me')
        for s in idle: s.close()
        time.sleep(.5); self.assertEqual(Phone(self.house).ask('/api/me')[0], 200); time.sleep(.3); self.assertEqual(len(self.house.open), 0)
    def test_nothing_private_in_the_log(self):
        sam = self.owner(); secret = sam.ask('/api/invite', {})[1]['secret']; self.sign_in('Alexandra', 'my secret words'); sam.ask('/api/state?since=private'); sam.ask('/join/' + secret); sam.ask('/?private'); sam.edit({'id': 'x', 'stamp': 1}, title='private title'); sam.ask('/api/change', {'op': 'x', 'private': 1}); Phone(self.house).ask('/api/state?private')
        log = '\n'.join(self.log); self.assertIn('/api/signin', log)
        for hidden in (secret, 'Alexandra', 'Sam', 'secret', 'private', *sam.jar.values()): self.assertNotIn(hidden, log)
    def test_a_mistake_in_the_server_gives_nothing_away(self):
        sam = self.owner()
        with mock.patch.object(leaf, 'state', side_effect=KeyError('private words')): got = sam.ask('/api/state')
        self.assertEqual(got, (500, {'error': 'Something went wrong on the server.', 'code': 'server'})); self.assertNotIn('private', '\n'.join(self.log)); self.assertIn('KeyError', '\n'.join(self.log))

class OverHttps(Base):
    address = 'https://home.example.net'
    def test_cookies_hosts_and_origins(self):
        sam = self.owner(); self.assertEqual(len(sam.cookies), 2)
        for line in sam.cookies: self.assertRegex(line, r'^__Host-porchleaf(-known)?=[\w-]{43}; Path=/; HttpOnly; SameSite=Strict; Max-Age=\d+; Secure$')
        self.assertEqual(sam.ask('/api/state', headers={'Host': 'home.example.net:443'})[0], 200); self.assertEqual(sam.ask('/api/state', headers={'Host': '127.0.0.1:%d' % self.house.server_port})[0], 421)
        for origin in ('http://home.example.net', 'https://home.example.net:8443', 'https://other.home.example.net'): self.assertEqual(sam.ask('/api/invite', {}, headers={'Origin': origin})[0], 403)
        plain = Phone(self.house); plain.jar = {'porchleaf': next(iter(sam.jar.values()))}; self.assertEqual(plain.ask('/api/state')[0], 401)

class Terminal(Base):
    def run_it(self, *words, answers=()):
        out, answers = io.StringIO(), iter(answers); code = 0
        with contextlib.redirect_stdout(out), mock.patch.object(leaf.getpass, 'getpass', lambda _: next(answers)):
            try: leaf.main(['--data', str(self.house.data.path), *words])
            except SystemExit as stop: code = stop.code
        return code, out.getvalue()
    def test_backup_and_restore(self):
        sam = self.owner(); self.member(sam); sam.add('Milk'); gone = sam.add('Erased words')[1]['result']['added'][0]; now = sam.edit(gone, deleted=True)[1]['state']; sam.change(do='empty', part='lists', list='shopping', boot=now['boot'], seen=now['rev']); target = self.dir / 'copy.db'
        code, words = self.run_it('backup', str(target)); self.assertEqual(code, 0); self.assertIn('keep it private', words); self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600); self.assertNotIn(b'Erased words', target.read_bytes()); self.assertIn('already exists', self.run_it('backup', str(target))[0])
        sam.add('Later'); path = self.house.data.path; self.stop(); self.stop = None; shutil.copyfile(str(target), str(path)); self.start(); self.assertIsNone(self.house.code); old = Phone(self.house); old.jar = sam.jar; self.assertEqual(old.ask('/api/state')[0], 401)   # nobody is signed in by a backup
        phone, got = self.sign_in('Sam', SAM); self.assertEqual(got[0], 200); self.assertEqual([i['title'] for i in phone.items()], ['Milk'])
    def test_a_backup_while_people_change_things(self):
        sam = self.owner(); stop = threading.Event()
        def busy():
            n = 0
            while not stop.is_set(): n += 1; sam.add('Thing %d' % n)
        thread = threading.Thread(target=busy); thread.start()
        try: codes = [self.run_it('backup', str(self.dir / ('b%d.db' % n)))[0] for n in range(5)]
        finally: stop.set(); thread.join()
        self.assertEqual(codes, [0] * 5); leaf.Data(self.dir / 'b4.db', create=False)
    def test_a_forgotten_password(self):
        sam = self.owner(); new = 'yellow boat in winter'; self.assertIn('Sam', self.run_it('reset-password')[0]); self.assertIn('Nothing was changed', self.run_it('reset-password', 'sam', answers=[new, 'other'])[0]); self.assertIn('at least 12', self.run_it('reset-password', 'sam', answers=['short'] * 2)[0]); self.assertEqual(sam.ask('/api/state')[0], 200)
        self.assertEqual(self.run_it('reset-password', 'sam', answers=[new] * 2)[0], 0); self.assertEqual(sam.ask('/api/state')[0], 401); self.assertEqual(self.sign_in('Sam', new)[1][0], 200); self.assertEqual(self.sign_in('Sam', SAM)[1][0], 403)
    def test_places_and_permissions(self):
        path = self.house.data.path; self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600); self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700); path.chmod(0o644); leaf.Data(path); self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        with self.assertRaises(leaf.Trouble): leaf.Data(ROOT / 'home.db')
        self.assertFalse((ROOT / 'home.db').exists()); self.assertIn('outside the project', self.run_it('backup', str(ROOT / 'copy.db'))[0]); missing = self.dir / 'none.db'
        with self.assertRaises(leaf.Trouble): leaf.Data(missing, create=False)
        self.assertFalse(missing.exists())
    def test_damaged_or_foreign_files_are_left_alone(self):
        self.owner(); real = self.house.data.path.read_bytes(); hurt = bytearray(real); hurt[4096:20000] = os.urandom(20000 - 4096); other = self.dir / 'other.db'
        with contextlib.closing(sqlite3.connect(str(other))) as c: c.execute('CREATE TABLE x(y)'); c.commit()
        for content in (b'not a database at all' * 300, bytes(hurt), real[:5000], other.read_bytes()):
            place = self.dir / 'hurt.db'; place.write_bytes(content); place.chmod(0o600)
            with self.assertRaises(leaf.Trouble): leaf.Data(place)
            self.assertEqual(place.read_bytes(), content)
    def test_addresses(self):
        for yes, want in (('https://Home.Example.net/', 'https://home.example.net'), ('https://home.example.net:443', 'https://home.example.net'), ('https://home.example.net:8443', 'https://home.example.net:8443'), ('', '')): self.assertEqual(leaf.clean_address(yes), want)
        for no in ('http://home.example.net', 'home.example.net', 'https://', 'https://a@b.example', 'https://home.example.net/x', 'https://home.example.net?x', 'https://home.example.net:99999', 'https://a b'):
            with self.assertRaises(leaf.Trouble, msg=no): leaf.clean_address(no)
    def test_started_for_real(self):
        with subprocess.Popen([sys.executable, '-B', str(ROOT / 'server' / 'porchleaf.py'), '--port', '0', '--data', str(self.dir / 'new' / 'home.db')], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as run:
            try:
                lines = []
                while not lines or 'Ctrl+C' not in lines[-1]: lines.append(run.stdout.readline())
                said = ''.join(lines); port = int(re.search(r'127\.0\.0\.1:(\d+)', said)[1]); self.assertRegex(said, r'\n    [A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}\n')
                c = http.client.HTTPConnection('127.0.0.1', port, timeout=5); c.request('GET', '/'); self.assertEqual(c.getresponse().status, 200); c.close()
            finally: run.terminate()

if __name__ == '__main__': unittest.main()
