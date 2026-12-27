"""Checks the camera page's server part: with a stand-in for Frigate that also misbehaves, and with people who try to see too much.
   python3 tests/cameras_test.py"""
import concurrent.futures, contextlib, datetime, gc, hashlib, http.client, io, json, os, shutil, socket, ssl, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
from server_test import Base, Phone, ROOT, SAM, ALEX, leaf
import cameras, services as programs
from fakes import Frigate, Fake

LINES = {'camera one': 'front_gate, Garden gate', 'camera two': 'veg_patch, Vegetable patch', 'camera three': 'shed_cam, Workshop, back'}
class Watching(Base):
    signed, feed = False, True
    def setUp(self):
        self.box = Frigate(self.signed); self.addCleanup(self.box.stop)
        for where, name, value in ((programs, 'ONE_ASK', .8), (programs, 'ONE_JOB', 1.6), (cameras.Cameras, 'FRESH', 0), (cameras, 'PICTURE_KEPT', 0), (cameras, 'CLIP_WAIT', 2)): p = mock.patch.object(where, name, value); p.start(); self.addCleanup(p.stop)
        # The test's day began ten hours ago, whatever the time is now.
        p = mock.patch.object(cameras.Cameras, 'midnight', lambda one: time.time() - 36000); p.start(); self.addCleanup(p.stop)
        super().setUp(); self.sam = self.owner(); self.alex = self.member(self.sam)
    def restart(self): super().restart(); self.sam.house = self.alex.house = self.house
    def values(self): return {**LINES, **({'user': self.box.user, 'password': self.box.password} if self.signed else {})}
    def start(self):
        super().start(); self.one = cameras.Cameras('Frigate', self.box.where, self.values()); self.one.say = self.log.append; self.house.programs = {'cameras': self.one}
        if self.feed: self.house.offer(0)
    def see(self, want=lambda got: got['state'] == 'read', phone=None):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            got = (phone or self.alex).ask('/api/cameras')[1]
            if want(got): return got
            time.sleep(.02)
        self.fail('it stayed %s' % got)
    def fresh(self):
        """What is true now, not the reading from a moment ago."""
        self.see(); self.one.renew(time.monotonic() + 3); return self.see()
    def why(self, words): return self.see(lambda got: words in got.get('why', ''))
    def change(self, phone=None, version=None, **what): return (phone or self.sam).ask('/api/cameras/change', {'version': self.see()['version'] if version is None else version, **what})
    def picture(self, camera='one', size='small', phone=None): return (phone or self.alex).ask('/api/cameras/picture?camera=%s&size=%s&t=1' % (camera, size))
    def still(self, which, size='small', phone=None): return (phone or self.alex).ask('/api/cameras/event?id=%s&size=%s' % (which, size))
    def clip(self, which, spec=None, phone=None): return (phone or self.alex).ask('/api/cameras/clip?id=' + which, headers={'Range': spec} if spec else None)
    def list(self, path='/alerts', **headers):
        c = http.client.HTTPConnection('127.0.0.1', self.house.feed.server_port, timeout=5)
        try: c.request('GET', path, headers=headers); r = c.getresponse(); return r.status, json.loads(r.read())
        finally: c.close()

class Seeing(Watching):
    def test_what_the_page_gets(self):
        a = self.box.add('front_gate', 'person', 3600, says='A person in a\nyellow ‮coat\x00 waits.'); b = self.box.add('veg_patch', 'fox', 1800); self.box.add('attic', 'person', 1000); self.box.add('front_gate', 'car', 900); self.box.add('front_gate', 'person', 50000)
        got = self.fresh(); self.assertEqual([(c['id'], c['name'], c['live'], c['private'], c['muted']) for c in got['cameras']], [('one', 'Garden gate', True, False, False), ('two', 'Vegetable patch', True, False, False), ('three', 'Workshop, back', True, False, False)])
        self.assertEqual([(e['id'], e['camera'], e['kind'], e['what'], e['says'], e['clip'], e['going']) for e in got['events']], [(a, 'one', 'person', 'person', 'A person in a yellow coat waits.', 'yes', False), (b, 'two', 'animal', 'fox', '', 'yes', False)])
        said = json.dumps(got)
        for hidden in ('front_gate', 'veg_patch', 'attic', 'hidden', '127.0.0.1', 'zone', 'score', str(self.box.where[2])): self.assertNotIn(hidden, said)
        self.assertEqual(set(got), {'state', 'clock', 'age', 'version', 'paused', 'feed', 'cameras', 'events', 'more'}); self.assertEqual(set(got['events'][0]), {'id', 'camera', 'kind', 'what', 'min', 'says', 'at', 'going', 'clip'})
    def test_pictures(self):
        which = self.box.add('front_gate', 'person'); self.fresh()
        for size, height in (('small', 360), ('big', 720)):
            self.assertEqual(self.picture(size=size), (200, self.box.picture)); self.assertIn(('GET', '/api/front_gate/latest.jpg?height=%d' % height), self.box.asked)
            for name, value in {'Content-Type': 'image/jpeg', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Cross-Origin-Resource-Policy': 'same-origin'}.items(): self.assertEqual(self.alex.headers[name], value)
            self.assertIsNone(self.alex.headers['X-Hidden'])
        self.assertEqual((self.still(which)[1], self.still(which, 'big')[1]), (self.box.picture, self.box.picture)); self.assertTrue(any('thumbnail.jpg' in a[1] for a in self.box.asked) and any('snapshot.jpg?bbox=0' in a[1] for a in self.box.asked))
        self.box.picture = b'RIFF\x10\x00\x00\x00WEBPVP8 xxxx'; self.assertEqual(self.picture()[0], 200); self.assertEqual(self.alex.headers['Content-Type'], 'image/webp')
    def test_many_phones_make_few_requests(self):
        which = self.box.add('front_gate', 'person'); self.fresh()
        with mock.patch.object(cameras, 'PICTURE_KEPT', 30), concurrent.futures.ThreadPoolExecutor(12) as pool:
            self.assertEqual({r[0] for r in pool.map(lambda n: (self.picture, self.still, self.clip)[n % 3](*([] if n % 3 == 0 else [which])), range(36))} - {429}, {200})
        for path in ('latest.jpg', 'thumbnail.jpg', 'clip.mp4'): self.assertEqual(sum(path in a[1] for a in self.box.asked), 1, path)
    def test_a_camera_that_is_gone(self):
        self.fresh(); self.assertEqual(self.picture()[0], 200); self.box.fps['front_gate'] = 0; self.assertEqual(self.picture()[0], 404)   # Frigate sends an older picture and only says so in a header
        got = self.fresh(); self.assertEqual([c['live'] for c in got['cameras']], [False, True, True]); self.assertLess(abs(got['cameras'][0]['since'] / 1000 - time.time()), 10); before = len(self.box.asked); self.assertEqual(self.picture()[0], 404); self.assertFalse(any('latest' in a[1] for a in self.box.asked[before:]))
        self.assertEqual([line for line in self.log if 'picture' in line], [])   # a camera that is off doesn't fill the log
    def test_an_event_that_goes_on(self):
        a, b, c = self.box.add('front_gate', 'person', 5, None), self.box.add('front_gate', 'person', 20, 15), self.box.add('front_gate', 'dog', 3000, clip=False)
        got = {e['id']: (e['clip'], e['going']) for e in self.fresh()['events']}; self.assertEqual(got, {a: ('soon', True), b: ('soon', False), c: ('none', False)}); self.assertEqual([self.clip(x)[0] for x in (a, b, c)], [404] * 3); self.assertFalse(any('clip.mp4' in x[1] for x in self.box.asked)); self.assertEqual(self.still(a)[0], 200)
    def test_a_very_busy_day(self):
        for n in range(320): self.box.add('front_gate', 'person', 30000 - n * 60)
        got = self.fresh(); self.assertEqual((len(got['events']), got['more']), (300, True)); self.assertEqual(got['events'][-1]['id'], self.box.events[-1]['id'])   # the newest ones
    def test_yesterday_stays_out(self): old, new = self.box.add('front_gate', 'person', 36050), self.box.add('front_gate', 'person', 60); self.box.sloppy = True; self.assertEqual([e['id'] for e in self.fresh()['events']], [new]); self.assertEqual(self.clip(old)[0], 404)
    def test_frigate_may_not_repeat_an_older_answer(self): self.box.trick = lambda h: h.headers.get('X-Cache-Bypass') != '1' and (h.send(500, {}) or True); self.fresh(); self.assertEqual(self.picture()[0], 200)
    def test_nothing_is_connected(self):
        self.house.programs = {}; self.assertFalse(self.alex.ask('/api/me')[1]['cameras'])
        for path in ('/api/cameras', '/api/cameras/picture?camera=one&size=small'): self.assertEqual(self.alex.ask(path)[1]['code'], 'unset')
        self.assertEqual(self.sam.ask('/api/cameras/change', {'do': 'pause', 'minutes': 30, 'version': 0})[1]['code'], 'unset')
    def test_it_is_not_one_of_the_blocks(self): self.assertEqual(self.alex.ask('/api/services')[1], {}); self.assertTrue(self.alex.ask('/api/me')[1]['cameras'])

class Days(Base):
    def one(self, **more): return cameras.Cameras('Frigate', ('http', '127.0.0.1', 1), {'camera one': 'a, A', **more})
    def at(self, *when, zone=datetime.timezone.utc):
        real = datetime.datetime(*when, tzinfo=zone)
        class Then(datetime.datetime):
            @classmethod
            def now(cls, tz=None): return real.astimezone(tz)
        return mock.patch.object(cameras.datetime, 'datetime', Then)
    def test_the_day_begins_in_the_right_place(self):
        with self.at(2026, 7, 2, 3, 30): self.assertEqual(datetime.datetime.fromtimestamp(self.one(timezone='America/New_York').midnight(), datetime.timezone.utc).isoformat(), '2026-07-01T04:00:00+00:00'); self.assertEqual(datetime.datetime.fromtimestamp(self.one(timezone='Asia/Tokyo').midnight(), datetime.timezone.utc).isoformat(), '2026-07-01T15:00:00+00:00')
    def test_days_when_the_clock_changes(self):
        with self.at(2026, 11, 1, 20, 0): self.assertEqual(datetime.datetime.fromtimestamp(self.one(timezone='America/New_York').midnight(), datetime.timezone.utc).isoformat(), '2026-11-01T04:00:00+00:00')
        with self.at(2026, 3, 8, 20, 0): self.assertEqual(datetime.datetime.fromtimestamp(self.one(timezone='America/New_York').midnight(), datetime.timezone.utc).isoformat(), '2026-03-08T05:00:00+00:00')
    def test_the_clock_the_page_gets(self):
        at = lambda *when: int(datetime.datetime(*when, tzinfo=datetime.timezone.utc).timestamp())
        for zone, now, want in (('America/New_York', at(2026, 7, 2, 3), [-240]), ('Asia/Kathmandu', at(2026, 7, 2, 3), [345]), ('Europe/Paris', at(2026, 3, 28, 23, 30), [60, (at(2026, 3, 29, 1), 120)]), ('Europe/Paris', at(2026, 3, 29, 12), [60, (at(2026, 3, 29, 1), 120)]), ('America/New_York', at(2026, 11, 1, 5, 59), [-240, (at(2026, 11, 1, 6), -300)])):
            with mock.patch.object(cameras.time, 'time', lambda: now): got = self.one(timezone=zone).clock()
            self.assertEqual([got[0][1], *((start // 1000, ahead) for start, ahead in got[1:])], want, zone); self.assertLess(got[0][0], (now - 6 * 86400) * 1000)
    @unittest.skipUnless(hasattr(time, 'tzset'), 'needs tzset')
    def test_without_a_timezone_it_is_the_computers(self):
        self.addCleanup(time.tzset)
        with mock.patch.dict(os.environ, {'TZ': 'Asia/Tokyo'}): time.tzset(); self.assertEqual([step[1] for step in self.one().clock()], [540]); self.assertEqual(datetime.datetime.fromtimestamp(self.one().midnight(), datetime.timezone.utc).hour, 15)

class Clips(Watching):
    def setUp(self): super().setUp(); self.which = self.box.add('front_gate', 'person'); self.fresh()
    def test_whole_and_in_pieces(self):
        video, n = self.box.video, len(self.box.video); self.assertEqual(self.clip(self.which), (200, video)); self.assertEqual((self.alex.headers['Content-Type'], self.alex.headers['Accept-Ranges'], self.alex.headers['Content-Length'], self.alex.headers['Cache-Control']), ('video/mp4', 'bytes', str(n), 'no-store'))
        for spec, start, stop in (('bytes=0-1', 0, 2), ('bytes=0-', 0, n), ('bytes=100-', 100, n), ('bytes=-50', n - 50, n), ('bytes=5-5', 5, 6), ('bytes=10-99999999', 10, n), ('bytes=-99999999', 0, n), ('bytes = 0 - 1', 0, 2)):
            self.assertEqual(self.clip(self.which, spec), (206, video[start:stop]), spec); self.assertEqual(self.alex.headers['Content-Range'], 'bytes %d-%d/%d' % (start, stop - 1, n))
        self.assertEqual(sum('clip.mp4' in a[1] for a in self.box.asked), 1)   # fetched once
    def test_odd_pieces(self):
        n = len(self.box.video)
        for spec in ('bytes=5-2', 'bytes=-', 'bytes=', 'bytes=a-b', 'bytes=0-1,5-9', 'items=0-1', 'bytes=--1', 'bytes=0x1-', 'bytes=1.5-2', '0-1', 'bytes=١-٢'.encode().decode('latin-1'), 'bytes=' + '9' * 400 + '-'): self.assertEqual(self.clip(self.which, spec)[0], 200, spec); self.assertEqual(self.alex.headers['Content-Length'], str(n))
        for spec in ('bytes=%d-' % n, 'bytes=999999999999999-', 'bytes=-0'): self.assertEqual(self.clip(self.which, spec), (416, b'')); self.assertEqual(self.alex.headers['Content-Range'], 'bytes */%d' % n)
        self.assertEqual(self.house.plays, {})
    def raw(self, *lines):
        host = next(iter(self.house.hosts)); s = socket.create_connection(('127.0.0.1', self.house.server_port)); s.sendall('\r\n'.join(['GET /api/cameras/clip?id=%s HTTP/1.1' % self.which, 'Host: ' + host, 'Cookie: ' + '; '.join(k + '=' + v for k, v in self.alex.jar.items()), *lines, '', '']).encode()); return s
    def test_two_ranges_are_refused(self): s = self.raw('Range: bytes=0-1', 'Range: bytes=5-6'); self.assertIn(b' 400 ', s.recv(100)); s.close(); time.sleep(.1); self.assertEqual(self.house.plays, {})
    def slow_plays(self, n):
        """People who start a clip and then don't take it. The clip is too long for the network's own buffers."""
        self.box.video = self.box.video[:12] + b'x' * 30000000; return [self.raw() for _ in range(n)]
    def waits(self, want):
        end = time.monotonic() + 5
        while time.monotonic() < end and not want(): time.sleep(.03)
        self.assertTrue(want())
    def test_not_too_many_at_once(self):
        held = self.slow_plays(leaf.MAX_PLAYS_EACH); self.waits(lambda: sum(self.house.plays.values()) == leaf.MAX_PLAYS_EACH); self.assertEqual(self.clip(self.which)[0], 429); self.assertEqual(self.clip(self.which, 'bytes=0-1', self.sam)[0], 206); self.assertEqual(self.alex.ask('/api/state')[0], 200)
        for s in held: s.close()
        self.waits(lambda: not self.house.plays); self.assertEqual(self.clip(self.which, 'bytes=0-1')[0], 206)
    def test_someone_who_never_reads_is_cut_off(self):
        with mock.patch.object(leaf.Handler, 'timeout', .4): held = self.slow_plays(2); self.waits(lambda: self.house.plays); self.waits(lambda: not self.house.plays); [s.close() for s in held]
    def test_a_long_clip_may_take_longer_than_a_page(self):
        with mock.patch.object(leaf, 'CONNECTION_LASTS', .3):
            s = self.slow_plays(1)[0]; time.sleep(1.2); got = 0
            while True:
                data = s.recv(1 << 20)
                if not data: break
                got += len(data)
            self.assertGreater(got, 30000000); s.close()
        with mock.patch.object(leaf, 'CLIP_LASTS', .3): s = self.raw(); self.waits(lambda: self.house.plays); self.waits(lambda: not self.house.plays); s.close()   # but not forever
    def stops(self, work):
        """A clip on its way ends when work() has happened."""
        s = self.slow_plays(1)[0]; self.waits(lambda: self.house.plays); s.recv(65536); time.sleep(.6); work(); got = 0
        while True:
            data = s.recv(1 << 20); got += len(data)
            if not data: break
        s.close(); self.assertLess(got, 29000000); self.waits(lambda: not self.house.plays)
    def test_private_stops_a_clip(self): self.stops(lambda: self.assertEqual(self.change(do='private', camera='one', on=True)[0], 200)); self.assertEqual(self.clip(self.which)[0], 404); self.assertEqual(len(self.one.clips.slots), 0)
    def test_removing_someone_stops_their_clip(self): who = self.alex.ask('/api/me')[1]['person']['id']; self.stops(lambda: self.assertEqual(self.sam.ask('/api/person/remove', {'id': who})[0], 200))
    def test_no_file_stays_behind(self):
        gc.collect()
        def held(): return [there for there in (os.readlink('/proc/self/fd/' + n) for n in os.listdir('/proc/self/fd') if os.path.lexists('/proc/self/fd/' + n)) if tempfile.gettempdir() in there and 'deleted' in there]
        with mock.patch.object(cameras, 'CLIP_KEPT', .2): self.clip(self.which); self.assertEqual(len(self.one.clips.slots), 1); self.waits(lambda: not self.one.clips.slots)
        if os.path.isdir('/proc/self/fd'): self.waits(lambda: not held())
    def bad(self, trick, status=502, words='odd answer'): self.box.trick = lambda h: 'clip.mp4' in h.path and (trick(h) or True); got = self.clip(self.which); self.assertEqual(got[0], status, got); self.assertIn(words, got[1]['error']); self.assertNotIn('hidden', json.dumps(got[1])); self.assertEqual((self.house.plays, len([s for s in self.one.clips.slots.values() if s.value])), ({}, 0)); self.one.clips.slots.clear()
    def test_bad_clips(self):
        def endless(h):
            h.send_response(200); h.send_header('Content-Type', 'video/mp4'); h.end_headers(); h.wfile.write(b'\0\0\0\x20ftypiso5'); sent = 0
            while sent < 3e8: h.wfile.write(b'x' * 262144); sent += 262144
            self.fail('it read everything')
        def drip(h):
            h.send_response(200); h.send_header('Content-Type', 'video/mp4'); h.end_headers(); h.wfile.write(b'\0\0\0\x20ftypiso5')
            for _ in range(80): h.wfile.write(b'x'); h.wfile.flush(); time.sleep(.05)
        with mock.patch.object(cameras, 'CLIP_MOST', 20000000), mock.patch.object(cameras, 'CLIP_WAIT', 20): self.bad(endless, words='too big')
        with mock.patch.object(cameras, 'CLIP_WAIT', .8): self.bad(drip, words='too long')
        self.bad(lambda h: h.send(200, b'<script>hidden</script>', 'video/mp4')); self.bad(lambda h: h.send(200, self.box.video, 'text/html')); self.bad(lambda h: h.send(200, b'', 'video/mp4')); self.bad(lambda h: h.send(500, {'message': 'hidden'}))
        self.bad(lambda h: h.send(400, {'message': 'hidden'}), 404, 'doesn’t have'); self.bad(lambda h: h.send(302, b'', Location='http://127.0.0.1:1/hidden'), words='another address')
        def short(h): h.send_response(200); h.send_header('Content-Type', 'video/mp4'); h.send_header('Content-Length', '999999'); h.end_headers(); h.wfile.write(self.box.video)
        self.bad(short)
    def test_a_full_disk(self):
        with mock.patch.object(cameras.Clip, 'add', side_effect=OSError(28, 'full')): self.assertEqual(self.clip(self.which)[0], 502)

class Private(Watching):
    def test_it_hides_everything_at_once(self):
        mine, other = self.box.add('front_gate', 'person'), self.box.add('veg_patch', 'cat'); self.fresh(); self.clip(mine); self.still(mine); self.picture()
        status, got = self.change(do='private', camera='one', on=True); self.assertEqual((status, [c['private'] for c in got['cameras']], [e['id'] for e in got['events']]), (200, [True, False, False], [other]))
        for phone in (self.sam, self.alex): self.assertEqual([self.picture(phone=phone)[0], self.picture(size='big', phone=phone)[0], self.still(mine, phone=phone)[0], self.clip(mine, phone=phone)[0]], [403, 403, 404, 404]); self.assertNotIn(mine, json.dumps(self.see(phone=phone)))
        self.assertEqual([self.picture('two')[0], self.still(other)[0], self.clip(other)[0]], [200] * 3); self.assertEqual(self.still(mine)[1], self.still('1.5-abcdef')[1]); self.assertNotIn('live', self.see()['cameras'][0])
        self.restart(); self.fresh(); self.assertEqual(self.picture()[0], 403)   # also after a restart
    def test_what_happened_then_stays_hidden(self):
        before = self.box.add('front_gate', 'person', 4000); self.change(do='private', camera='one', on=True); start = time.time()
        self.box.add('front_gate', 'person', 0, None); self.ahead = 700; during = self.box.add('front_gate', 'person', 400, 30); self.ahead = 1000
        self.assertEqual(self.change(do='private', camera='one', on=False)[0], 200); self.ahead = 1100; self.box.events[1]['end_time'] = start + 1050; after = self.box.add('front_gate', 'person', 60, 5)
        got = [e['id'] for e in self.fresh()['events']]; self.assertEqual(got, [before, after]); self.assertEqual([self.clip(during)[0], self.still(during)[0], self.still(before)[0]], [404, 404, 200])
        self.change(do='private', camera='two', on=True); self.assertEqual(self.rows('SELECT count(*) FROM hidden'), [(1,)]); self.ahead = 5 * 86400; self.sam = self.sign_in('Sam', SAM)[0]; self.alex = self.sam; self.change(do='private', camera='two', on=False); self.assertEqual(self.rows('SELECT camera FROM hidden'), [('veg_patch',)])
    def test_an_answer_on_its_way(self):
        """The camera becomes private while Frigate is still sending."""
        which = self.box.add('front_gate', 'person'); self.fresh(); version = self.see()['version']
        for ask in (lambda: self.picture(), lambda: self.still(which), lambda: self.clip(which)):
            gone, go = threading.Event(), threading.Event(); self.box.trick = lambda h: ('.jpg' in h.path or '.mp4' in h.path) and (gone.set(), go.wait(3), False)[-1]
            with concurrent.futures.ThreadPoolExecutor(1) as pool: got = pool.submit(ask); self.assertTrue(gone.wait(3)); self.assertEqual(self.change(version=version, do='private', camera='one', on=True)[0], 200); go.set(); self.assertIn(got.result()[0], (403, 404))
            self.box.trick = None; self.assertEqual(self.change(version=version + 1, do='private', camera='one', on=False)[0], 200); version += 2
            with self.house.data.write() as c: c.execute('DELETE FROM hidden')
    def test_someone_removed_while_a_picture_is_on_its_way(self):
        which, who = self.box.add('front_gate', 'person'), self.alex.ask('/api/me')[1]['person']['id']; self.fresh()
        for ask in (lambda: self.picture(), lambda: self.still(which), lambda: self.clip(which)):
            gone, go = threading.Event(), threading.Event(); self.box.trick = lambda h: ('.jpg' in h.path or '.mp4' in h.path) and (gone.set(), go.wait(3), False)[-1]
            with concurrent.futures.ThreadPoolExecutor(1) as pool: got = pool.submit(ask); self.assertTrue(gone.wait(3)); self.sam.ask('/api/person/signout', {'id': who}); go.set(); self.assertEqual(got.result()[0], 401)
            self.box.trick = None; self.assertEqual(self.alex.ask('/api/signin', {'name': 'Alex', 'password': ALEX})[0], 200)
    def test_turned_on_twice(self): self.change(do='private', camera='one', on=True); first = self.rows("SELECT value FROM controls WHERE name='private:front_gate'"); self.ahead = 50; self.change(do='private', camera='one', on=True); self.assertEqual(self.rows("SELECT value FROM controls WHERE name='private:front_gate'"), first)

class Alerts(Watching):
    def test_pause_mute_and_private(self):
        self.assertEqual(self.list(), (200, {'paused_until': 0, 'muted': [], 'privacy': []}))
        for minutes in (30, 60): got = self.change(do='pause', minutes=minutes)[1]; self.assertAlmostEqual(got['paused'] / 1000, time.time() + minutes * 60, delta=3); self.assertAlmostEqual(self.list()[1]['paused_until'], time.time() + minutes * 60, delta=3)
        self.assertEqual(self.change(do='pause', minutes=None)[1]['paused'], -1); self.assertEqual(self.list()[1]['paused_until'], leaf.FOREVER); self.assertGreater(leaf.FOREVER, time.time() * 100)
        self.assertEqual(self.change(do='pause', minutes=0)[1]['paused'], 0); self.assertEqual(self.list()[1]['paused_until'], 0)
        self.change(do='pause', minutes=30); self.ahead = 1801; self.assertEqual((self.see()['paused'], self.list()[1]['paused_until']), (0, 0))
        self.change(do='muted', camera='two', on=True); self.change(do='private', camera='one', on=True); self.assertEqual(self.list()[1], {'paused_until': 0, 'muted': ['veg_patch'], 'privacy': ['front_gate']}); self.assertTrue(self.see()['cameras'][1]['muted'])
        self.restart(); self.assertEqual(self.list()[1], {'paused_until': 0, 'muted': ['veg_patch'], 'privacy': ['front_gate']})
        self.change(do='muted', camera='two', on=False); self.change(do='private', camera='one', on=False); self.assertEqual(self.list()[1], {'paused_until': 0, 'muted': [], 'privacy': []})
    def test_a_private_camera_that_left_the_settings_file(self):
        self.change(do='private', camera='one', on=True); self.one.cameras.pop('one'); self.assertEqual(self.list()[1]['privacy'], ['front_gate']); self.assertNotIn('one', json.dumps([c['id'] for c in self.see()['cameras']]))
    def test_the_page_knows_if_someone_reads_it(self): self.assertEqual(self.see()['feed'], {'asked': None}); self.list(); self.assertEqual(self.see()['feed'], {'asked': 0})
    def test_two_phones(self):
        version = self.see()['version']; self.assertEqual(self.change(version=version, do='muted', camera='one', on=True)[0], 200); status, got = self.change(version=version, do='private', camera='one', on=True)
        self.assertEqual((status, got['code'], got['now']['version'], got['now']['cameras'][0]['muted'], got['now']['cameras'][0]['private']), (409, 'changed', version + 1, True, False)); self.assertEqual(self.list()[1]['privacy'], [])
        with concurrent.futures.ThreadPoolExecutor(6) as pool: got = [r[0] for r in pool.map(lambda n: self.change(version=version + 1, do='pause', minutes=30), range(6))]
        self.assertEqual(sorted(got), [200] + [409] * 5)
    def test_only_the_offered_changes(self):
        v = self.see()['version']
        for body in ({}, {'do': 'pause'}, {'do': 'pause', 'minutes': 31, 'version': v}, {'do': 'pause', 'minutes': True, 'version': v}, {'do': 'pause', 'minutes': 30.0, 'version': v}, {'do': 'pause', 'minutes': 30}, {'do': 'pause', 'minutes': 30, 'version': str(v)}, {'do': 'pause', 'minutes': 30, 'version': v, 'until': 1}, {'do': 'muted', 'camera': 'attic', 'on': True, 'version': v}, {'do': 'muted', 'camera': 'front_gate', 'on': True, 'version': v}, {'do': 'muted', 'camera': ['one'], 'on': True, 'version': v},
            {'do': 'private', 'camera': 'one', 'on': 1, 'version': v}, {'do': ['private'], 'camera': 'one', 'on': True, 'version': v}, {'do': 'version', 'camera': 'one', 'on': True, 'version': v}, {'do': 'private', 'camera': 'one\n', 'on': True, 'version': v}, [], 'x'): self.assertEqual(self.sam.ask('/api/cameras/change', body)[0], 400, body)
        self.assertEqual(self.list()[1], {'paused_until': 0, 'muted': [], 'privacy': []}); self.assertEqual(self.see()['version'], v)
    def test_the_list_gives_an_error_and_never_an_empty_list(self):
        self.change(do='private', camera='one', on=True); path = self.house.data.path
        for harm in (lambda: path.write_bytes(b'broken' * 5000), lambda: path.unlink()): harm(); status, got = self.list(); self.assertEqual((status, set(got)), (503, {'error'}))
    def test_who_may_ask_for_the_list(self):
        port = self.house.feed.server_port; self.assertEqual(self.house.feed.server_address[0], '127.0.0.1')
        for path in ('/', '/alerts/', '/alerts?x', '/api/cameras'): self.assertEqual(self.list(path)[0], 404)
        for headers in ({'Host': 'evil.example'}, {'Host': 'evil.example:%d' % port}, {'Host': '127.0.0.1'}, {'Origin': 'http://127.0.0.1:%d' % port}, {'Sec-Fetch-Site': 'none'}): self.assertEqual(self.list(**headers)[0], 403, headers)
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=5); c.request('POST', '/alerts', b'{}'); self.assertEqual(c.getresponse().status, 501); c.close()
    def test_people_who_hold_the_list_up(self):
        with mock.patch.object(leaf, 'CONNECTION_LASTS', .4), mock.patch.object(leaf.FeedHandler, 'timeout', .3):
            held = [socket.create_connection(('127.0.0.1', self.house.feed.server_port)) for _ in range(30)]; time.sleep(1); self.assertEqual(self.list()[0], 200); [s.close() for s in held]
class NoFeed(Watching):
    feed = False
    def test_without_twoknock(self):
        self.assertIsNone(self.see()['feed']); self.assertEqual([self.change(do='pause', minutes=30)[1]['code'], self.change(do='muted', camera='one', on=True)[1]['code']], ['unset', 'unset']); self.assertEqual(self.change(do='private', camera='one', on=True)[0], 200)

class BreakIn(Watching):
    ROUTES = ('/api/cameras', '/api/cameras/picture?camera=one&size=small', '/api/cameras/event?size=small&id=', '/api/cameras/clip?id=')
    def all(self, phone, which, **more): return [phone.ask(path + (which if path.endswith('id=') else ''), **more)[0] for path in self.ROUTES]
    def test_strangers_and_people_who_were_removed(self):
        which = self.box.add('front_gate', 'person'); self.fresh(); before = len(self.box.asked); stranger = Phone(self.house); self.assertEqual(self.all(stranger, which), [401] * 4); self.assertEqual(stranger.ask('/api/cameras/change', {'do': 'private', 'camera': 'one', 'on': True, 'version': 0})[0], 401)
        self.assertEqual(stranger.ask('/api/me')[1], {'setup': False, 'person': None}); self.assertEqual(self.all(self.alex, which), [200] * 4); who = self.alex.ask('/api/me')[1]['person']['id']; self.sam.ask('/api/person/remove', {'id': who}); asked = len(self.box.asked); self.assertEqual(self.all(self.alex, which), [401] * 4); self.assertEqual(len(self.box.asked), asked); self.assertGreaterEqual(asked, before)
    def test_a_member_changes_nothing(self):
        for body in ({'do': 'private', 'camera': 'one', 'on': True, 'version': 0}, {'do': 'pause', 'minutes': None, 'version': 0}, {}, None): self.assertEqual(self.alex.ask('/api/cameras/change', body, method='POST', raw=b'null' if body is None else None)[1]['code'], 'owner')
        self.assertEqual(self.list()[1], {'paused_until': 0, 'muted': [], 'privacy': []})
    def test_cameras_that_are_not_listed(self):
        hidden = self.box.add('attic', 'person'); self.fresh(); before = len(self.box.asked)
        for which in ('attic', 'front_gate', 'birdseye', '', 'ONE', 'one%00', 'one%0a', '..', '%2e%2e%2fconfig', 'one%2f..%2f..%2fconfig', 'one%3Fx', 'one%26size=big', '%F0%9F%A6%8A', 'o' * 5000): self.assertIn(self.picture(which)[0], (400, 404), which)
        self.assertEqual([self.still(hidden)[0], self.clip(hidden)[0]], [404, 404]); self.assertFalse(any('attic' in a[1] or 'config' in a[1] or 'latest' in a[1] or hidden in a[1] for a in self.box.asked[before:]))
        self.box.trick = lambda h: h.path.startswith('/api/events?') and (h.send(200, self.box.events) or True); self.assertEqual(self.fresh()['events'], [])   # even if Frigate forgets to leave it out
    def test_event_numbers(self):
        real = self.box.add('front_gate', 'person'); old = self.box.add('front_gate', 'person', 40000); self.fresh(); before = len(self.box.asked)
        for which in (old, '1.5-abcdef', real + 'x', real[:-1], '../../config', real + '/../../config', real + '%2f..%2fconfig', real + '%0d%0aX:%20y', real + '?x', '%00', '', "1-a'%20or%201=1", '١-abc'.encode().hex()): self.assertIn(self.still(which)[0], (400, 404), which); self.assertIn(self.clip(which)[0], (400, 404), which)
        self.assertEqual(len([a for a in self.box.asked[before:] if '/api/events/' in a[1]]), 0)
    def test_odd_questions(self):
        self.fresh()
        for path in ('picture', 'picture?', 'picture?camera=one', 'picture?camera=one&size=huge', 'picture?camera=one&size=small&height=9999', 'picture?camera=one&camera=two&size=small', 'picture?camera=one&size=small&' + '&'.join('a%d=1' % n for n in range(50)), 'picture?camera=one;size=small', 'picture?camera[]=one&size=small', 'picture?camera=%FF&size=small', 'clip?', 'clip?id=1-a&download=1'): self.assertEqual(self.alex.ask('/api/cameras/' + path)[0], 400, path)
        for path in ('/api/cameras/', '/api/cameras/picture/', '/api/cameras/../cameras', '/api//cameras', '/API/cameras', '/api/cameras/clip.mp4', '/api/cameras%2fpicture'): self.assertEqual(self.alex.ask(path)[0], 404, path)
        for path in ('/api/cameras', '/api/cameras/picture', '/api/cameras/clip'): self.assertEqual(self.sam.ask(path, {})[0], 405); self.assertEqual(self.sam.ask(path, method='HEAD')[0], 405)
        self.assertEqual(self.sam.ask('/api/cameras/change')[0], 405)
    def test_other_websites_and_names(self):
        which = self.box.add('front_gate', 'person'); self.fresh(); self.assertEqual(self.all(self.alex, which, headers={'Sec-Fetch-Site': 'cross-site'}), [403] * 4); self.assertEqual(self.all(self.alex, which, headers={'Sec-Fetch-Site': 'same-site'}), [403] * 4); self.assertEqual(self.all(self.alex, which, headers={'Host': 'evil.example'}), [421] * 4)
        for headers, status in (({'Origin': 'https://evil.example'}, 403), ({'Origin': None}, 403), ({'Origin': 'null'}, 403), ({'Sec-Fetch-Site': 'cross-site'}, 403), ({'Content-Type': 'text/plain'}, 415), ({'Host': 'evil.example'}, 421)): self.assertEqual(self.sam.ask('/api/cameras/change', {'do': 'private', 'camera': 'one', 'on': True, 'version': 0}, headers=headers)[0], status)
        self.assertEqual(self.list()[1]['privacy'], [])
    def test_the_log_names_nobody(self): which = self.box.add('front_gate', 'person'); self.fresh(); self.still('1.5-abcdef'); self.picture('attic'); self.assertNotRegex(' '.join(self.log), 'attic|abcdef|front_gate')

class Misbehaving(Watching):
    def bad(self, trick, words, status=502):
        """Bad answers to every question: no picture, no events, and the words say why."""
        self.box.trick = lambda h: '/api/login' not in h.path and (trick(h) or True); self.why(words); got = self.see(lambda got: got['state'] != 'read'); self.assertEqual((got['events'], [c['live'] for c in got['cameras']]), ([], [False] * 3)); self.assertNotIn('hidden', json.dumps(got) + ''.join(self.log))
        self.box.trick = None; self.fresh(); self.box.trick = lambda h: 'latest' in h.path and (trick(h) or True); self.assertIn(self.picture()[0], (404, 502)); self.box.trick = None
    def test_odd_answers(self):
        for body in (b'', b'hello', b'[]', b'null', b'7', b'{"a":', b'[' * 100000, b'\xff\xfe', b'<html>hidden</html>', b'{"cameras": []}', b'{"cameras": {"front_gate": 7}}', b'{"cameras": {"front_gate": {"camera_fps": "5"}}}', b'{"cameras": {"front_gate": {"camera_fps": NaN}}}', b'{"cameras": {"front_gate": {"camera_fps": -1}}}'): self.bad(lambda h, body=body: h.send(200, body), 'odd answer')
        self.bad(lambda h: h.send(500, {'error': 'hidden'}), 'odd answer'); self.bad(lambda h: h.send(404, {}), 'doesn’t have')
    def test_odd_events(self):
        which = self.box.add('front_gate', 'person'); good = self.box.events[0]
        for change in ({'id': 7}, {'id': '../../config'}, {'id': '1-' + 'a' * 99}, {'camera': 7}, {'camera': None}, {'label': ['person']}, {'start_time': '5'}, {'start_time': None}, {'start_time': 10 ** 400}, {'start_time': time.time() + 9999}, {'end_time': '7'}, {'end_time': 5}, {'end_time': True}): odd = {**good, **change}; self.box.trick = lambda h: h.path.startswith('/api/events?') and (h.send(200, [odd]) or True); self.why('odd answer'); self.box.trick = None; self.fresh()
        for body in (b'{}', b'[7]', b'[[]]', b'[null]', json.dumps([good] * 400).encode()): self.box.trick = lambda h: h.path.startswith('/api/events?') and (h.send(200, body) or True); self.why('odd answer'); self.box.trick = None; self.fresh()
        for data in (None, 7, [], {'description': 7}, {'description': None}): self.box.events = [{**good, 'data': data}]; self.assertEqual(self.fresh()['events'][0]['says'], '')
        self.box.events = [{**good, 'data': {'description': '<img src=x onerror=alert(1)>' + 'x' * 9000}}]; says = self.fresh()['events'][0]['says']; self.assertEqual(len(says), 300); self.assertTrue(says.startswith('<img'))   # the page only ever shows it as text
    def test_pictures_that_are_none(self):
        self.fresh()
        for body, kind in ((b'<svg onload="hidden()"/>', 'image/jpeg'), (b'<html>', 'image/jpeg'), (b'', 'image/jpeg'), (b'GIF89a', 'image/gif'), (b'RIFFxxxxWAVE', 'image/webp'), (b'\x89PNG\r\n', 'image/png')): self.box.trick = lambda h: 'latest' in h.path and (h.send(200, body, kind) or True); self.assertEqual(self.picture()[0], 502)
        self.box.trick = lambda h: 'latest' in h.path and (h.send(200, self.box.picture, 'text/html') or True); self.assertEqual(self.picture()[0], 200); self.assertEqual(self.alex.headers['Content-Type'], 'image/jpeg')   # what it is counts, not what it is called
        self.box.trick = lambda h: 'latest' in h.path and (h.send(200, b'\xff\xd8\xff' + b'x' * 3000000, 'image/jpeg') or True); self.assertEqual(self.picture()[0], 502)
        def short(h): h.send_response(200); h.send_header('Content-Length', '99999'); h.end_headers(); h.wfile.write(self.box.picture); return True
        self.box.trick = lambda h: 'latest' in h.path and short(h); self.assertEqual(self.picture()[0], 502)
    def test_redirects_are_not_followed(self):
        trap = Frigate(); self.addCleanup(trap.stop)
        for status in (301, 302, 307): self.bad(lambda h: h.send(status, b'', Location='http://127.0.0.1:%d%s' % (trap.where[2], h.path)), 'another address')
        self.assertEqual(trap.asked, [])
    def test_huge(self):
        def endless(h):
            h.send_response(200); h.end_headers(); sent = 0
            while sent < 50e6: h.wfile.write(b'"' + b'x' * 65536); sent += 65537
            self.fail('it read everything')
        with mock.patch.multiple(programs, ONE_ASK=4, ONE_JOB=6): self.bad(endless, 'odd answer')
    def test_slow_or_gone(self):
        def drip(h):
            h.wfile.write(b'HTTP/1.0 200 OK\r\n\r\n')
            for _ in range(60): h.wfile.write(b' '); h.wfile.flush(); time.sleep(.05)
        self.bad(lambda h: time.sleep(3), 'too long'); self.bad(drip, 'too long'); self.bad(lambda h: h.connection.shutdown(socket.SHUT_RDWR), 'doesn’t answer')
    def test_a_slow_frigate_holds_nothing_up(self):
        self.box.trick = lambda h: time.sleep(2) or True; start = time.monotonic()
        for _ in range(10): self.alex.ask('/api/cameras'); self.assertEqual(self.alex.add('Milk')[0], 200)
        self.assertLess(time.monotonic() - start, 1)
    def test_no_proxy(self):
        with mock.patch.dict(os.environ, {'http_proxy': 'http://127.0.0.1:9', 'ALL_PROXY': 'http://127.0.0.1:9'}): self.assertEqual(self.fresh()['state'], 'read')
    def test_the_events_go_when_frigate_goes(self):
        which = self.box.add('front_gate', 'person'); self.fresh(); self.box.trick = lambda h: h.send(500, {}) or True; self.why('odd answer'); self.assertEqual([self.still(which)[0], self.clip(which)[0], self.picture()[0]], [502, 502, 502])

class SignedIn(Watching):
    signed = True
    def test_everything_works_with_an_account(self):
        which = self.box.add('front_gate', 'person'); self.fresh(); self.assertEqual([self.picture()[0], self.still(which)[0], self.clip(which)[0]], [200] * 3); self.assertEqual(self.box.logins, 1); self.assertNotIn(self.box.password, json.dumps(self.see()) + ''.join(self.log))
    def test_a_wrong_password_is_not_tried_again_and_again(self):
        self.one.token = None; self.box.tokens.clear(); self.box.password = 'another'; self.why('password'); before = self.box.logins
        for _ in range(20): self.alex.ask('/api/cameras'); self.picture(); time.sleep(.01)
        self.assertEqual(self.box.logins, before); self.one.wait_until = 0; self.box.password = Frigate.password; self.assertEqual(self.fresh()['state'], 'read')
    def test_too_many_sign_ins(self): self.box.trick = lambda h: h.path == '/api/login' and (h.send(429, {}) or True); self.why('no more sign-ins')
    def test_a_sign_in_that_ended_is_renewed_once(self):
        self.fresh(); self.box.tokens.clear(); before = self.box.logins
        with concurrent.futures.ThreadPoolExecutor(8) as pool: self.assertEqual({r[0] for r in pool.map(lambda n: self.picture(('one', 'two', 'three')[n % 3]), range(9))}, {200})
        self.assertEqual(self.box.logins, before + 1); self.box.trick = lambda h: h.path != '/api/login' and (h.send(401, {}) or True); self.why('password'); made = self.box.logins
        for _ in range(10): self.alex.ask('/api/cameras'); time.sleep(.01)
        self.assertEqual(self.box.logins, made); self.assertLessEqual(made, before + 3)
    def test_odd_sign_ins(self):
        for cookies in ({}, {'Set_Cookie': 'frigate_token='}, {'Set_Cookie': 'frigate_token=a b c'}, {'Set_Cookie': 'x=' + 'a' * 5000 + '.b.c'}): self.one.token = None; self.box.trick = lambda h: h.path == '/api/login' and (h.send(200, b'', **cookies) or True); self.why('odd answer'); self.box.trick = None; self.fresh()
    def test_an_account_that_sees_less(self): self.box.sees = ['front_gate', 'attic']; got = self.fresh(); self.assertEqual([c['live'] for c in got['cameras']], [True, False, False]); self.assertEqual(self.picture('two')[0], 404)

class Certificate(Base):
    """Frigate's own certificate is not vouched for by anyone. Only exactly the right one is accepted, and only when the owner named it."""
    @unittest.skipUnless(shutil.which('openssl'), 'needs openssl')
    def test_the_fingerprint(self):
        box = Frigate(True); self.addCleanup(box.stop); made = [str(self.dir / name) for name in ('key.pem', 'cert.pem')]; subprocess.run(['openssl', 'req', '-new', '-newkey', 'rsa:2048', '-nodes', '-x509', '-subj', '/CN=*', '-keyout', made[0], '-out', made[1]], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.load_cert_chain(made[1], made[0]); box.server.socket = context.wrap_socket(box.server.socket, server_side=True); box.server.handle_error = lambda *a: None
        right = hashlib.sha256(ssl.PEM_cert_to_DER_cert(Path(made[1]).read_text())).hexdigest(); where = ('https', *box.where[1:])
        def why(pin): one = cameras.Cameras('Frigate', where, {**LINES, 'user': box.user, 'password': box.password, 'fingerprint': pin}); one.renew(time.monotonic() + 5); return one.why
        self.assertEqual(why(''), 'certificate'); self.assertEqual(why('0' * 64), 'certificate'); self.assertEqual(box.asked, []); self.assertEqual(why(right), ''); self.assertEqual(why(':'.join(right[i:i + 2] for i in range(0, 64, 2)).upper()), '')
        said = []; programs.check({'cameras': cameras.Cameras('Frigate', where, {**LINES, 'user': box.user, 'password': box.password})}, said.append); self.assertIn(right, ' '.join(said)); self.assertNotIn(box.password, ' '.join(said))

class Settings(Base):
    GOOD = '[cameras]\naddress = http://127.0.0.1:5000\nuser = porchleaf\npassword = a%b#c\ntimezone = Europe/Paris\nfeed = 8099\ncamera one = front_gate, Garden gate\ncamera Two = veg_patch, Beans, peas\n'
    def put(self, words): file = self.dir / 'services.ini'; file.write_text(words); file.chmod(0o600); return file
    def test_a_good_file(self):
        one = programs.read_settings(self.put(self.GOOD), ROOT)['cameras']; self.assertEqual((one.where, one.user, one.password, one.feed, str(one.zone)), (('http', '127.0.0.1', 5000), 'porchleaf', 'a%b#c', 8099, 'Europe/Paris')); self.assertEqual(list(one.cameras.values()), [('one', 'Garden gate', 'front_gate'), ('two', 'Beans, peas', 'veg_patch')])
    def test_bad_lines(self):
        for old, new in (('user = porchleaf\n', ''), ('password = a%b#c\n', ''), ('Europe/Paris', 'secret/Place'), ('Europe/Paris', '../../secret'), ('Europe/Paris', '/etc/passwd'), ('8099', '80'), ('8099', '99999'), ('8099', 'secret'), ('feed', 'secret'), ('front_gate,', 'front gate,'), ('front_gate,', '../secret,'), ('front_gate, Garden gate', 'secret'), ('front_gate, Garden gate', 'front_gate,'), ('veg_patch', 'front_gate'), ('camera one', 'camera'), ('camera one', 'camera a/secret'), ('camera Two', 'camera one'), ('http://127.0.0.1:5000', 'http://me:secret@pi'), ('feed = 8099', 'fingerprint = ' + 'a' * 64), ('feed = 8099', 'fingerprint = secret'), ('camera one', 'secret one')):
            self.assertIn(old, self.GOOD)
            with self.assertRaises(programs.Trouble, msg=new) as got: programs.read_settings(self.put(self.GOOD.replace(old, new)), ROOT)
            self.assertNotIn('secret', str(got.exception))
        for words in ('[cameras]\naddress = http://a\n', '[cameras]\naddress = http://a\n' + ''.join('camera c%d = cam%d, Name\n' % (n, n) for n in range(17))):
            with self.assertRaises(programs.Trouble): programs.read_settings(self.put(words), ROOT)
    def run_check(self, box, **more):
        out = io.StringIO(); self.put('[cameras]\naddress = http://127.0.0.1:%d\nuser = %s\npassword = %s\n' % (box.where[2], box.user, box.password) + ''.join('%s = %s\n' % line for line in {**LINES, **more}.items()))
        with contextlib.redirect_stdout(out):
            try: leaf.main(['check', '--services', str(self.dir / 'services.ini')]); code = 0
            except SystemExit as stop: code = stop.code
        self.assertNotIn(box.password, out.getvalue()); self.assertEqual([a for a in box.asked if a[0] == 'POST'], [('POST', '/api/login')]); return code, out.getvalue()
    def test_the_check_command(self):
        box = Frigate(True); self.addCleanup(box.stop); box.sees = ['front_gate', 'veg_patch', 'shed_cam']; code, said = self.run_check(box); self.assertEqual((code, said.count('\n')), (0, 1)); self.assertIn('3 of 3', said)
        box.asked.clear(); box.sees = None; self.assertIn('can also see', self.run_check(box)[1]); box.asked.clear(); box.role = 'admin'; self.assertIn('can change Frigate', self.run_check(box)[1])
        box.asked.clear(); code, said = self.run_check(box, **{'camera four': 'nowhere, Nowhere'}); self.assertEqual(code, 1); self.assertIn('no camera called: nowhere', said)
        box.asked.clear(); box.trick = lambda h: h.path == '/api/version' and (h.send(200, b'0.17.2-abc', 'text/plain') or True); self.assertIn('0.18', self.run_check(box)[1])
    def test_older_data_keeps_working(self):
        path = self.house.data.path; self.stop(); self.stop = None
        with contextlib.closing(leaf.sqlite3.connect(str(path))) as c: c.executescript('DROP TABLE controls; DROP TABLE hidden;')
        leaf.Data(path, create=False); data = leaf.Data(path)
        with data.read() as c: self.assertEqual(leaf.controls(c)['private'], {}); self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], 1)
    def test_a_real_start_with_the_list(self):
        with contextlib.closing(socket.socket()) as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
        file = self.put('[cameras]\naddress = http://127.0.0.1:9\nfeed = %d\ncamera one = front_gate, Garden gate\n' % port)
        run = subprocess.Popen([sys.executable, '-B', str(ROOT / 'server' / 'porchleaf.py'), '--data', str(self.dir / 'real' / 'home.db'), '--services', str(file), '--port', '0'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            while 'Press Ctrl+C' not in run.stdout.readline(): self.assertIsNone(run.poll())
            c = http.client.HTTPConnection('127.0.0.1', port, timeout=5); c.request('GET', '/alerts'); self.assertEqual(json.loads(c.getresponse().read()), {'paused_until': 0, 'muted': [], 'privacy': []}); c.close()
        finally: run.terminate(); run.wait(10); run.stdout.close()
        self.assertEqual(run.returncode, 0)

if __name__ == '__main__': unittest.main()
