"""The optional link from the home server to Frigate, for the Security page.

The page gets pictures, checked words and event numbers, never Frigate's address, its camera names, its headers or its errors.
It only reads: nothing here changes, deletes or turns off anything in Frigate. A camera that isn't in the settings file is
never asked for, and what Frigate says about one is dropped."""
import collections, contextlib, datetime, hashlib, re, ssl, tempfile, threading, time, zoneinfo
import services
from services import Failed, Service, Trouble, number, part, plain, understood

MAX_CAMERAS, MAX_EVENTS, SAYS = 16, 300, 300
PICTURE_MOST, PICTURE_KEPT, SHELF_MOST = 2097152, 2.5, 25165824      # bytes in one picture, seconds it is shared between phones, bytes of all of them
CLIP_MOST, CLIPS_MOST, CLIP_WAIT, CLIP_KEPT = 157286400, 314572800, 25, 120   # bytes in one clip and in all, seconds to fetch one, seconds it stays after its last use
CLIP_READY = 25                                                     # seconds after an event until Frigate has saved all of it
CLIP_EDGE = 2                                                       # seconds shown before and after an event
HEIGHTS = {'small': 360, 'big': 720}
EVENT = r'[0-9]{1,12}(\.[0-9]{1,9})?-[A-Za-z0-9_-]{1,32}'
KINDS = {'person': 'person', 'package': 'package', **dict.fromkeys(('animal', 'bear', 'bird', 'cat', 'cow', 'coyote', 'deer', 'dog', 'duck', 'elephant', 'fox', 'giraffe', 'goat', 'horse', 'mouse', 'opossum', 'possum', 'rabbit', 'raccoon', 'sheep', 'skunk', 'squirrel', 'turkey', 'zebra'), 'animal')}
Camera = collections.namedtuple('Camera', 'id name frigate')

class Slot:
    def __init__(self): self.lock, self.until, self.used, self.value, self.why, self.size = threading.Lock(), 0, time.monotonic(), None, '', 0
class Shelf:
    """Keeps answers for a moment. However many phones ask for the same thing, it is fetched once and the others wait for that."""
    def __init__(self, most): self.most, self.lock, self.slots = most, threading.Lock(), collections.OrderedDict()
    def get(self, key, make):
        """make() gives (value, its size in bytes, the seconds it may be kept)."""
        with self.lock: slot = self.slots.setdefault(key, Slot()); self.slots.move_to_end(key); slot.used = time.monotonic()
        with slot.lock:
            if time.monotonic() >= slot.until:
                try: slot.value, slot.size, lasts = make(); slot.why = ''
                except Failed as error: slot.value, slot.size, slot.why, lasts = None, 0, error.why, PICTURE_KEPT
                slot.until = time.monotonic() + lasts
            value, why = slot.value, slot.why
        self.tidy(keep=key)
        if why: raise Failed(why)
        return value
    def tidy(self, keep=None, unused=None):
        """Drops what nobody used lately, or the oldest ones when there is too much."""
        with self.lock:
            now, total = time.monotonic(), sum(slot.size for slot in self.slots.values())
            for key, slot in list(self.slots.items()):
                if key == keep or slot.lock.locked() or not (now - slot.used > unused if unused else len(self.slots) > 400 or total > self.most): continue
                del self.slots[key]; total -= slot.size
    def drop(self, camera):
        with self.lock:
            for key in [key for key in self.slots if key[0] == camera]: del self.slots[key]

class Clip:
    """One clip in a temporary file without a name, so nothing of it stays behind, not even after a crash."""
    def __init__(self): self.file, self.size, self.lock = tempfile.TemporaryFile(), 0, threading.Lock()
    def add(self, data): self.file.write(data); self.size += len(data)
    def piece(self, start, size):
        with self.lock: self.file.seek(start); return self.file.read(size)
    def __del__(self): self.file.close()   # the last one who was playing it is done

class Cameras(Service):
    def __init__(self, name, where, values):
        self.user, self.password, self.pin, self.zone, self.feed = values.get('user', ''), values.get('password', ''), re.sub('[: ]', '', values.get('fingerprint', '')).lower(), None, 0
        if bool(self.user) != bool(self.password): raise Trouble('[cameras] needs both user and password, or neither.')
        if len(self.user) > 100 or not self.user.isprintable(): raise Trouble('The user in [cameras] can’t be used.')
        if self.pin and (where[0] != 'https' or not re.fullmatch('[0-9a-f]{64}', self.pin)): raise Trouble('The fingerprint in [cameras] must be the SHA-256 fingerprint of an https certificate, 64 letters and digits.')
        if values.get('timezone'):
            try: self.zone = zoneinfo.ZoneInfo(values['timezone'])
            except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError): raise Trouble('This computer doesn’t know the timezone in [cameras]. It should look like Europe/Paris.') from None
        if values.get('feed'):
            if not re.fullmatch('[0-9]{4,5}', values['feed'], re.ASCII) or not 1024 <= int(values['feed']) <= 65535: raise Trouble('The feed in [cameras] must be a port number from 1024 to 65535.')
            self.feed = int(values['feed'])
        self.cameras = collections.OrderedDict()
        for line, value in values.items():
            if not line.startswith('camera '): continue
            which, (frigate, _, shown) = line[7:].strip(), value.partition(','); frigate, shown = frigate.strip(), plain(shown, 40)
            if not re.fullmatch('[a-z0-9-]{1,40}', which) or not re.fullmatch('[A-Za-z0-9_-]{1,64}', frigate) or not shown: raise Trouble('A camera line in [cameras] must look like: camera one = front_gate, Garden gate')
            if frigate in [one.frigate for one in self.cameras.values()]: raise Trouble('[cameras] lists the same Frigate camera twice.')
            self.cameras[which] = Camera(which, shown, frigate)
        if not 1 <= len(self.cameras) <= MAX_CAMERAS: raise Trouble('[cameras] needs 1 to %d camera lines, like: camera one = front_gate, Garden gate' % MAX_CAMERAS)
        super().__init__(name, where, self.password)
        self.door, self.token, self.wait_until, self.wait_why = threading.Lock(), None if self.user else '', 0, ''
        self.pictures, self.clips, self.asking, self.fetching, self.last = Shelf(SHELF_MOST), Shelf(CLIPS_MOST), threading.BoundedSemaphore(4), threading.BoundedSemaphore(2), {}

    # ---------- Talking to Frigate ----------
    def trust(self):
        """Frigate makes its own certificate, which no one vouches for. With a fingerprint in the settings file, exactly that one is accepted."""
        context = ssl.create_default_context()
        if self.pin: context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        return context
    def met(self, wire):
        if self.pin and hashlib.sha256(wire.getpeercert(binary_form=True) or b'').hexdigest() != self.pin: raise Failed('certificate')
    def sign_in(self, until):
        """The sign-in that is kept in memory, or a new one. After a refusal it waits before it tries again."""
        if not self.door.acquire(timeout=max(0, until - time.monotonic())): raise Failed('slow')
        try:
            if self.token is not None: return self.token
            if time.monotonic() < self.wait_until: raise Failed(self.wait_why)
            with self.open('POST', '/api/login', until, {'user': self.user, 'password': self.password}) as answer: status, cookies = answer.status, answer.headers.get_all('Set-Cookie') or []
            if status in (400, 401, 403, 422, 429): self.refused('busy' if status == 429 else 'secret')
            if status == 404: raise Failed('missing')
            found = [got.group(1) for got in (re.match(r'[a-z_]+=([\w-]+\.[\w-]+\.[\w-]+)(;|$)', cookie, re.ASCII) for cookie in cookies) if got]
            if status != 200 or not found or len(found[0]) > 4000: raise Failed('odd')
            self.token = found[0]; return self.token
        finally: self.door.release()
    def refused(self, why): self.wait_why, self.wait_until = why, time.monotonic() + (60 if why == 'busy' else 300); raise Failed(why)
    @contextlib.contextmanager
    def signed(self, path, until, lasts=None):
        """An answer to a signed-in question. A sign-in that ended is renewed once. Frigate's web server would repeat an earlier
        answer, unless it is asked not to."""
        for turn in (1, 2):
            token = self.sign_in(until)
            with self.open('GET', path, until, headers={'X-Cache-Bypass': '1', **({'Authorization': 'Bearer ' + token} if token else {})}, lasts=lasts) as answer:
                if answer.status != 401: yield answer; return
            with self.door:
                if token and self.token == token: self.token = None
                if turn == 2 and token: self.refused('secret')   # it signs in but doesn't count, so don't keep trying
            if not token: raise Failed('secret')
    def json(self, path, until):
        with self.signed(path, until) as answer:
            if answer.status == 403: raise Failed('secret')
            if answer.status == 404: raise Failed('missing')
            if answer.status != 200: raise Failed('odd')
            return understood(self.all(answer, services.MOST))

    # ---------- What is going on ----------
    def midnight(self): return datetime.datetime.now(self.zone).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    def clock(self):
        """The home's clock, so a phone in another time zone shows the same times as the events do: [[since when, minutes ahead of UTC], ...]
        in milliseconds, from a week ago until two days from now."""
        def ahead(at): there = datetime.datetime.fromtimestamp(at, self.zone); return int((there if self.zone else there.astimezone()).utcoffset().total_seconds() // 60)
        now, step = int(time.time()), 21600; steps = [[(now - 7 * 86400) * 1000, ahead(now - 7 * 86400)]]
        for end in range(now - 7 * 86400 + step, now + 2 * 86400 + 1, step):
            if ahead(end) == steps[-1][1]: continue
            low, high = end - step, end   # the clocks change in here
            while high - low > 1: middle = (low + high) // 2; low, high = (middle, high) if ahead(middle) == steps[-1][1] else (low, middle)
            steps.append([high * 1000, ahead(high)])
        return steps
    def read(self, until):
        start, now, mine = self.midnight(), time.time(), {one.frigate: one for one in self.cameras.values()}
        seen = part(self.json('/api/stats', until), 'cameras', dict); live, events = {}, {}
        for one in self.cameras.values():
            if one.frigate in seen: live[one.id] = number(part(seen, one.frigate, dict).get('camera_fps'), 0, 10000) > 0   # else this account can't see it
            if live.get(one.id): self.last[one.id] = now
        said = self.json('/api/events?cameras=%s&labels=%s&after=%.0f&limit=%d&include_thumbnails=0' % (','.join(mine), ','.join(KINDS), start - 1, MAX_EVENTS + 1), until)
        if not isinstance(said, list) or len(said) > MAX_EVENTS + 1: raise Failed('odd')
        for raw in said[:MAX_EVENTS]:
            camera, kind, which = mine.get(part(raw, 'camera', str)), KINDS.get(part(raw, 'label', str)), part(raw, 'id', str)
            if not camera or not kind: continue
            begun, ended = number(raw.get('start_time'), 0, now + 600), raw.get('end_time')
            if not re.fullmatch(EVENT, which, re.ASCII) or ended is not None and number(ended, 0, now + 600) < begun: raise Failed('odd')
            if begun < start: continue
            at, data = datetime.datetime.fromtimestamp(begun, self.zone), raw.get('data')
            events[which] = {'id': which, 'camera': camera.id, 'kind': kind, 'what': raw['label'], 'begun': begun, 'ended': ended, 'min': at.hour * 60 + at.minute,
                'says': plain(data.get('description'), SAYS) if isinstance(data, dict) else '', 'video': raw.get('has_clip') is True, 'still': raw.get('has_snapshot') is True}
        return {'state': 'read', 'live': live, 'events': events, 'more': len(said) > MAX_EVENTS}
    def show(self, reading, age): return reading
    def clip_state(self, event):
        if event['ended'] is None: return 'soon' if event['video'] else 'none'
        return 'none' if not event['video'] else 'soon' if time.time() < event['ended'] + CLIP_READY else 'yes'
    def find(self, which):
        """One of today's events from the last reading, or None. Nothing else can be opened, whatever number someone asks for."""
        with self.lock: return self.reading and self.reading['events'].get(which)
    def live(self, camera):
        with self.lock: return bool(self.reading and time.monotonic() - self.read_at < services.FORGET and self.reading['live'].get(camera))

    # ---------- Pictures and clips ----------
    def image(self, path, keep, camera=None):
        until = time.monotonic() + services.ONE_ASK * 1.5
        if not self.asking.acquire(timeout=services.ONE_ASK): raise Failed('slow')
        try:
            with self.signed(path, until) as answer:
                if answer.status in (400, 403, 404): raise Failed('missing')
                if answer.status != 200: raise Failed('odd')
                if answer.headers.get('X-Frigate-Offline'): raise Failed('dark')   # an older picture that Frigate sends while the camera is gone
                raw = self.all(answer, PICTURE_MOST)
        finally: self.asking.release()
        kind = 'image/jpeg' if raw[:3] == b'\xff\xd8\xff' else 'image/webp' if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP' else ''
        if not kind: raise Failed('odd')
        if camera: self.last[camera] = time.time()
        return (raw, kind), len(raw), keep
    def picture(self, camera, size):
        if not self.live(camera.id): raise Failed('dark')
        return self.pictures.get((camera.id, size), lambda: self.image('/api/%s/latest.jpg?height=%d' % (camera.frigate, HEIGHTS[size]), PICTURE_KEPT, camera.id))
    def event_picture(self, event, size):
        going = event['ended'] is None
        path = 'snapshot.jpg?bbox=0&timestamp=0&crop=0&height=%d' % HEIGHTS['big'] if size == 'big' and event['still'] and not going else 'thumbnail.jpg'
        return self.pictures.get((event['camera'], event['id'], path, going), lambda: self.image('/api/events/%s/%s' % (event['id'], path), 15 if going else 900))
    def clip(self, event):
        """The whole clip. Frigate sends it without its size, and an iPhone only plays what it can ask for in pieces, so it has to be here first."""
        return self.clips.get((event['camera'], event['id']), lambda: self.fetch(event))
    def fetch(self, event):
        if not self.fetching.acquire(timeout=5): raise Failed('full')
        try:
            clip, until = Clip(), time.monotonic() + CLIP_WAIT
            with self.signed('/api/events/%s/clip.mp4?padding=%d' % (event['id'], CLIP_EDGE), until, CLIP_WAIT) as answer:
                if answer.status in (400, 403, 404): raise Failed('missing')
                if answer.status != 200 or answer.headers.get_content_type() != 'video/mp4': raise Failed('odd')
                while True:
                    data = answer.read(65536)
                    if not data: break
                    if not clip.size and data[4:8] != b'ftyp': raise Failed('odd')
                    clip.add(data)
                    if clip.size > CLIP_MOST: raise Failed('big')
                if not clip.size or answer.length: raise Failed('odd')
            return clip, clip.size, 3600
        finally: self.fetching.release()
    def forget(self, camera): self.pictures.drop(camera); self.clips.drop(camera)
    def tidy(self): self.clips.tidy(unused=CLIP_KEPT); self.pictures.tidy(unused=600)
    def close(self): self.closed = True; self.clips.tidy(unused=-1)

    # ---------- For the terminal ----------
    def check(self, now, say):
        until, live = time.monotonic() + services.ONE_JOB, now['live']; unknown = [one.frigate for one in self.cameras.values() if one.id not in live]
        if unknown: say('[cameras] Not working. Frigate shows this account no camera called: %s. Check the names and what the account may see.' % ', '.join(unknown))
        else: say('[cameras] Works. %d of %d with a picture right now, %d events today.' % (sum(live.values()), len(live), len(now['events'])))
        with contextlib.suppress(Failed):
            with self.signed('/api/version', until) as answer: got = re.match(rb'0\.([0-9]{1,4})\.', self.all(answer, 1000))
            if got and int(got.group(1)) < 18: say('[cameras] Note: update Frigate to 0.18 or newer. Older ones can show camera passwords to view-only accounts.')
        if self.user:
            with contextlib.suppress(Failed):
                me = self.json('/api/profile', until)
                if part(me, 'role', str) == 'admin': say('[cameras] Note: this account can change Frigate. Use a view-only one.')
                elif set(part(me, 'allowed_cameras', list)) - {one.frigate for one in self.cameras.values()}: say('[cameras] Note: this account can also see cameras that aren’t in the settings file. PorchLeaf doesn’t show them, but a role with only these would be safer.')
        return not unknown
    def help(self, say):
        """Without a trusted certificate, says which one answered, so the owner can compare and accept it."""
        if self.why != 'certificate': return
        met = []
        class Look(Cameras):
            def __init__(me): me.where = self.where
            def trust(me): context = ssl.create_default_context(); context.check_hostname, context.verify_mode = False, ssl.CERT_NONE; return context
            def met(me, wire): met.append(hashlib.sha256(wire.getpeercert(binary_form=True)).hexdigest()); raise Failed('certificate')
        with contextlib.suppress(Failed):
            with Look().open('GET', '/', time.monotonic() + services.ONE_ASK): pass
        if met: say('[cameras] The certificate that answered has this SHA-256 fingerprint: %s\n          If you are sure this is your Frigate, add the line: fingerprint = %s' % (met[0], met[0]))

services.KINDS['cameras'] = ('Frigate', {'address', 'user', 'password', 'fingerprint', 'timezone', 'feed'})
services.MAKE['cameras'] = Cameras
