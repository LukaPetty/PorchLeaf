"""The optional links to the internet: your calendars, and the weather from Open-Meteo.

This is the only file that goes there. A calendar link works like a password, so it never gets into the page, the terminal,
an error or a backup. The page gets titles and times. Places, notes, guests and links are dropped while the file is read."""
import http.client, ipaddress, math, re, socket, time, zoneinfo
from urllib.parse import urljoin, urlsplit
import ics, services
from services import Failed, Moved, Service, Trouble, WORDS, number, part, plain, understood

DAYS_READ, MAX_CALENDARS, FILE_MOST, HOPS = 9, 10, 10485760, 3   # days read ahead (two spare ones for an older reading), bytes in one calendar, redirects
WORDS.update({
    'locked': '%s is at an address on the internet, so it needs an https link.', 'away': '%s sends visitors to an address this server doesn’t go to.', 'closed': '%s can’t be opened. The link may have been replaced or turned off.',
    'not-one': '%s didn’t send a whole calendar. Check the link in the settings file.', 'huge': '%s is too big to read here.', 'limit': '%s takes no more questions right now. This tries again by itself.'})

def public(address):
    """Is this address on the open internet? Addresses that carry another one inside count as that one."""
    ip = ipaddress.ip_address(address.partition('%')[0])
    if ip.version == 6:
        inner = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None) or (ipaddress.ip_address(int(ip) & 0xffffffff) if ip in ipaddress.ip_network('64:ff9b::/96') else None)
        if inner: ip = inner
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.version == 6 and ip.is_site_local)
def link(value):
    """(scheme, host, port, path) of a web address, or None."""
    try: parts = urlsplit(value); port = parts.port
    except ValueError: return None
    scheme, host = {'webcal': 'https', 'webcals': 'https'}.get(parts.scheme, parts.scheme), (parts.hostname or '').lower()
    if scheme not in ('http', 'https') or not re.fullmatch(r'[!-~]{1,4000}', value, re.ASCII) or not re.fullmatch(r'[a-z0-9._-]{1,253}|[0-9a-f:.]{2,45}', host) or '@' in parts.netloc or port == 0: return None
    return scheme, host, port or (443 if scheme == 'https' else 80), (parts.path or '/') + ('?' + parts.query if parts.query else '')

class Web(Service):
    """Something on the internet or at home that is read now and then, only while someone looks. After a failure it waits longer each time."""
    KEEP, LASTS, LONGEST = 3600, 20, 3600   # seconds a reading may still be shown, seconds for one reading, the longest wait after failures
    failed, wall, hop, was_public = 0, 0, None, False
    def __init__(self, name): super().__init__(name, None, '')
    def words(self, why): said = WORDS[why] % self.name; return said[0].upper() + said[1:]
    # When to read, and what to show
    def pause(self): return min(self.LONGEST, 60 * 2 ** min(self.failed - 1, 10)) if self.why else self.FRESH
    def age(self): return max(time.monotonic() - self.read_at, time.time() - self.wall)   # a computer that slept didn't count the seconds
    def over(self, now): return bool(self.reading and not self.why and self.age() >= self.FRESH)
    def renew(self, until):
        super().renew(until)
        with self.lock:
            if self.why: self.failed += 1
            elif self.reading: self.failed, self.wall = 0, time.time()
    def refresh(self):
        try:
            with self.job: self.renew(time.monotonic() + self.LASTS)
        finally: self.began = 0
    def shown(self):
        """The last reading with its age, for as long as it may be shown, and why there is no newer one."""
        with self.lock:
            stuck = self.began and time.monotonic() - self.began > self.LASTS + 15; why = 'slow' if stuck else self.why if time.monotonic() - self.failed_at < self.pause() + 120 else ''; now = {'looking': bool(self.began)}
            if self.reading and self.age() < self.KEEP: return {**now, **self.show(self.reading, 0), 'state': 'read', 'age': int(self.age()), **({'why': self.words(why)} if why else {})}
            return {**now, 'state': 'unknown', 'why': self.words(why)} if why else {**now, 'state': 'waiting'}   # a failure from long ago says nothing about now
    # Going there
    def line(self, left):
        """Connects to one checked address. Checking the address itself, and not only the name, means that a name can't point somewhere else a moment later."""
        scheme, host, port, outside = self.hop; end = time.monotonic() + left; found = []
        for family, kind, proto, _, where in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
            if where not in [one[3] for one in found]: found.append((family, kind, proto, where))
        may = [one for one in found if (public(one[3][0]) if outside else scheme == 'https' or not public(one[3][0]))][:4]
        if not may: raise Failed('away' if outside else 'locked')
        for at, (family, kind, proto, where) in enumerate(may):
            wire = socket.socket(family, kind, proto)
            try: wire.settimeout(max(.1, (end - time.monotonic()) / (len(may) - at))); wire.connect(where); break
            except OSError:
                wire.close()
                if at == len(may) - 1: raise
        self.was_public = public(where[0]); wire.settimeout(max(.1, end - time.monotonic()))
        if scheme == 'https':
            wire = self.trust().wrap_socket(wire, server_hostname=host, do_handshake_on_connect=False)
            try: wire.do_handshake()   # the time limit is for the whole handshake
            except BaseException: wire.close(); raise
        line = (http.client.HTTPSConnection if scheme == 'https' else http.client.HTTPConnection)(host, port, timeout=left); line.sock = wire; return line
    def fetch(self, where, until, most, hops=0):
        """One answer as (status, bytes). It only follows a redirect to https, and from the internet never to an address at home."""
        outside = False
        for turn in range(hops + 1):
            scheme, host, port, path = where; self.hop = (scheme, host, port, outside)
            try:
                with self.open('GET', path, until, lasts=self.LASTS) as answer:
                    if (answer.headers.get('Content-Encoding') or 'identity').lower() != 'identity': raise Failed('odd')
                    raw = answer.read(most + 1) if answer.status == 200 else b''
                    if len(raw) > most: raise Failed('huge')
                    if answer.status == 200 and answer.length: raise Failed('odd')
                    return answer.status, raw
            except Moved as moved:
                outside = outside or self.was_public
                try: where = link(urljoin('%s://%s:%d%s' % (scheme, '[%s]' % host if ':' in host else host, port, path), moved.to).partition('#')[0])
                except ValueError: where = None
                if turn == hops or not moved.to or not where or where[0] != 'https': raise Failed('away') from None
        raise Failed('away')

# ---------- Calendars ----------
class Link(Web):
    """One calendar, read from its private link."""
    FRESH, KEEP = 600, 86400
    def __init__(self, name, where, home): super().__init__('the calendar “%s”' % name); self.shown_name, self.to, self.home = name, where, home
    def read(self, until):
        status, raw = self.fetch(self.to, until, FILE_MOST, HOPS)
        if status in (401, 403, 404, 410): raise Failed('closed')
        if status == 429: raise Failed('limit')
        if status != 200: raise Failed('no-answer' if status >= 500 else 'odd')
        try: got = ics.Reader(raw, self.home.zone, DAYS_READ, time.time())
        except ics.NotACalendar: raise Failed('not-one') from None
        except ics.TooMuch: raise Failed('huge') from None
        return {'events': [{**one, 'title': plain(one['title'], 120) or 'No title'} for one in got.found], 'unread': got.unread, 'more': got.more}
class Calendar:
    """All calendars of the home, as one block."""
    def __init__(self, name, _, values):
        self.zone, self.say, self.links = None, lambda words: None, []
        if values.get('timezone'):
            try: self.zone = zoneinfo.ZoneInfo(values['timezone'])
            except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError): raise Trouble('This computer doesn’t know the timezone in [calendar]. It should look like Europe/Paris.') from None
        for line, value in values.items():
            if not line.startswith('calendar '): continue
            shown, _, where = value.partition(','); where, name = link(where.strip()), plain(shown, 40)
            if not name or '://' in shown or not where: raise Trouble('A calendar line in [calendar] must look like: calendar one = Family, https://... with the name first. The link can’t have a user or a password in it.')   # never shows the line: the link is a secret
            one = Link(name, where, self); one.say = lambda words: self.say(words); self.links.append(one)
        if not 1 <= len(self.links) <= MAX_CALENDARS: raise Trouble('[calendar] needs 1 to %d calendar lines, like: calendar one = Family, https://...' % MAX_CALENDARS)
    def look(self): return self.together([one.look() for one in self.links])
    def together(self, seen):
        states = [one['state'] for one in seen]; state = next((state for state in ('read', 'waiting') if state in states), 'unknown')
        events = sorted(({**event, 'calendar': at} for at, one in enumerate(seen) for event in one.get('events', [])), key=lambda event: (event['first'], not event['whole'], event['from'] or 0, event['title']))
        return {'state': state, 'clock': services.home_clock(self.zone, 2, DAYS_READ), 'looking': any(one['looking'] for one in seen), 'events': events[:ics.MAX_EVENTS], 'more': len(events) > ics.MAX_EVENTS or any(one.get('more') for one in seen),
            'calendars': [{'name': link.shown_name, **{key: one[key] for key in ('state', 'why', 'age', 'unread') if key in one}} for link, one in zip(self.links, seen)]}
    def check(self, say):
        fine = True
        for one in self.links:
            one.renew(time.monotonic() + one.LASTS); now = one.shown()
            if 'why' in now: fine = False; say('[calendar] Not working. %s' % now['why']); continue
            count = len(now['events']); say('[calendar] Works. “%s” has %d%s event%s in the next %d days.' % (one.shown_name, count, ' or more' if now['more'] else '', '' if count == 1 else 's', DAYS_READ))
            if now['unread']: say('[calendar] Note: %d in “%s” can’t be read for sure. The page says so and shows no time for them.' % (now['unread'], one.shown_name))
        return fine
    def close(self):
        for one in self.links: one.close()

# ---------- The weather ----------
SKIES = {**dict.fromkeys((0, 1), 'clear'), 2: 'part', 3: 'cloudy', **dict.fromkeys((45, 48), 'fog'), **dict.fromkeys((51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82), 'rain'), **dict.fromkeys((71, 73, 75, 77, 85, 86), 'snow'), **dict.fromkeys((95, 96, 97, 99), 'storm')}
class Weather(Web):
    """The weather from Open-Meteo. It asks about every half hour at most, only while someone has Home open, and for a place rounded to about 10 km."""
    FRESH, KEEP, FROM = 1800, 3600, ('https', 'api.open-meteo.com', 443)
    def __init__(self, name, _, values):
        super().__init__(name); self.zone, self.place, self.unit = None, plain(values.get('place'), 40), values.get('unit', '').upper()
        def degrees(line, most):
            try: value = float(values.get(line, ''))
            except ValueError: value = math.nan
            if not -most <= value <= most: raise Trouble('[weather] needs %s = a number from -%d to %d, like 48.9' % (line, most, most))
            return round(value, 1) + 0.0
        self.at = degrees('latitude', 90), degrees('longitude', 180)
        if not self.place: raise Trouble('[weather] needs place = the name to show.')
        if self.unit not in ('C', 'F'): raise Trouble('[weather] needs unit = C or F.')
    def read(self, until):
        status, raw = self.fetch((*self.FROM, '/v1/forecast?latitude=%.1f&longitude=%.1f&current=temperature_2m,weather_code,is_day&hourly=temperature_2m,precipitation_probability,weather_code,is_day&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&temperature_unit=%s&timeformat=unixtime&timezone=auto&forecast_days=2' % (*self.at, 'celsius' if self.unit == 'C' else 'fahrenheit')), until, 262144)
        if status == 429: raise Failed('limit')
        if status != 200: raise Failed('no-answer' if status >= 500 else 'odd')
        said = understood(raw); now, hourly, daily = (part(said, name, dict) for name in ('current', 'hourly', 'daily')); at = time.time()
        if '°' + self.unit != part(part(said, 'current_units', dict), 'temperature_2m', str): raise Failed('odd')
        def degrees(value): return round(number(value, -150, 150))
        def rain(value): return None if value is None else round(number(value, 0, 100))
        def sky(value):
            if type(value) is not int or value not in SKIES: raise Failed('odd')
            return SKIES[value]
        def rows(table, *names):
            lists = [part(table, name, list) for name in ('time', *names)]
            if len({len(one) for one in lists}) != 1 or len(lists[0]) > 100: raise Failed('odd')
            return zip(*lists)
        def night(value): return number(value, 0, 1) == 0
        number(now.get('time'), at - 5400, at + 900)   # "now" has to be now
        hours = [{'at': number(when, 0, 1e11) * 1000, 'temp': degrees(temp), 'rain': rain(chance), 'sky': sky(code), 'night': night(day)} for when, temp, chance, code, day in rows(hourly, 'temperature_2m', 'precipitation_probability', 'weather_code', 'is_day') if number(when, 0, 1e11) > at - 3600]
        days = [{'at': number(when, 0, 1e11), 'high': degrees(high), 'low': degrees(low), 'rain': rain(chance)} for when, high, low, chance in rows(daily, 'temperature_2m_max', 'temperature_2m_min', 'precipitation_probability_max')]
        got = {'now': {'temp': degrees(now.get('temperature_2m')), 'sky': sky(now.get('weather_code')), 'night': night(now.get('is_day'))}, 'hours': hours, 'days': days}
        if any(a['at'] + 3600000 != b['at'] for a, b in zip(hours, hours[1:])): raise Failed('odd')
        self.show(got, 0); return got
    def show(self, reading, _):
        """What counts at this moment: today, this hour and the 11 after it."""
        at = time.time(); hours = [one for one in reading['hours'] if one['at'] / 1000 > at - 3600][:12]; today = [one for one in reading['days'] if one['at'] <= at < one['at'] + 90000]   # a day can have 25 hours
        if len(hours) < 12 or hours[0]['at'] / 1000 > at or not today: raise Failed('odd')
        return {'place': self.place, 'unit': self.unit, 'now': reading['now'], 'hours': hours, **{name: today[-1][name] for name in ('high', 'low', 'rain')}}
    def shown(self):
        try: return {**super().shown(), 'clock': services.home_clock(self.zone, 1, 2)}
        except Failed: return {'looking': bool(self.began), 'state': 'waiting', 'clock': services.home_clock(self.zone, 1, 2)}   # the reading has run out of hours
    def check(self, say):
        self.renew(time.monotonic() + self.LASTS); now = self.shown()
        if now['state'] != 'read' or 'why' in now: say('[weather] Not working. %s' % now.get('why', WORDS['odd'] % self.name)); return False
        say('[weather] Works. It is %d°%s in %s. Open-Meteo was asked about %.1f, %.1f.' % (now['now']['temp'], self.unit, self.place, *self.at)); return True

services.KINDS.update({'calendar': ('calendar', {'timezone'}), 'weather': ('Open-Meteo', {'latitude', 'longitude', 'place', 'unit'})})
services.MAKE.update({'calendar': Calendar, 'weather': Weather}); services.LINES['calendar'] = 'calendar '
