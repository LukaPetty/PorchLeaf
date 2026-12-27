"""Reads calendar files (iCalendar, RFC 5545) for days.py: which events are there in the next days, at home?

It never guesses a time. What it can't read for sure (a time zone nobody knows, a rule it doesn't know, a broken date)
is counted, and the page says how many there are. The file comes from outside, so every loop here has an end."""
import calendar, datetime, re, time, zoneinfo

MAX_EVENTS, RULE_STEPS, ALL_STEPS, READ_LASTS, RULE_LONG = 300, 100000, 2000000, 10, 3000   # events shown, work for one repeating event, work for one file, seconds for one file, letters in one rule
KEEP = {'UID', 'SUMMARY', 'DTSTART', 'DTEND', 'DURATION', 'RRULE', 'RDATE', 'EXDATE', 'EXRULE', 'RECURRENCE-ID', 'STATUS', 'CLASS', 'SEQUENCE', 'DTSTAMP'}   # places, notes, guests and links are never even kept
ZONE_KEEP, TIMES = {'TZID', 'DTSTART', 'TZOFFSETFROM', 'TZOFFSETTO', 'RRULE', 'RDATE'}, {'DTSTART', 'DTEND', 'RDATE', 'EXDATE', 'RECURRENCE-ID'}
WEEK, DAY, UTC = ['MO', 'TU', 'WE', 'TH', 'FR', 'SA', 'SU'], datetime.timedelta(days=1), datetime.timezone.utc
EPOCH = datetime.date(1970, 1, 1).toordinal()

class NotACalendar(Exception): """This is something else, or only a part of a calendar."""
class TooMuch(Exception): """More work than any real calendar needs."""
class Unsure(Exception): """This event can't be read for sure."""

# ---------- Time zones ----------
# What Windows and Outlook call the zones. "*" is " Standard Time". Checked against windowsZones in Unicode CLDR.
WINDOWS = dict(pair.replace('*', ' Standard Time').split('=') for pair in (
    'Dateline*=Etc/GMT+12;UTC-11=Etc/GMT+11;Aleutian*=America/Adak;Hawaiian*=Pacific/Honolulu;Marquesas*=Pacific/Marquesas;Alaskan*=America/Anchorage;UTC-09=Etc/GMT+9;'
    'Pacific Standard Time (Mexico)=America/Tijuana;UTC-08=Etc/GMT+8;Pacific*=America/Los_Angeles;US Mountain*=America/Phoenix;Mountain Standard Time (Mexico)=America/Mazatlan;'
    'Mountain*=America/Denver;British Columbia*=America/Vancouver;Yukon*=America/Whitehorse;Alberta*=America/Edmonton;Central America*=America/Guatemala;Central*=America/Chicago;'
    'Easter Island*=Pacific/Easter;Central Standard Time (Mexico)=America/Mexico_City;Canada Central*=America/Regina;Manitoba*=America/Winnipeg;SA Pacific*=America/Bogota;'
    'Eastern Standard Time (Mexico)=America/Cancun;Eastern*=America/New_York;Haiti*=America/Port-au-Prince;Cuba*=America/Havana;US Eastern*=America/Indiana/Indianapolis;'
    'Turks And Caicos*=America/Grand_Turk;Paraguay*=America/Asuncion;Atlantic*=America/Halifax;Venezuela*=America/Caracas;Central Brazilian*=America/Cuiaba;SA Western*=America/La_Paz;'
    'Pacific SA*=America/Santiago;Newfoundland*=America/St_Johns;Tocantins*=America/Araguaina;E. South America*=America/Sao_Paulo;SA Eastern*=America/Cayenne;'
    'Argentina*=America/Argentina/Buenos_Aires;Greenland*=America/Nuuk;Montevideo*=America/Montevideo;Magallanes*=America/Punta_Arenas;Saint Pierre*=America/Miquelon;Bahia*=America/Bahia;'
    'UTC-02=Etc/GMT+2;Azores*=Atlantic/Azores;Cape Verde*=Atlantic/Cape_Verde;UTC=Etc/UTC;GMT*=Europe/London;Greenwich*=Atlantic/Reykjavik;Sao Tome*=Africa/Sao_Tome;Morocco*=Africa/Casablanca;'
    'W. Europe*=Europe/Berlin;Central Europe*=Europe/Budapest;Romance*=Europe/Paris;Central European*=Europe/Warsaw;W. Central Africa*=Africa/Lagos;Jordan*=Asia/Amman;GTB*=Europe/Bucharest;'
    'Middle East*=Asia/Beirut;Egypt*=Africa/Cairo;E. Europe*=Europe/Chisinau;Syria*=Asia/Damascus;West Bank*=Asia/Hebron;South Africa*=Africa/Johannesburg;FLE*=Europe/Kyiv;Israel*=Asia/Jerusalem;'
    'South Sudan*=Africa/Juba;Kaliningrad*=Europe/Kaliningrad;Sudan*=Africa/Khartoum;Libya*=Africa/Tripoli;Namibia*=Africa/Windhoek;Arabic*=Asia/Baghdad;Turkey*=Europe/Istanbul;Arab*=Asia/Riyadh;'
    'Belarus*=Europe/Minsk;Russian*=Europe/Moscow;E. Africa*=Africa/Nairobi;Iran*=Asia/Tehran;Arabian*=Asia/Dubai;Astrakhan*=Europe/Astrakhan;Azerbaijan*=Asia/Baku;'
    'Russia Time Zone 3=Europe/Samara;Mauritius*=Indian/Mauritius;Saratov*=Europe/Saratov;Georgian*=Asia/Tbilisi;Volgograd*=Europe/Volgograd;Caucasus*=Asia/Yerevan;Afghanistan*=Asia/Kabul;'
    'West Asia*=Asia/Tashkent;Ekaterinburg*=Asia/Yekaterinburg;Pakistan*=Asia/Karachi;Qyzylorda*=Asia/Qyzylorda;India*=Asia/Kolkata;Sri Lanka*=Asia/Colombo;Nepal*=Asia/Kathmandu;'
    'Central Asia*=Asia/Bishkek;Bangladesh*=Asia/Dhaka;Omsk*=Asia/Omsk;Myanmar*=Asia/Yangon;SE Asia*=Asia/Bangkok;Altai*=Asia/Barnaul;W. Mongolia*=Asia/Hovd;North Asia*=Asia/Krasnoyarsk;'
    'N. Central Asia*=Asia/Novosibirsk;Tomsk*=Asia/Tomsk;China*=Asia/Shanghai;North Asia East*=Asia/Irkutsk;Singapore*=Asia/Singapore;W. Australia*=Australia/Perth;Taipei*=Asia/Taipei;'
    'Ulaanbaatar*=Asia/Ulaanbaatar;Aus Central W.*=Australia/Eucla;Transbaikal*=Asia/Chita;Tokyo*=Asia/Tokyo;North Korea*=Asia/Pyongyang;Korea*=Asia/Seoul;Yakutsk*=Asia/Yakutsk;'
    'Cen. Australia*=Australia/Adelaide;AUS Central*=Australia/Darwin;E. Australia*=Australia/Brisbane;AUS Eastern*=Australia/Sydney;West Pacific*=Pacific/Port_Moresby;Tasmania*=Australia/Hobart;'
    'Vladivostok*=Asia/Vladivostok;Lord Howe*=Australia/Lord_Howe;Bougainville*=Pacific/Bougainville;Russia Time Zone 10=Asia/Srednekolymsk;Magadan*=Asia/Magadan;Norfolk*=Pacific/Norfolk;'
    'Sakhalin*=Asia/Sakhalin;Central Pacific*=Pacific/Guadalcanal;Russia Time Zone 11=Asia/Kamchatka;New Zealand*=Pacific/Auckland;UTC+12=Etc/GMT-12;Fiji*=Pacific/Fiji;'
    'Chatham Islands*=Pacific/Chatham;UTC+13=Etc/GMT-13;Tonga*=Pacific/Tongatapu;Samoa*=Pacific/Apia;Line Islands*=Pacific/Kiritimati'
).split(';'))
OTHER_NAMES = {'Asia/Calcutta': 'Asia/Kolkata', 'Asia/Katmandu': 'Asia/Kathmandu', 'Asia/Rangoon': 'Asia/Yangon', 'Asia/Saigon': 'Asia/Ho_Chi_Minh', 'Europe/Kiev': 'Europe/Kyiv', 'America/Godthab': 'America/Nuuk', 'America/Buenos_Aires': 'America/Argentina/Buenos_Aires', 'America/Indianapolis': 'America/Indiana/Indianapolis',
    'US/Eastern': 'America/New_York', 'US/Central': 'America/Chicago', 'US/Mountain': 'America/Denver', 'US/Pacific': 'America/Los_Angeles', 'US/Arizona': 'America/Phoenix', 'US/Alaska': 'America/Anchorage', 'US/Hawaii': 'Pacific/Honolulu'}
OTHER_NAMES.update({new: old for old, new in OTHER_NAMES.items() if not old.startswith('US/')})   # which of the two a computer knows depends on its age
def known_zone(name):
    """A zone this computer knows, or None. "localtime" and the like would be this computer's own zone, not the event's."""
    for one in (name, OTHER_NAMES.get(name)):
        if one and re.fullmatch(r'[A-Z][A-Za-z0-9_+-]{1,30}(/[A-Z][A-Za-z0-9_+-]{1,30}){0,2}', one) and one != 'Factory':
            try: return zoneinfo.ZoneInfo(one)
            except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError): pass
class FileZone:
    """A zone the file describes itself, as a list of changes: [(from this local time on, seconds ahead of UTC), ...]"""
    def __init__(self, changes, before): self.changes, self.before = sorted(changes), before
    def instant(self, wall):
        ahead = self.before
        for since, now in self.changes:
            if since > wall: break
            ahead = now
        return wall.replace(tzinfo=UTC).timestamp() - ahead
def instant(wall, zone):
    """When a clock in this zone shows this time. A time the clocks skip counts from before the change, and of a time that
    comes twice it is the first, as RFC 5545 wants. Without a zone it is this computer's clock."""
    try: return zone.instant(wall) if isinstance(zone, FileZone) else (wall.replace(tzinfo=zone) if zone else wall).timestamp()
    except (OverflowError, ValueError, OSError): raise Unsure() from None

# ---------- The file ----------
def content(raw):
    """[(name, {parameter: value}, value), ...] with long lines put together again. Only "BEGIN", "END" and what is kept."""
    words = re.sub(rb'(?:\r\n|\n|\r)[ \t]', b'', raw[3:] if raw.startswith(b'\xef\xbb\xbf') else raw).decode('utf-8', 'replace')
    for line in re.split(r'[\r\n]+', words):
        got = re.match(r'([A-Za-z0-9-]{1,60})(?=[;:])', line)
        name = got.group(1).upper() if got else ''
        if name in ('BEGIN', 'END'): yield name, {}, line.partition(':')[2].strip().upper()
        elif name in KEEP or name in ZONE_KEEP:
            if name in TIMES: head, _, value = line.rpartition(':')   # a zone's name may have a ":" of its own, a time never has
            else: found = re.match(r'(?:[^":]|"[^"]*")*:', line[:2000]); head, value = (line[:found.end() - 1], line[found.end():]) if found else (line, '')
            yield name, {key.upper(): said.strip('"') for key, said in re.findall(r';([A-Za-z0-9-]+)=("[^"]*"|[^;"]*)', head)}, value
        elif line.strip(): yield '', {}, ''
class Work:
    """Counts the work, so that no file can keep the server busy."""
    def __init__(self): self.left, self.end, self.rule = ALL_STEPS, time.monotonic() + READ_LASTS, 0
    def step(self, size=1):
        self.left -= size; self.rule += size
        if self.left < 0 or time.monotonic() > self.end: raise TooMuch()
        if self.rule > RULE_STEPS: raise Unsure()
def parts(raw, work):
    """The events and the zones of a file: each a {name: [(parameters, value), ...]}."""
    events, zones, inside, now, whole = [], {}, [], None, False
    for name, params, value in content(raw):
        work.rule = 0; work.step()
        if name == 'BEGIN':
            if not inside and value != 'VCALENDAR' or len(inside) > 8: raise NotACalendar()
            inside.append(value)
            if inside == ['VCALENDAR', 'VEVENT']: now = {}; events.append(now)
            elif inside == ['VCALENDAR', 'VTIMEZONE']: now = {'changes': []}
            elif inside[:-1] == ['VCALENDAR', 'VTIMEZONE']: now['changes'].append({})
        elif name == 'END':
            if not inside or inside.pop() != value: raise NotACalendar()
            if inside == ['VCALENDAR'] and value == 'VTIMEZONE' and 'TZID' in now: zones.setdefault(now['TZID'][0][1].strip(), now)
            whole = not inside
        elif not inside: raise NotACalendar()
        elif len(inside) == 2 and inside[1] == 'VEVENT' and name in KEEP or len(inside) == 2 and inside[1] == 'VTIMEZONE' and name == 'TZID': now.setdefault(name, []).append((params, value))
        elif len(inside) == 3 and inside[1] == 'VTIMEZONE' and name in ZONE_KEEP: now['changes'][-1].setdefault(name, []).append((params, value))
    if not whole: raise NotACalendar()   # cut off, so events may be missing
    return events, zones
def words(value):
    """A text without the backslashes the format puts before some letters."""
    return re.sub(r'\\([nN,;\\])', lambda got: ' ' if got.group(1) in 'nN' else got.group(1), value)

# ---------- Times ----------
class When:
    """A time as the file says it: the clock's time and its zone, or a whole day."""
    def __init__(self, wall, zone, whole=False, floating=False): self.wall, self.zone, self.whole, self.floating = wall, zone, whole, floating
    def instant(self): return instant(self.wall, self.zone)
def when(params, value, zones):
    got = re.fullmatch(r'(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)(Z?))?', value.strip(), re.ASCII)
    if not got or params.get('VALUE', 'DATE').upper() not in ('DATE', 'DATE-TIME'): raise Unsure()
    year, month, day, hour, minute, second, utc = got.groups()
    try: wall = datetime.datetime(int(year), int(month), int(day), int(hour or 0), int(minute or 0), min(59, int(second or 0)) if second != '60' else 59)
    except ValueError: raise Unsure() from None
    if hour is None: return When(wall, None, whole=True)
    if params.get('VALUE', '').upper() == 'DATE': raise Unsure()
    if utc: return When(wall, UTC)
    if 'TZID' in params: return When(wall, zones.get(params['TZID']))
    return When(wall, zones.home, floating=True)
class Zones:
    def __init__(self, home, described, work): self.home, self.described, self.work, self.known = home, described, work, {}
    def get(self, name):
        name = name.strip()
        if name not in self.known:
            short = name.strip('/').split('/'); found = known_zone(WINDOWS.get(name, name)) or (UTC if name.upper() in ('Z', 'UTC', 'GMT', 'TZONE://MICROSOFT/UTC') else None)
            if not found and name.startswith('/'): found = next(filter(None, (known_zone('/'.join(short[at:])) for at in range(max(1, len(short) - 3), len(short)) if short[at:])), None)   # like /example.org/Europe/Paris
            if not found and name in self.described:
                try: found = self.described_by(self.described[name])
                except Unsure: found = None
            self.known[name] = found
        if not self.known[name]: raise Unsure()
        return self.known[name]
    def described_by(self, zone):
        """The zone as the file describes it, with every change until the days that are asked for."""
        changes, first = [], None
        for one in zone['changes']:
            self.work.rule = 0
            before, after = (self.ahead(one, name) for name in ('TZOFFSETFROM', 'TZOFFSETTO')); fixed = datetime.timezone(datetime.timedelta(seconds=before)); start = self.start(one, fixed)
            since = [start.wall]
            for params, rule in one.get('RRULE', []): since += [start.wall.replace(year=day.year, month=day.month, day=day.day) for day in Rule(rule, start, self).days(datetime.date.min, self.until, self.work)]
            for params, value in one.get('RDATE', []):
                if len(value) > RULE_LONG: raise Unsure()
                since += [when(params, each, self).wall for each in value.split(',')]
            changes += [(wall + datetime.timedelta(seconds=max(0, after - before)), after) for wall in since]   # after a jump ahead, the skipped times still count from before
            if first is None or start.wall < first[0]: first = (start.wall, before)
        if not changes: raise Unsure()
        return FileZone(changes, first[1])
    def start(self, one, fixed):
        if len(one.get('DTSTART', [])) != 1: raise Unsure()
        said = when({}, one['DTSTART'][0][1], self); return When(said.wall, fixed)
    @staticmethod
    def ahead(one, name):
        got = re.fullmatch(r'([+-])(\d\d)([0-5]\d)([0-5]\d)?', one.get(name, [({}, '')])[0][1].strip(), re.ASCII)
        if not got or int(got.group(2)) > 23: raise Unsure()
        return (1 if got.group(1) == '+' else -1) * (int(got.group(2)) * 3600 + int(got.group(3)) * 60 + int(got.group(4) or 0))

# ---------- Repeating ----------
def whole_numbers(value, low, high, below=False):
    """A list like 1,15,-1 without 0."""
    got = []
    for one in value.split(','):
        if not re.fullmatch(r'[+-]?\d{1,3}', one, re.ASCII): raise Unsure()
        one = int(one)
        if not low <= abs(one) <= high or one < 0 and not below: raise Unsure()
        got.append(one)
    return got
class Rule:
    """One RRULE. days() gives the dates it falls on; the time of day is always the one the event starts at."""
    def __init__(self, value, start, zones):
        self.start, self.first = start, start.wall.date(); said = {}
        if len(value) > RULE_LONG: raise Unsure()
        for piece in value.strip().strip(';').split(';'):
            key, equal, what = piece.partition('='); key, what = key.strip().upper(), what.strip().upper()
            if not equal or key in said: raise Unsure()
            said[key] = what
        self.every = said.pop('FREQ', '')
        if self.every not in ('DAILY', 'WEEKLY', 'MONTHLY', 'YEARLY'): raise Unsure()
        def one(key, most):
            value = said.pop(key, None)
            if value is None: return None
            if not re.fullmatch(r'\d{1,7}', value, re.ASCII) or not 1 <= int(value) <= most: raise Unsure()
            return int(value)
        self.step, self.count = one('INTERVAL', 9999999) or 1, one('COUNT', 9999999)
        until = said.pop('UNTIL', None); self.until = None if until is None else when({}, until, zones)
        if until is not None and self.count: raise Unsure()
        week = said.pop('WKST', 'MO'); days = said.pop('BYDAY', None); self.week, self.on = WEEK.index(week) if week in WEEK else None, None
        if self.week is None: raise Unsure()
        if days is not None:
            found = [re.fullmatch(r'([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)', day.strip(), re.ASCII) for day in days.split(',')]
            if not all(found): raise Unsure()
            self.on = {(int(got.group(1) or 0), WEEK.index(got.group(2))) for got in found}
            if any(got.group(1) and not 1 <= abs(int(got.group(1))) <= 53 for got in found): raise Unsure()
        def several(key, *limits): value = said.pop(key, None); return None if value is None else whole_numbers(value, *limits)
        self.dates, self.months, self.places = several('BYMONTHDAY', 1, 31, True), several('BYMONTH', 1, 12), several('BYSETPOS', 1, 366, True)
        for key, now in (('BYHOUR', start.wall.hour), ('BYMINUTE', start.wall.minute), ('BYSECOND', start.wall.second)):
            if key in said and (start.whole or said.pop(key) not in (str(now), '%02d' % now)): raise Unsure()   # only when it repeats what is known anyway
        if said: raise Unsure()   # BYWEEKNO, BYYEARDAY, another calendar's months, or something new
        numbered = any(place for place, _ in self.on or [])
        if numbered and (self.every in ('DAILY', 'WEEKLY') or self.dates): raise Unsure()
        if self.dates and self.every == 'WEEKLY' or self.places and not (self.on or self.dates or self.months): raise Unsure()
    def period(self, turn):
        """The first day of one period (one day, week, month or year) and all dates of the rule in it."""
        first, step = self.first, self.step * turn; months = self.months or range(1, 13)
        if self.every == 'DAILY':
            day = first + step * DAY; ok = day.month in months and (not self.on or (0, day.weekday()) in self.on) and (not self.dates or self.in_month(day)); return day, [day] if ok else []
        if self.every == 'WEEKLY':
            monday = first + (step * 7 - (first.weekday() - self.week) % 7) * DAY; wanted = {day for _, day in self.on} if self.on else {first.weekday()}
            week = [monday + at * DAY for at in range(7)]; return monday, [day for day in week if day.weekday() in wanted and day.month in months]
        if self.every == 'MONTHLY':
            year, month = divmod(first.year * 12 + first.month - 1 + step, 12); begin = datetime.date(year, month + 1, 1); return begin, self.of_month(year, month + 1) if month + 1 in months else []
        year = first.year + step; begin = datetime.date(year, 1, 1)
        if self.on and not self.months and not self.dates: return begin, self.weekdays(begin, datetime.date(year, 12, 31))
        if not self.on and not self.dates and not self.months: months = [first.month]
        return begin, [day for month in sorted(set(months)) for day in self.of_month(year, month)]
    def in_month(self, day): last = calendar.monthrange(day.year, day.month)[1]; return day.day in self.dates or day.day - last - 1 in self.dates
    def of_month(self, year, month):
        last = calendar.monthrange(year, month)[1]; begin = datetime.date(year, month, 1)
        if self.dates: return [day for day in (begin + at * DAY for at in range(last)) if self.in_month(day) and (not self.on or (0, day.weekday()) in self.on)]
        if self.on: return self.weekdays(begin, begin.replace(day=last))
        return [begin.replace(day=self.first.day)] if self.first.day <= last else []   # February has no 30th, so it is left out
    def weekdays(self, begin, end):
        found = set()
        for place, weekday in self.on:
            all_ = [begin + at * DAY for at in range((weekday - begin.weekday()) % 7, (end - begin).days + 1, 7)]
            if not place: found.update(all_)
            elif abs(place) <= len(all_): found.add(all_[place - 1 if place > 0 else place])
        return sorted(found)
    def days_from(self, turn, last, work):
        while True:
            try: begin, found = self.period(turn)
            except (OverflowError, ValueError): return   # beyond the last year there is
            if begin > last: return
            work.step(1 + len(found) // 8)
            if self.places: found = sorted({found[place - 1 if place > 0 else place] for place in self.places if abs(place) <= len(found)})
            for day in found:
                if self.first <= day <= last: yield day
            turn += 1
    def days(self, low, last, work):
        """The dates from "low" to "last". Without a COUNT it starts close to "low"."""
        turn, left = 0, self.count
        if not left and low > self.first:
            gone = {'DAILY': (low - self.first).days, 'WEEKLY': (low - self.first).days // 7, 'MONTHLY': (low.year - self.first.year) * 12 + low.month - self.first.month, 'YEARLY': low.year - self.first.year}[self.every]
            turn = max(0, gone // self.step - 1)
        for at, day in enumerate(self.days_from(turn, last, work)):
            if left:
                if not at and day != self.first: raise Unsure()   # it starts on a day that isn't in the rule: nobody agrees what is counted then
                if at >= left: return
            if self.until and not self.in_time(day): return
            if day >= low: yield day
    def in_time(self, day):
        """UNTIL is the last moment that still counts."""
        until = self.until; wall = datetime.datetime.combine(day, self.start.wall.time())
        if self.start.whole or until.whole: return day <= until.wall.date()
        return wall <= until.wall if until.floating else instant(wall, self.start.zone) <= until.instant()

# ---------- Events ----------
class Marks:
    """Starts that are left out or moved somewhere else."""
    def __init__(self): self.instants, self.walls, self.days, self.timed = set(), set(), set(), set()
    def add(self, said):
        if said.whole: self.days.add(said.wall.date()); return
        self.instants.add(said.instant()); self.timed.add(said.wall.date())
        if said.floating: self.walls.add(said.wall)
    def hit(self, wall, start): day = wall.date(); return day in self.days or (day in self.timed if start.whole else wall in self.walls or instant(wall, start.zone) in self.instants)
def number(one, name):
    got = re.fullmatch(r'\s*(\d{1,9})\s*', one.get(name, [({}, '0')])[0][1], re.ASCII); return int(got.group(1)) if got else 0
def text(one, name): return one.get(name, [({}, '')])[0][1].strip()
def newest(events):
    """Of several versions of the same thing, the newest."""
    best = {}
    for key, one in events:
        rank = (number(one, 'SEQUENCE'), text(one, 'DTSTAMP'))
        if key not in best or rank >= best[key][0]: best[key] = (rank, one)
    return [one for _, one in best.values()]

class Reader:
    def __init__(self, raw, home, days, now):
        """home: the home's zone, or None for this computer's. days: how many, today included."""
        self.home, self.work = home, Work(); self.today = (datetime.datetime.fromtimestamp(now, home)).date(); self.last = self.today + (days - 1) * DAY
        self.begin, self.end = (instant(datetime.datetime.combine(day, datetime.time()), home) for day in (self.today, self.last + DAY))
        events, described = parts(raw, self.work); self.zones = Zones(home, described, self.work); self.zones.until = self.last + 400 * DAY
        self.found, self.unread = [], 0; together = {}
        for at, one in enumerate(events): together.setdefault(text(one, 'UID') or at, []).append(one)
        for group in together.values(): self.group(group)
        self.found.sort(key=lambda one: (one['first'], not one['whole'], one['from'] or 0, one['title'])); self.more = len(self.found) > MAX_EVENTS; del self.found[MAX_EVENTS:]
    def group(self, group):
        """All that the file says about one event: the event itself, and the times it was moved, changed or called off."""
        moved, ends, sure = Marks(), [], True; changes = []
        for one in group:
            if 'RECURRENCE-ID' not in one: continue
            self.work.rule = 0; self.work.step(); params, value = one['RECURRENCE-ID'][0]
            try:
                said = when(params, value, self.zones); moved.add(said); key = said.wall if said.whole else said.instant()
                if 'RANGE' in params: ends.append(said); sure = sure and params['RANGE'].upper() == 'THISANDFUTURE'
            except Unsure: key, sure = value, False
            changes.append((str(key), one))
        whole = [one for one in group if 'RECURRENCE-ID' not in one]; top = max((number(one, 'SEQUENCE') for one in whole), default=0)
        for one in newest([(text(one, 'DTSTART'), one) for one in whole if number(one, 'SEQUENCE') == top]): self.place(one, moved, ends, sure)
        for one in newest(changes): self.place(one, None, [], True)
    def place(self, one, moved, ends, sure):
        if text(one, 'STATUS').upper() == 'CANCELLED': return
        self.work.rule = 0; found = []
        try:
            if not sure or not moved and ('RRULE' in one or 'RDATE' in one): raise Unsure()
            start = self.single(one, 'DTSTART'); length = self.length(one, start); title = 'Private event' if text(one, 'CLASS').upper() in ('PRIVATE', 'CONFIDENTIAL') else words(text(one, 'SUMMARY')[:2000])
            for wall in self.starts(one, start, length, moved, ends) if moved else [start.wall]: self.work.step(); self.show(found, title, start, wall, length)
            if ends and min(said.instant() for said in ends) < self.end: self.unread += 1   # "this and all that follow" changed: the first one is shown, the rest can't be
        except Unsure: self.unread += self.near(one); return
        self.found += found
        if len(self.found) > MAX_EVENTS * 20: raise TooMuch()
    def single(self, one, name):
        if len(one.get(name, [])) != 1: raise Unsure()
        return when(*one[name][0], self.zones)
    def length(self, one, start):
        """(time on the clock, real seconds). A night shift from 10 to 6 stays that on the night the clocks change, like in calendar
        apps, although RFC 5545 would keep its 8 hours. A DURATION of "8 hours" does keep them."""
        if 'DTEND' in one:
            end = self.single(one, 'DTEND')
            if 'DURATION' in one or end.whole != start.whole: raise Unsure()
            same = end.zone is start.zone; size, seconds = (end.wall - start.wall, 0) if same else (0 * DAY, end.instant() - start.instant())
            if size < 0 * DAY or seconds < 0: raise Unsure()
            return max(DAY, size) if start.whole else size, seconds
        if 'DURATION' in one:
            got = re.fullmatch(r'\+?P(?:(\d{1,4})W|(?:(\d{1,5})D)?(?:T(?=\d)(?:(\d{1,5})H)?(?:(\d{1,6})M)?(?:(\d{1,8})S)?)?)', text(one, 'DURATION'), re.ASCII)
            if not got or not any(got.groups()): raise Unsure()
            weeks, days, hours, minutes, seconds = (int(part or 0) for part in got.groups()); seconds += hours * 3600 + minutes * 60; days += weeks * 7
            if start.whole and seconds: raise Unsure()
            return (max(1, days) * DAY, 0) if start.whole else (days * DAY, seconds)
        return (DAY if start.whole else 0 * DAY), 0
    def starts(self, one, start, length, moved, ends):
        """Every start of this event that can matter for these days."""
        if 'EXRULE' in one: raise Unsure()   # the old way to leave dates out
        out, found = Marks(), {start.wall}
        for params, value in one.get('EXDATE', []):
            for each in value.split(','):
                self.work.step()
                if each.strip(): out.add(when(params, each, self.zones))
        try: low = self.today - length[0] - (int(length[1] // 86400) + 3) * DAY
        except OverflowError: low = datetime.date.min
        for _, rule in one.get('RRULE', []): found.update(datetime.datetime.combine(day, start.wall.time()) for day in Rule(rule, start, self.zones).days(low, self.last + 2 * DAY, self.work))
        for params, value in one.get('RDATE', []):
            for each in value.split(','):
                self.work.step(); extra = when(params, each, self.zones)
                if extra.whole != start.whole: raise Unsure()
                if not extra.whole and extra.zone is not start.zone: extra.wall = self.moved_to(extra.instant(), start.zone)
                found.add(extra.wall)
        stop = min((said.instant() for said in ends), default=None)
        for wall in sorted(found):
            self.work.step()
            if out.hit(wall, start) or moved.hit(wall, start) or stop is not None and instant(wall, start.zone or self.home) >= stop: continue
            yield wall
    @staticmethod
    def moved_to(at, zone):
        """The same moment on the clock of another zone, if that clock shows it only once."""
        if isinstance(zone, FileZone): raise Unsure()
        try: wall = datetime.datetime.fromtimestamp(at, zone).replace(tzinfo=None)
        except (OverflowError, ValueError, OSError): raise Unsure() from None
        if instant(wall, zone) != at: raise Unsure()
        return wall
    def show(self, found, title, start, wall, length):
        """Adds one event if some of it is in these days."""
        try: later = wall + length[0]
        except OverflowError: raise Unsure() from None
        if start.whole:
            first, last = wall.date(), later.date() - DAY
            if first <= self.last and last >= self.today: found.append({'title': title, 'whole': True, 'from': None, 'to': None, 'first': first.toordinal() - EPOCH, 'last': last.toordinal() - EPOCH})
            return
        begin = instant(wall, start.zone); end = (instant(later, start.zone) if length[0] else begin) + length[1]
        if end < begin: end = begin + length[0].total_seconds()   # it begins in the hour the clocks skip
        if begin >= self.end or end < self.begin or end == self.begin and end > begin: return
        first, last = (datetime.datetime.fromtimestamp(at, self.home) for at in (begin, max(begin, end - 1)))
        found.append({'title': title, 'whole': False, 'from': int(begin * 1000), 'to': int(end * 1000), 'first': first.toordinal() - EPOCH, 'last': last.toordinal() - EPOCH})
    def near(self, one):
        """An event that can't be read counts only if it may matter for these days, going by the digits of its dates."""
        def digits(value):
            got = re.search(r'(\d{4})(\d\d)(\d\d)', value, re.ASCII)
            try: return got and datetime.date(*map(int, got.groups()))
            except ValueError: return None
        start = digits(text(one, 'DTSTART')); again = any(name in one for name in ('RRULE', 'RDATE'))
        if not start: return True
        if start > self.last + 2 * DAY and not 'RDATE' in one: return False
        if again: until = re.search(r'UNTIL=(\d{8})', text(one, 'RRULE'), re.I); until = until and digits(until.group(1)); return 'RDATE' in one or not until or until >= self.today - 40 * DAY
        end = digits(text(one, 'DTEND')); return 'DURATION' in one or (end or start) >= self.today - 2 * DAY
