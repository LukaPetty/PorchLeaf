"""Checks how calendar files are read: repeating events, time zones, clock changes, and files that are broken or mean harm.
   python3 tests/ics_test.py"""
import datetime, os, random, sys, time, unittest, zoneinfo
from pathlib import Path
from unittest import mock
sys.dont_write_bytecode = True; sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'server'))
import ics
from fakes import event, file

def read(said, now='2026-01-05 09:00', home='Europe/Paris', days=9):
    zone = home and zoneinfo.ZoneInfo(home); at = datetime.datetime.strptime(now, '%Y-%m-%d %H:%M')
    return ics.Reader(said if isinstance(said, bytes) else said.encode(), zone, days, (at.replace(tzinfo=zone) if zone else at).timestamp())
def day(number): return datetime.date.fromordinal(number + ics.EPOCH).strftime('%m-%d')
def says(got, home='Europe/Paris'):
    """What was found, as short words: 'Title 01-05 10:00-11:00', or 'Title 01-05..01-06' for whole days."""
    zone = home and zoneinfo.ZoneInfo(home); clock = lambda ms: datetime.datetime.fromtimestamp(ms / 1000, zone).strftime('%H:%M')
    return ['%s %s' % (one['title'], day(one['first']) + ('..' + day(one['last']) if one['last'] > one['first'] else '') + ('' if one['whole'] else ' %s-%s' % (clock(one['from']), clock(one['to'])))) for one in got.found]
def zone(name, *changes): return ['BEGIN:VTIMEZONE', 'TZID:' + name, *(line for kind, start, before, after, rule in changes for line in ('BEGIN:' + kind, 'DTSTART:' + start, 'TZOFFSETFROM:' + before, 'TZOFFSETTO:' + after, *([rule] if rule else []), 'END:' + kind)), 'END:VTIMEZONE']
PARIS = ('STANDARD', '16010101T030000', '+0200', '+0100', 'RRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=10'), ('DAYLIGHT', '16010101T020000', '+0100', '+0200', 'RRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=3')

class Times(unittest.TestCase):
    def one(self, start, end='', *more, zones=(), **where): return says(read(file(event('A', start, end, *more), more=zones), **where), where.get('home', 'Europe/Paris'))
    def test_every_kind_of_time(self):
        for start, end, want in ((':20260105T170000Z', ':20260105T180000Z', '18:00-19:00'), (':20260105T170000', ':20260105T180000', '17:00-18:00'), (';TZID=America/New_York:20260105T120000', ';TZID=America/New_York:20260105T130000', '18:00-19:00'),
            (';TZID="America/New_York":20260105T120000', '', '18:00-18:00'), (';TZID=Eastern Standard Time:20260105T120000', ';TZID=Tokyo Standard Time:20260106T030000', '18:00-19:00'), (';TZID=/example.org/2026/America/New_York:20260105T120000', '', '18:00-18:00'), (';X-NEW=1;TZID=Asia/Calcutta:20260105T120000', '', '07:30-07:30'),
            (';TZID=tzone://Microsoft/Utc:20260105T170000', '', '18:00-18:00'), (';VALUE=DATE-TIME:20260105T170000Z', '', '18:00-18:00'), (';TZID=UTC:20260105T170000', '', '18:00-18:00')): self.assertEqual(self.one(start, end), ['A 01-05 ' + want], start)
    def test_whole_days(self):
        for start, end, want in ((';VALUE=DATE:20260106', ';VALUE=DATE:20260107', '01-06'), (';VALUE=DATE:20260106', '', '01-06'), (':20260106', '', '01-06'), (';VALUE=DATE:20260106', ';VALUE=DATE:20260106', '01-06'), (';VALUE=DATE:20260101', ';VALUE=DATE:20260110', '01-01..01-09')):
            for home in ('Europe/Paris', 'Pacific/Auckland', 'America/Los_Angeles'): self.assertEqual(self.one(start, end, home=home), ['A ' + want], (start, home))
        self.assertEqual(self.one(';VALUE=DATE:20260106', '', 'DURATION:P2D'), ['A 01-06..01-07'])
    def test_which_days_count(self):
        """Today counts from midnight at home. An event that is still going on counts, and one that ended before midnight doesn't."""
        self.assertEqual(self.one(':20260104T220000', ':20260105T010000'), ['A 01-04..01-05 22:00-01:00']); self.assertEqual(self.one(':20260104T220000', ':20260105T000000'), []); self.assertEqual(self.one(':20260105T000000', ''), ['A 01-05 00:00-00:00']); self.assertEqual(self.one(';VALUE=DATE:20260104', ';VALUE=DATE:20260105'), [])
        self.assertEqual(self.one(':20260113T235900', ''), ['A 01-13 23:59-23:59']); self.assertEqual(self.one(':20260114T000000', ''), []); self.assertEqual(self.one(';VALUE=DATE:20260114', ''), []); self.assertEqual(self.one(':20260105T200000', ':20260106T000000'), ['A 01-05 20:00-00:00'])
        for now, want in (('2026-01-05 23:59', '01-05'), ('2026-01-06 00:00', None)): self.assertEqual(self.one(':20260105T100000', '', now=now), ['A %s 10:00-10:00' % want] if want else [])
    def test_the_file_describes_its_own_zone(self):
        for name in ('Customized Time Zone', 'tzone://Microsoft/Custom', '(UTC+01:00) Amsterdam, Berlin'):
            mine = zone(name, *PARIS)
            for start, want in (('20260105T100000', '01-05 10:00-10:00'), ('20260706T100000', '07-06 10:00-10:00'), ('20260329T023000', '03-29 03:30-03:30'), ('20261025T023000', '10-25 02:30-02:30')): self.assertEqual(self.one(';TZID=%s:%s' % ('"%s"' % name if ',' in name else name, start), '', zones=mine, now=start[:4] + '-' + start[4:6] + '-' + start[6:8] + ' 08:00'), ['A ' + want], (name, start))
    def test_a_zone_that_ended_its_summer_time(self):
        """The rules stop in 2010 and 2011. What counts is the last change, not the newest rule."""
        mine = zone('Old', ('STANDARD', '19801026T030000', '+0400', '+0300', 'RRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=10;UNTIL=20101031T000000Z'), ('DAYLIGHT', '19810329T020000', '+0300', '+0400', 'RRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=3;UNTIL=20100328T000000Z')); self.assertEqual(self.one(';TZID=Old:20260105T120000', '', zones=mine, home='UTC'), ['A 01-05 09:00-09:00'])
    def test_the_clocks_change(self):
        """A time that is skipped counts from before the change, and of one that comes twice it is the first."""
        self.assertEqual(self.one(':20260329T023000', ':20260329T030000', now='2026-03-29 01:00'), ['A 03-29 03:30-04:00']); self.assertEqual(self.one(':20261025T023000', '', now='2026-10-25 01:00', home='Europe/Paris'), ['A 10-25 02:30-02:30'])
        at = read(file(event('A', ':20261025T023000')), now='2026-10-25 01:00').found[0]['from'] / 1000; self.assertEqual(time.strftime('%H:%M', time.gmtime(at)), '00:30')
    def test_this_computers_own_zone(self):
        before = os.environ.get('TZ')
        try:
            for name in ('Europe/Paris', 'America/St_Johns', 'Asia/Kathmandu', 'Australia/Lord_Howe'):
                os.environ['TZ'] = name; time.tzset(); r = random.Random(name)
                for _ in range(60):
                    now = datetime.datetime(2026, 1, 1) + datetime.timedelta(hours=r.randint(0, 9000)); start = now + datetime.timedelta(days=r.randint(-9, 5), minutes=30 * r.randint(0, 48))
                    said = file(event('A', start.strftime(':%Y%m%dT%H%M%S'), (start + datetime.timedelta(hours=9)).strftime(':%Y%m%dT%H%M%S'), 'RRULE:FREQ=DAILY;INTERVAL=2'), event('B', now.strftime(';VALUE=DATE:%Y%m%d'))); a, b = (read(said, now.strftime('%Y-%m-%d %H:%M'), home) for home in (None, name)); self.assertEqual(a.found, b.found, (name, now, start)); self.assertTrue(a.found)
        finally:
            if before is None: del os.environ['TZ']
            else: os.environ['TZ'] = before
            time.tzset()

class Repeats(unittest.TestCase):
    def days(self, start, rule, now, *more, length=''): got = read(file(event('A', start, length, 'RRULE:' + rule, *more)), now + ' 08:00'); self.assertEqual(got.unread, 0, rule); return ' '.join(day(one['first']) for one in got.found)
    def test_rules(self):
        """Every expected line was worked out by hand with a wall calendar."""
        for start, rule, now, want in (
            ('20260101T100000', 'FREQ=DAILY', '2026-02-26', '02-26 02-27 02-28 03-01 03-02 03-03 03-04 03-05 03-06'), ('20260101T100000', 'FREQ=DAILY;INTERVAL=4', '2026-01-10', '01-13 01-17'), ('20260101T100000', 'FREQ=DAILY;COUNT=7', '2026-01-05', '01-05 01-06 01-07'), ('20260101T100000', 'FREQ=DAILY;UNTIL=20260106T090000Z', '2026-01-05', '01-05 01-06'), ('20260101T100000', 'FREQ=DAILY;UNTIL=20260106T085959Z', '2026-01-05', '01-05'),
            ('20260101T100000', 'FREQ=DAILY;UNTIL=20260106', '2026-01-05', '01-05 01-06'), ('20260101T100000', 'FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR', '2026-01-09', '01-09 01-12 01-13 01-14 01-15 01-16'), ('20250601T100000', 'FREQ=DAILY;BYMONTH=1,6', '2026-01-29', '01-29 01-30 01-31'),
            ('20260106T100000', 'FREQ=WEEKLY', '2026-03-01', '03-03'), ('20260106T100000', 'FREQ=WEEKLY;INTERVAL=2;BYDAY=TU,TH', '2026-01-08', '01-08'), ('20260106T100000', 'FREQ=WEEKLY;INTERVAL=2;BYDAY=TU,TH', '2026-01-18', '01-20 01-22'),
            ('19970805T090000', 'FREQ=WEEKLY;INTERVAL=2;COUNT=4;BYDAY=TU,SU;WKST=MO', '1997-08-05', '08-05 08-10'), ('19970805T090000', 'FREQ=WEEKLY;INTERVAL=2;COUNT=4;BYDAY=TU,SU;WKST=MO', '1997-08-17', '08-19 08-24'), ('19970805T090000', 'FREQ=WEEKLY;INTERVAL=2;COUNT=4;BYDAY=TU,SU;WKST=SU', '1997-08-15', '08-17 08-19'),
            ('20260113T100000', 'FREQ=MONTHLY;BYDAY=2TU', '2026-02-05', '02-10'), ('20260130T100000', 'FREQ=MONTHLY;BYDAY=-1FR', '2026-02-25', '02-27'), ('20260131T100000', 'FREQ=MONTHLY', '2026-02-24', ''), ('20260131T100000', 'FREQ=MONTHLY', '2026-03-25', '03-31'), ('20260131T100000', 'FREQ=MONTHLY;BYMONTHDAY=-1', '2026-02-24', '02-28'), ('20260115T100000', 'FREQ=MONTHLY;INTERVAL=3;BYMONTHDAY=1,15', '2026-04-10', '04-15'),
            ('20260130T100000', 'FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1', '2026-02-25', '02-27'), ('20260213T100000', 'FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13', '2026-03-10', '03-13'), ('20260213T100000', 'FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13', '2026-04-10', ''),
            ('20240229T100000', 'FREQ=YEARLY', '2026-02-25', ''), ('20240229T100000', 'FREQ=YEARLY', '2028-02-25', '02-29'), ('20251127T100000', 'FREQ=YEARLY;BYMONTH=11;BYDAY=4TH', '2026-11-20', '11-26'), ('16040704T100000', 'FREQ=YEARLY', '2026-07-01', '07-04'), ('20250101T100000', 'FREQ=YEARLY;BYDAY=1WE', '2026-01-05', '01-07'), ('20250315T100000', 'FREQ=YEARLY;BYMONTH=3,9;BYMONTHDAY=15', '2026-09-10', '09-15'),
            ('20260105T100000', 'FREQ=WEEKLY;BYDAY=MO;BYHOUR=10;BYMINUTE=0', '2026-01-12', '01-12 01-19')): self.assertEqual(self.days(';TZID=Europe/Paris:' + start, rule, now), want, (rule, now))
    def test_a_repeating_whole_day(self): self.assertEqual(self.days(';VALUE=DATE:20250110', 'FREQ=WEEKLY;UNTIL=20260109', '2026-01-05'), '01-09'); self.assertEqual(self.days(';VALUE=DATE:20250110', 'FREQ=WEEKLY;UNTIL=20260108T230000Z', '2026-01-05'), ''); self.assertEqual(self.days(';VALUE=DATE:20250102', 'FREQ=WEEKLY', '2026-01-05', length=';VALUE=DATE:20250106'), '01-08')
    def test_a_long_event_that_began_before(self): self.assertEqual(self.days(';VALUE=DATE:20251226', 'FREQ=MONTHLY', '2026-01-05', length=';VALUE=DATE:20260106'), '12-26')
    def test_the_hour_stays_when_the_clocks_change(self):
        """10:00 in New York is 15:00 in Paris in the weeks between the two changes, and 16:00 in the others."""
        got = read(file(event('A', ';TZID=America/New_York:20260102T100000', ';TZID=America/New_York:20260102T110000', 'RRULE:FREQ=DAILY')), '2026-03-05 08:00'); self.assertEqual([one[-11:-6] for one in says(got)], ['16:00'] * 3 + ['15:00'] * 6)
    def test_a_night_shift_on_the_night_the_clocks_change(self):
        for more, want in ((('DTEND;TZID=Europe/Paris:20260103T060000',), '22:00-06:00'), (('DURATION:PT8H',), '22:00-07:00')): got = says(read(file(event('A', ';TZID=Europe/Paris:20260102T220000', '', *more, 'RRULE:FREQ=DAILY')), '2026-03-28 12:00')); self.assertEqual((got[1], got[2][-11:]), ('A 03-28..03-29 ' + want, '22:00-06:00'))
    def test_left_out_moved_and_called_off(self):
        a = event('A', ';TZID=Europe/Paris:20260105T100000', ';TZID=Europe/Paris:20260105T110000', 'RRULE:FREQ=DAILY;COUNT=8', 'EXDATE;TZID=Europe/Paris:20260106T100000,20260107T100000', 'EXDATE:20260108T090000Z', 'RDATE;TZID=Europe/Paris:20260107T150000', uid='u')
        moved = event('A, moved', ';TZID=Europe/Paris:20260110T180000', '', 'RECURRENCE-ID;TZID=Europe/Paris:20260109T100000', uid='u'); older = event('An older version', ':20260110T010000', '', 'RECURRENCE-ID:20260109T090000Z', 'SEQUENCE:0', uid='u'); off = event('A', ':20260110T100000', '', 'RECURRENCE-ID;TZID=America/New_York:20260110T040000', 'STATUS:CANCELLED', uid='u')
        want = ['A 01-05 10:00-11:00', 'A 01-07 15:00-16:00', 'A, moved 01-10 18:00-18:00', 'A 01-11 10:00-11:00', 'A 01-12 10:00-11:00']
        for order in ((a, older, moved, off), (off, moved, a)):
            order = [one[:-1] + ['SEQUENCE:3', 'END:VEVENT'] if 'SUMMARY:A, moved' in one else one for one in order]; got = read(file(*order)); self.assertEqual((says(got), got.unread), (want, 0))
    def test_moved_into_these_days_from_far_away(self): got = read(file(event('A', ':20250601T100000', '', 'RRULE:FREQ=YEARLY', uid='u'), event('A', ':20260106T100000', '', 'RECURRENCE-ID:20250601T080000Z', uid='u'))); self.assertEqual(says(got), ['A 01-06 10:00-10:00'])
    def test_a_whole_day_moved(self): got = read(file(event('A', ';VALUE=DATE:20260101', '', 'RRULE:FREQ=WEEKLY', 'EXDATE;VALUE=DATE:20260115', uid='u'), event('A', ';VALUE=DATE:20260109', '', 'RECURRENCE-ID;VALUE=DATE:20260108', uid='u'))); self.assertEqual(says(got), ['A 01-09'])
    def test_this_and_all_that_follow(self): got = read(file(event('A', ':20260101T100000', '', 'RRULE:FREQ=DAILY', uid='u'), event('A', ':20260107T120000', '', 'RECURRENCE-ID;RANGE=THISANDFUTURE:20260107T100000', uid='u'))); self.assertEqual((says(got), got.unread), (['A 01-05 10:00-10:00', 'A 01-06 10:00-10:00', 'A 01-07 12:00-12:00'], 1))
    def test_called_off_and_newer_versions(self): got = read(file(event('A', ':20260105T100000', '', 'STATUS:CANCELLED'), event('B', ':20260105T100000', '', 'SEQUENCE:1', uid='b'), event('B, new', ':20260106T100000', '', 'SEQUENCE:2', uid='b'))); self.assertEqual(says(got), ['B, new 01-06 10:00-10:00'])
    def test_starting_where_the_rule_does_not(self):
        """The first day always counts. With a number of times, nobody agrees which ones those are."""
        self.assertEqual(self.days(':20260106T100000', 'FREQ=WEEKLY;BYDAY=TH', '2026-01-05'), '01-06 01-08'); got = read(file(event('A', ':20260106T100000', '', 'RRULE:FREQ=WEEKLY;BYDAY=TH;COUNT=3'))); self.assertEqual((got.found, got.unread), ([], 1))

class Unsure(unittest.TestCase):
    """What can't be read for sure is counted and never shown."""
    def test_nothing_is_guessed(self):
        at, daily = ':20260105T100000', 'RRULE:FREQ=DAILY;'
        for lines in ((';TZID=Nowhere/Land:20260105T100000',), (';TZID=localtime:20260105T100000',), (';TZID=../../etc/passwd:20260105T100000',), (':20261305T100000',), (':2026-01-05T10:00:00',), (':20260105T250000',), (':20260105T100000+0100',), (':tomorrow',), (';VALUE=DATE:20260105T100000',), (';VALUE=PERIOD:20260105T100000Z/PT1H',), (at, ':20260105T090000'), (at, ';VALUE=DATE:20260106'), (at, ';TZID=Nowhere:20260105T110000'), (at, ':20260105T110000', 'DURATION:PT1H'),
            (at, '', 'DTSTART:20260106T100000'), (at, '', 'DURATION:-PT1H'), (at, '', 'DURATION:PT'), (at, '', 'DURATION:P'), (at, '', 'DURATION:1H'), (';VALUE=DATE:20260105', '', 'DURATION:PT4H'), (at, '', 'RRULE:FREQ=HOURLY'), (at, '', 'RRULE:FREQ=SECONDLY'), (at, '', 'RRULE:'), (at, '', 'RRULE:FREQ=OFTEN'), (at, '', daily + 'INTERVAL=0'), (at, '', daily + 'INTERVAL=-1'), (at, '', daily + 'COUNT=0'), (at, '', daily + 'COUNT=3;UNTIL=20260110T000000Z'), (at, '', daily + 'BYHOUR=9,17'), (at, '', daily + 'BYWEEKNO=2'), (at, '', daily + 'BYYEARDAY=5'), (at, '', daily + 'RSCALE=CHINESE'), (at, '', daily + 'FREQ=WEEKLY'),
            (at, '', daily + 'BYDAY=1MO'), (at, '', daily + 'BYDAY=XX'), (at, '', daily + 'BYDAY='), (at, '', 'RRULE:FREQ=MONTHLY;BYDAY=0MO'), (at, '', 'RRULE:FREQ=MONTHLY;BYDAY=1MO;BYMONTHDAY=5'), (at, '', 'RRULE:FREQ=WEEKLY;BYMONTHDAY=5'), (at, '', 'RRULE:FREQ=MONTHLY;BYMONTHDAY=32'), (at, '', 'RRULE:FREQ=MONTHLY;BYMONTHDAY=0'), (at, '', 'RRULE:FREQ=YEARLY;BYMONTH=13'), (at, '', daily + 'UNTIL=soon'), (at, '', daily + 'WKST=XX'), (at, '', daily + 'BYSETPOS=1'), (at, '', daily, 'EXRULE:FREQ=WEEKLY'), (at, '', daily, 'EXDATE;TZID=Nowhere:20260106T100000'), (at, '', daily, 'EXDATE:rubbish'), (at, '', daily, 'RDATE;VALUE=PERIOD:20260106T100000Z/PT1H'), (at, '', daily, 'RDATE;VALUE=DATE:20260106')):
            got = read(file(event('A', *lines), event('B', ':20260105T120000'))); self.assertEqual((says(got), got.unread), (['B 01-05 12:00-12:00'], 1), lines)
    def test_names_that_are_no_place(self):
        for name in ('Factory', 'localtime', '../../etc/localtime', 'posixrules'): self.assertEqual(read(file(event('A', ';TZID=%s:20260105T100000' % name))).unread, 1, name)
    def test_no_start_at_all(self): got = read(file(['BEGIN:VEVENT', 'SUMMARY:A', 'END:VEVENT'])); self.assertEqual((got.found, got.unread), ([], 1))
    def test_a_change_to_an_unknown_day_makes_the_series_unsure(self): got = read(file(event('A', ':20260105T100000', '', 'RRULE:FREQ=DAILY', uid='u'), event('A2', ':20260106T120000', '', 'RECURRENCE-ID;TZID=Nowhere:20260106T100000', uid='u'))); self.assertEqual((says(got), got.unread), (['A2 01-06 12:00-12:00'], 1))
    def test_an_unreadable_change_still_takes_the_old_time_away(self): got = read(file(event('A', ':20260105T100000', '', 'RRULE:FREQ=DAILY;COUNT=2', uid='u'), event('A2', ';TZID=Nowhere:20260106T120000', '', 'RECURRENCE-ID:20260106T100000', uid='u'))); self.assertEqual((says(got), got.unread), (['A 01-05 10:00-10:00'], 1))
    def test_what_is_long_over_does_not_count(self): got = read(file(event('A', ';TZID=Nowhere:20150105T100000', ';TZID=Nowhere:20150105T110000'), event('B', ';TZID=Nowhere:20150105T100000', '', 'RRULE:FREQ=DAILY;UNTIL=20160101T000000Z'), event('C', ';TZID=Nowhere:20280105T100000'))); self.assertEqual((got.found, got.unread), ([], 0))
    def test_a_broken_zone_only_matters_when_it_is_used(self):
        broken = zone('Odd', ('STANDARD', '19700101T000000', '+0100', 'later', '')); got = read(file(event('A', ':20260105T100000'), more=broken)); self.assertEqual((len(got.found), got.unread), (1, 0)); got = read(file(event('A', ';TZID=Odd:20260105T100000'), more=broken)); self.assertEqual((len(got.found), got.unread), (0, 1))

class Outside(unittest.TestCase):
    """The file comes from outside."""
    def test_only_titles_and_times_are_kept(self):
        got = read(file(event('Lunch\\, then a walk\\nat noon', ':20260105T120000'), event('Dentist', ':20260105T130000', '', 'CLASS:PRIVATE'), event('Talk', ':20260105T140000', '', 'CLASS:confidential'))); self.assertEqual([one['title'] for one in got.found], ['Lunch, then a walk at noon', 'Private event', 'Private event']); self.assertEqual(set(got.found[0]), {'title', 'whole', 'from', 'to', 'first', 'last'}); self.assertNotIn('hidden', repr(got.found))
    def test_long_lines_and_line_ends(self):
        said = file(event('Ein sehr schöner Tag', ':20260105T120000')); folded = said.encode().replace('schöner'.encode(), 'sch\xc3'.encode('latin-1') + b'\r\n \xb6ner')
        for raw in (folded, folded.replace(b'\r\n', b'\n'), b'\xef\xbb\xbf' + folded, folded.replace(b'\r\n ', b'\r\n\t'), folded + b'\r\n\r\n', said.replace('SUMMARY', 'summary').encode()): self.assertEqual(says(read(raw)), ['Ein sehr schöner Tag 01-05 12:00-12:00'])
    def test_not_a_calendar(self):
        good = file(event('A', ':20260105T120000'))
        for said in ('', '<!DOCTYPE html><title>Sign in</title>', '{"error": 1}', good[:-20], good.replace('END:VEVENT', ''), good.replace('BEGIN:VCALENDAR', ''), 'BEGIN:VEVENT\nEND:VEVENT', 'x' + good, '\x00' * 5000, 'BEGIN:VCALENDAR\n' * 50, good + 'more'):
            with self.assertRaises(ics.NotACalendar, msg=said[:40]): read(said)
        self.assertEqual(read(b'BEGIN:VCALENDAR\nEND:VCALENDAR').found, [])
    def test_every_loop_ends(self):
        began = time.monotonic(); far = 'RRULE:FREQ=DAILY;COUNT=9999999'
        for said in (file(event('A', ':00010101T100000', '', far)), file(event('A', ':20260105T100000', '', 'RRULE:FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30')), file(event('A', ':20260105T100000', '', 'RRULE:FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30;COUNT=5')), file(event('A', ':20260105T100000', '', 'RRULE:FREQ=MONTHLY;INTERVAL=9999999')), file(event('A', ':99991231T100000', ':99991231T110000', 'RRULE:FREQ=DAILY')), file(event('A', ':00010101T000000', '', 'DURATION:P99999D')), file(event('A', ':20260105T100000', '', 'DURATION:P9999W', 'RRULE:FREQ=DAILY'))): read(said)
        with self.assertRaises(ics.TooMuch): read(file(*(event('A%d' % n, ':10000101T100000', '', far) for n in range(3000))))
        with self.assertRaises(ics.TooMuch): read(file(*(event('A', ':20260105T100000', '', 'RRULE:FREQ=DAILY', uid='%d' % n) for n in range(9000))))
        self.assertLess(time.monotonic() - began, 60)
    def test_one_endless_event_does_not_hide_the_others(self): got = read(file(event('A', ':10000101T100000', '', 'RRULE:FREQ=DAILY;COUNT=9999999'), event('B', ':20260105T100000'))); self.assertEqual((says(got), got.unread), (['B 01-05 10:00-10:00'], 1))
    def test_work_that_hides_in_long_lines(self):
        began = time.monotonic(); stamp = lambda n: '%04d%02d%02dT%02d0000' % (1970 + n % 50, n // 50 % 12 + 1, n % 28 + 1, n % 24)
        for rule in ('FREQ=MONTHLY;COUNT=9000;BYDAY=MO,TU;BYSETPOS=' + '1,' * 500000 + '1', 'FREQ=YEARLY;BYDAY=' + 'MO,' * 900000 + 'MO'): self.assertEqual(read(file(event('A', ':20000103T100000', '', 'RRULE:' + rule))).unread, 1)
        long = zone('Mine', ('STANDARD', '20000101T000000', '+0100', '+0100', 'RDATE:' + ','.join(map(stamp, range(90000)))))
        self.assertEqual(read(file(event('A', ';TZID=Mine:20260105T100000'), more=long)).unread, 1); self.assertLess(time.monotonic() - began, 5)
        with mock.patch.object(ics, 'READ_LASTS', 2), self.assertRaises(ics.TooMuch): read(file(*(event('A', ':' + stamp(n), '', *more, uid='u') for n in range(6000) for more in ([], ['RECURRENCE-ID;RANGE=THISANDFUTURE:' + stamp(n)]))))
        self.assertLess(time.monotonic() - began, 15)
    def test_the_time_for_one_file_ends(self):
        with mock.patch.object(ics, 'READ_LASTS', 0), self.assertRaises(ics.TooMuch): read(file(event('A', ':20260105T100000')))
    def test_only_so_many_events(self): got = read(file(*(event('A%03d' % n, ':20260105T%02d%02d00' % (n // 60, n % 60)) for n in range(400)))); self.assertEqual((len(got.found), got.more, got.found[0]['title'], got.found[-1]['title']), (300, True, 'A000', 'A299'))
    def test_a_big_real_one_is_quick(self): began = time.monotonic(); got = read(file(*(event('A%d' % n, ':20%02d%02d%02dT100000Z' % (n % 26, n % 12 + 1, n % 28 + 1), '', *(['RRULE:FREQ=WEEKLY'] if n % 50 == 0 else [])) for n in range(12000)))); self.assertTrue(got.found); self.assertLess(time.monotonic() - began, 8)
    def test_rubbish_never_breaks_it(self):
        good = file(event('A', ';TZID=Mine:20260105T100000', ':20260105T100000Z', 'RRULE:FREQ=MONTHLY;BYDAY=1MO;UNTIL=20270101T000000Z', 'EXDATE:20260106T100000Z', uid='u'), event('B', ':20260106T100000', '', 'RECURRENCE-ID:20260105T100000', uid='u'), more=zone('Mine', *PARIS)); r = random.Random(4)
        for _ in range(3000):
            raw = bytearray(good.encode())
            for _ in range(r.randint(1, 6)): at = r.randrange(len(raw)); raw[at:at + r.choice((0, 1, 1, 9))] = r.choice((b'', b':', b';', b',', b'"', b'=', b'\n', b'0', b'9999999', b'\xff', b'Z', b'-', b'BEGIN:VEVENT\n'))
            try: got = read(bytes(raw))
            except (ics.NotACalendar, ics.TooMuch): continue
            for one in got.found: self.assertLessEqual(one['first'], one['last'])
if __name__ == '__main__': unittest.main()
