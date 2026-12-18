"""Checks for the Interstate 75 W flight board's software (board/i75w), run on a computer with ordinary Python 3:

    python3 -I tools/board_i75w_test.py

The hardware parts (the panels, Wi-Fi, the buttons) only run on the board itself. Everything they decide with is in
sky/logic.py, sky/updater.py and sky/web.py, which these checks run directly; startup.py's update swap and the
updater's clearing are run against a stand-in drive in a temporary folder, and the screen and setup code against
stand-ins for Pimoroni's modules.
"""
import ast
import io
import json
import os
import re
import py_compile
import socket
import sys
import tempfile
import threading
import time
import types

sys.dont_write_bytecode = True   # leave no compiled files in board/i75w
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', 'board', 'i75w'))
sys.path.insert(0, ROOT)

from sky import logic, updater, web   # noqa: E402

errors = []


def check(ok, what):
    print(('ok    ' if ok else 'FAIL  ') + what)
    if not ok:
        errors.append(what)


def plane(hexid='a1', flight='DAL1234', miles=1.0, alt=5000, ground=False, t='B738'):
    return {'hex': hexid, 'flight': flight, 'type': t, 'reg': 'N123', 'alt': None if ground else alt,
            'ground': ground, 'speed': 250, 'lat': 0, 'lon': 0, 'miles': miles}


# ---------- every file compiles ----------
for folder, _, names in os.walk(ROOT):
    for n in names:
        if n.endswith('.py'):
            p = os.path.join(folder, n)
            try:
                py_compile.compile(p, cfile=os.path.join(tempfile.gettempdir(), 'board_check.pyc'), doraise=True)
                ok = True
            except py_compile.PyCompileError:
                ok = False
            check(ok, 'compiles: ' + os.path.relpath(p, ROOT))
for n in sorted(os.listdir(os.path.join(ROOT, '..', 'i75w_tests'))):
    if n.endswith('.py'):
        try:
            py_compile.compile(os.path.join(ROOT, '..', 'i75w_tests', n),
                               cfile=os.path.join(tempfile.gettempdir(), 'board_check.pyc'), doraise=True)
            ok = True
        except py_compile.PyCompileError:
            ok = False
        check(ok, 'compiles: i75w_tests/' + n)

# ---------- reading flights ----------
home = (28.5384, -81.3789)   # Orlando
data = {'ac': [
    {'hex': 'AB12CD', 'flight': 'DAL1234 ', 't': 'B738', 'r': 'N801DZ', 'alt_baro': 4200, 'gs': 230.4,
     'lat': 28.55, 'lon': -81.38},
    {'hex': 'ab0001', 'flight': 'N172SP', 't': 'C172', 'alt_baro': 'ground', 'lat': 28.539, 'lon': -81.379},
    {'hex': 'ab0002', 'flight': 'AAL99', 'alt_baro': 35000, 'lat': 28.6, 'lon': -81.3},
    {'hex': 'ab0004', 'flight': 'JBU1', 'alt_baro': 9000, 'lat': 28.75, 'lon': -81.3},
    {'hex': 'ab0003', 'flight': '<b>x', 'lat': 'bad', 'lon': -81.3},
    {'flight': 'NOHEX', 'lat': 28.6, 'lon': -81.3},
]}
ps = logic.planes_from(data, *home)
check([p['hex'] for p in ps] == ['ab0001', 'ab12cd', 'ab0002', 'ab0004'], 'flights are read closest first, bad rows skipped')
check(ps[1]['flight'] == 'DAL1234' and ps[1]['miles'] < 1.0, 'callsign trimmed and distance worked out')
check(ps[0]['ground'] and ps[0]['alt'] is None, 'an aircraft on the ground has no height')
check(logic.planes_from({'aircraft': data['ac']}, *home) == ps, "an antenna's list reads the same way")
stale = {'ac': [{'hex': 'abc123', 'lat': home[0], 'lon': home[1], 'alt_baro': 3000, 'seen_pos': 300},
                 {'hex': 'abc124', 'lat': home[0], 'lon': home[1], 'alt_baro': 3000, 'seen_pos': 2.5}]}
check([p['hex'] for p in logic.planes_from(stale, *home)] == ['abc124'],
      'an aircraft whose position is minutes old is left out, so it cannot hold the overhead screen')
check(logic.planes_from('nonsense', *home) == [] and logic.planes_from({'ac': 5}, *home) == [], 'junk is ignored')
check([p['hex'] for p in logic.nearby(ps)] == ['ab12cd', 'ab0002'], 'nearby skips the ground and beyond 10 miles')
check(abs(logic.miles_between(28.4312, -81.3081, 33.6407, -84.4277) - 404) < 5, 'MCO to ATL is about 404 miles')

# ---------- a flight overhead ----------
o = logic.Overhead()
low = plane('a1', miles=2.0, alt=3000)
check(o.update(0, [low])['hex'] == 'a1', 'a low flight within 3 miles takes over')
check(o.update(5, [plane('a2', miles=0.5, alt=2000), plane('a1', miles=2.5, alt=3200)])['hex'] == 'a1',
      'it keeps the screen while another comes closer')
check(o.update(10, [plane('a1', miles=4.0, alt=3500)])['hex'] == 'a1', 'it stays for at least 20 seconds')
check(o.update(21, [plane('a1', miles=4.0, alt=3500)]) is None, 'it lets go once it has left and 20 seconds passed')
check(o.update(22, [plane('a3', miles=2.9, alt=12500)]) is None, 'above 12,000 feet is not overhead')
check(o.update(23, [plane('a4', miles=3.2, alt=2000)]) is None, 'beyond 3 miles is not overhead')
check(o.update(24, [plane('a5', miles=1.0, ground=True)]) is None, 'on the ground is not overhead')
o2 = logic.Overhead()
o2.update(0, [plane('b1', miles=1, alt=2000)])
check(o2.update(40, [plane('b1', miles=2.9, alt=11000)])['hex'] == 'b1', 'it keeps the screen while still overhead')
check(o2.update(41, []) is None, 'when it drops out of the data after 20 seconds it lets go')

# ---------- what a flight card says ----------
d = plane('c1', 'DAL1234', alt=12345)
top, second = logic.flight_lines(d, 'MCO>ATL', 0)
check(top == 'DL1234' + ' ' * 11 + 'B738' and len(top) == 21, 'first line: flight number left, type right')
check(second == 'MCO>ATL', 'second line starts with the route')
check(logic.flight_lines(d, 'MCO>ATL', 1)[1] == '12,300 ft' + ' ' * 6 + '250 kt', 'then height and speed')
check(logic.flight_lines(d, '', 0)[1] == 'Delta', 'with no route it shows the airline name')
g = plane('c2', 'N172SP', t='C172')
check(logic.flight_name(g) == 'N172SP' and logic.colour_of(g) == logic.PLAIN, 'a private plane keeps its callsign')
check(logic.flight_name(plane('c3', '')) == 'N123', 'no callsign: the tail number')
check(logic.flight_name(plane('c4', 'EJA567')) == 'EJA567', 'an airline with no two-letter code keeps its callsign')
check(logic.thousands(1234567) == '1,234,567' and logic.thousands(999) == '999', 'thousands separators')
check(logic.route_text({'_airports': [{'iata': 'MCO'}, {'iata': 'ATL'}]}) == 'MCO>ATL', 'a route reads MCO>ATL')
check(logic.route_text({'_airports': [{'icao': 'KORL'}, {'iata': 'tpa'}]}) == 'KORL>TPA', 'ICAO code when no IATA')
check(logic.route_text({'_airports': [{'iata': 'MCO'}, {'iata': 'MCO'}]}) == '', 'a route back to the same airport')
check(logic.route_text({'_airports': [{'iata': 'MCO'}, {'iata': 'ATL'}], 'plausible': False}) == '',
      'a route the service doubts is not shown')

# ---------- the apps taking turns ----------
r = logic.Rotation(card_seconds=6, screen_seconds=8)
two = [plane('d1'), plane('d2')]
seen = []
t = 0
while t < 80:
    f = r.frame(t, two, True)
    if not seen or seen[-1][0] != f:
        seen.append((f, t))
    t += 1
check([x[0] for x in seen[:5]] == [('flight', 0), ('flight', 1), ('weather', 0), ('clock', 0), ('flight', 0)] and
      [x[1] for x in seen[:5]] == [0, 6, 12, 20, 28], 'turns: each nearby flight, then weather, then the clock')
r = logic.Rotation(card_seconds=5, screen_seconds=5)
seen = []
for t in range(0, 200):
    f = r.frame(t, two[:1], ('weather', 'forecast', 'cities'))
    if not seen or seen[-1] != f:
        seen.append(f)
check(seen[:6] == [('flight', 0), ('weather', 0), ('forecast', 0), ('cities', 0), ('clock', 0), ('flight', 0)],
      'with everything to show: flights, weather now, the next days, the cities, the clock')
r = logic.Rotation(card_seconds=5, screen_seconds=5)
r.city_count = 10
seen = []
for t in range(0, 120):
    f = r.frame(t, [], ('weather', 'cities'))
    if not seen or seen[-1][0] != f:
        seen.append((f, t))
check([f for f, t in seen[:4]] == [('weather', 0), ('cities', 0), ('clock', 0), ('weather', 0)] and
      seen[2][1] - seen[1][1] == logic.city_seconds(10, 5) == 48,
      'local weather first, then the cities, which stay up while ten of them scroll by, then the clock')
check(logic.city_seconds(3, 8) == 8 and logic.city_seconds(0, 8) == 8, 'three cities or fewer show for the usual time')
r = logic.Rotation(card_seconds=5, screen_seconds=5)
r.city_count = 10
early = [r.frame(t, [], ('weather', 'cities')) for t in range(0, 9)]
mid = r.frame(9, two[:1], ('weather', 'cities'))
after = [r.frame(t, two[:1], ('weather', 'cities')) for t in range(10, 30)]
check(early[0] == ('weather', 0) and early[-1] == ('cities', 0) and mid == ('flight', 0) and
      ('cities', 0) in after and after.count(('flight', 0)) < 6,
      'a flight that turns up mid-round takes the screen at once, then the round goes on')
check(logic.city_scroll(3, 60000) == 0 and logic.city_scroll(10, 2000) == 0 and logic.city_scroll(10, 4000) == 5 and
      logic.city_scroll(10, 7200) == 21 and logic.city_scroll(10, 999999) == 210 and
      logic.city_scroll(4, (logic.CITY_PAUSE + 1) * 1000) < logic.city_scroll(4, (logic.CITY_PAUSE + 2) * 1000),
      'more than three cities hold still at the top, then scroll up five lights a second, once round the list')
spots = [logic.ball_spot(i) for i in range(logic.WAIT_STEPS)]
check(len(set(spots)) == logic.WAIT_STEPS and logic.ball_spot(logic.WAIT_STEPS) == spots[0] and
      all(0 <= x - 1 and x + 1 < 40 and 0 <= y - 1 and y + 1 < 40 for x, y, _ in spots),
      'the collar ball has twelve places round the collar, all inside the puppy, and comes back round')
check([b for _, _, b in spots] == [False] * 7 + [True] * 5 and spots[0][0] > 30 and spots[6][0] < 10,
      'the ball goes round the front of the collar, then behind the neck')
r2 = logic.Rotation()
check(r2.frame(0, [], False) == ('clock', 0), 'with no flights and no weather the clock shows')
r3 = logic.Rotation(card_seconds=6)
r3.frame(0, two, True)
r3.frame(6, two, True)
check(r3.frame(7, two[:1], True) == ('flight', 1) and r3.plane_now(two[:1])['hex'] == two[1]['hex'] and
      r3.frame(11, [two[1]], True) == ('flight', 1),
      'a flight card keeps its own flight for its whole time, even when the list changes under it (NetJets blink)')
r3 = logic.Rotation(card_seconds=6)
r3.frame(0, two, True)
check(r3.frame(6, two[:1], True) == ('weather', 0), 'a planned flight that has gone is skipped at once')
r4 = logic.Rotation(card_seconds=5, screen_seconds=8)
r4.frame(0, [], True)
check(r4.frame(2, two[:1], True) == ('weather', 0) and r4.frame(4, two[:1], True) == ('flight', 0),
      'a flight that turns up waits until the screen showing has been up a few seconds')
r4 = logic.Rotation(card_seconds=1, screen_seconds=1, credit_seconds=1)
kinds = [r4.frame(t, [], True)[0] for t in range(200)]
check('credit' not in kinds, 'the board shows no credit screen (the credits are on the settings page)')

# ---------- time ----------
check(logic.http_date('Sun, 22 Nov 2026 15:04:05 GMT') == 1795359845, 'reads the Date a web server sends')
check(logic.ntp_seconds(bytes(40) + (1795359845 + 2208988800).to_bytes(4, 'big') + bytes(4)) == 1795359845 and
      logic.ntp_seconds(b'') is None and logic.ntp_seconds(bytes(48)) is None, 'reads a time server\'s answer')
check(logic.fail_words(OSError(-2)) == "Can't find server" and logic.fail_words(OSError(110)) == 'Timed out' and
      logic.fail_words(OSError(-30592)) == 'Secure link failed' and logic.fail_words(MemoryError()) == 'Out of memory'
      and logic.fail_words(ValueError('x')) == 'Answer unreadable' and logic.fail_words(OSError(5)) == 'Network error 5'
      and len(logic.fail_words(OSError('a very long reason for no answer at all'))) <= 20,
      'says in a few words why the internet did not answer')
check(logic.fail_words(OSError(12)) == 'Out of memory' and logic.fail_words(OSError(-32512)) == 'Out of memory',
      'a failed memory request inside the secure link counts as out of memory')
check(logic.internet_words('', 5) == 'Internet: answering.' and
      logic.internet_words('Timed out', 190) == 'Internet: no answer for 3 minutes (Timed out).' and
      logic.internet_words('Timed out', 20) == 'Internet: no answer for under a minute (Timed out).',
      'the settings page says how the internet is answering')
check(not logic.flip_on({}) and logic.flip_on({'flip': True}) and not logic.flip_on(None),
      'the plain clock unless the flip clock is picked')
check(logic.http_date('garbage') is None and logic.http_date('') is None, 'a bad Date is ignored')
check(logic.civil_from_days(logic.days_from_civil(2024, 2, 29)) == (2024, 2, 29), 'dates convert both ways')
check(logic.nth_sunday(2026, 3, 2) == 8 and logic.nth_sunday(2026, 11, 1) == 1, 'daylight time 2026: Mar 8, Nov 1')
ny = 'America/New_York'
before = logic.days_from_civil(2026, 3, 8) * 86400 + 6 * 3600 + 59 * 60     # 1:59 AM EST
after = logic.days_from_civil(2026, 3, 8) * 86400 + 7 * 3600                # 3:00 AM EDT
check(logic.utc_offset(before, ny) == -5 * 3600 and logic.utc_offset(after, ny) == -4 * 3600,
      'clocks spring forward at 2 AM on the second Sunday in March')
fall = logic.days_from_civil(2026, 11, 1) * 86400 + 6 * 3600 - 1            # 1:59:59 AM EDT
check(logic.utc_offset(fall, ny) == -4 * 3600 and logic.utc_offset(fall + 1, ny) == -5 * 3600,
      'and fall back at 2 AM on the first Sunday in November')
check(logic.utc_offset(after, 'America/Phoenix') == -7 * 3600, 'Arizona keeps standard time')
check(logic.utc_offset(after, 'America/Indiana/Indianapolis') == -4 * 3600, 'Indiana zones go by their prefix')
check(logic.utc_offset(after + 2 * 3600, 'America/Indiana/Knox') == -5 * 3600 and
      logic.utc_offset(after, 'America/Indiana/Knox') == -6 * 3600, 'but Knox, Indiana is Central')
check(logic.clock_lines(1795359845, ny) == ('10:04 AM', 'Sunday, November 22'), 'clock: 10:04 AM, Sunday, November 22')
check(logic.local_hour(1795359845, 'America/Chicago') == 9, 'local hour for night dimming')

# ---------- weather ----------
obs = {'properties': {'temperature': {'value': 22.2, 'unitCode': 'wmoUnit:degC'}, 'textDescription': 'Partly Cloudy'}}


def period(name, start, day, temp, words):
    return {'name': name, 'startTime': start, 'isDaytime': day, 'temperature': temp, 'shortForecast': words}


week = [period('This Afternoon', '2026-12-04T13:00:00-05:00', True, 81, 'Sunny'),
        period('Tonight', '2026-12-04T18:00:00-05:00', False, 62, 'Mostly Clear'),
        period('Saturday', '2026-12-05T06:00:00-05:00', True, 64, 'Chance Rain Showers'),
        period('Saturday Night', '2026-12-05T18:00:00-05:00', False, 41, 'Rain'),
        period('Sunday', '2026-12-06T06:00:00-05:00', True, 50, 'Partly Sunny'),
        period('Sunday Night', '2026-12-06T18:00:00-05:00', False, 30, 'Clear'),
        period('Monday', '2026-12-07T06:00:00-05:00', True, 38, 'Snow Showers Likely'),
        period('Monday Night', '2026-12-07T18:00:00-05:00', False, 25, 'Cloudy'),
        period('Tuesday', '2026-12-08T06:00:00-05:00', True, 44, 'Sunny')]
info = logic.weather_info(obs, week)
check(info['temp'] == 72 and info['words'] == 'Partly Cloudy' and info['kind'] == 'partly' and
      info['high'] == 81 and info['low'] == 62, 'weather now: 72F, partly cloudy, today 81 and 62')
check(info['days'] == [('Sat', 64, 41, 'rain'), ('Sun', 50, 30, 'partly'), ('Mon', 38, 25, 'snow'),
                      ('Tue', 44, None, 'sun')],
      'the next days (up to five), by their real day of the week, with highs, lows and pictures')
check(logic.high_low_text(info) == 'High 81  Low 62', 'high and low line')
night = logic.weather_info(obs, week[1:], day=False)
check(night['high'] is None and night['low'] == 62 and logic.high_low_text(night) == 'Low 62 tonight' and
      night['days'][0][0] == 'Sat' and night['kind'] == 'partlymoon', 'after dark: tonight\'s low, and a moon')
check(logic.weather_info({'properties': {'temperature': {'value': None}}}, None) is None,
      'weather with no reading shows nothing')
check(logic.weather_info(None, [period('Tuesday Night', 'x', False, 60, 'Rain\x07')])['words'] == 'Rain',
      'odd characters are dropped, and the forecast stands in for a missing reading')
check(logic.weather_info(None, week[:2] + [dict(week[2], startTime='junk')] + week[3:6])['days'] ==
      [('Sun', 50, 30, 'partly')],
      'a period with an odd start time is left out of the days, not guessed')
check(logic.weather_info({'properties': {'temperature': {'value': 900}}}, None) is None, 'a wild reading is ignored')
for words, kind in (('Sunny', 'sun'), ('Clear', 'sun'), ('Mostly Cloudy', 'cloud'), ('Overcast', 'cloud'),
                    ('Chance Showers And Thunderstorms', 'storm'), ('Light Rain', 'rain'), ('Drizzle', 'rain'),
                    ('Heavy Snow', 'snow'), ('Freezing Rain', 'snow'), ('Fog/Mist', 'fog'), ('Haze', 'fog'),
                    ('Mostly Sunny', 'partly'), ('Breezy', 'wind'), ('', ''), ('Something new', '')):
    check(logic.sky_kind(words) == kind, 'the picture for ' + (words or 'nothing') + ' is ' + (kind or 'none'))
check(logic.sky_kind('Clear', day=False) == 'moon', 'a clear night shows the moon')
noon = logic.days_from_civil(2026, 12, 4) * 86400 + 17 * 3600
check(logic.city_reading(obs, noon, 'America/Los_Angeles') == (72, 'partly', 'Partly Cloudy') and
      logic.city_reading(dict(obs, properties=dict(obs['properties'], textDescription='Clear')), noon + 9 * 3600,
                         'America/New_York') == (72, 'moon', 'Clear') and logic.city_reading(None, noon, ny) is None,
      'a city reading: its temperature, picture and words, a moon after dark there')
blank = dict(obs['properties'], textDescription='')
def seen(*items, layers=()):
    return dict(blank, presentWeather=list(items), cloudLayers=[{'amount': a, 'base': {'value': 900}} for a in layers])
check(logic.city_reading(dict(obs, properties=seen(layers=('FEW', 'BKN'))), noon, ny) == (72, 'cloud', 'Mostly Cloudy')
      and logic.city_reading(dict(obs, properties=seen(layers=('SCT',))), noon, ny) == (72, 'partly', 'Partly Cloudy')
      and logic.city_reading(dict(obs, properties=seen(layers=('CLR',))), noon + 9 * 3600, ny) == (72, 'moon', 'Clear')
      and logic.city_reading(dict(obs, properties=seen(layers=('OVC',))), noon, ny) == (72, 'cloud', 'Cloudy'),
      'a city whose station sends no description gets its picture and words from the cloud layers')
check(logic.city_reading(dict(obs, properties=seen({'intensity': 'light', 'modifier': None, 'weather': 'rain'},
                                                      layers=('OVC',))), noon, ny) == (72, 'rain', 'Light Rain')
      and logic.obs_words(seen({'intensity': None, 'modifier': 'freezing', 'weather': 'drizzle'})) == 'Freezing Drizzle'
      and logic.obs_words(seen({'intensity': 'heavy', 'modifier': 'showers', 'weather': 'snow'})) == 'Heavy Snow Showers'
      and logic.obs_words(seen({'intensity': None, 'modifier': None, 'weather': 'thunderstorms'})) == 'Thunderstorms'
      and logic.obs_words(seen({'intensity': None, 'modifier': None, 'weather': 'fog_mist'})) == 'Mist'
      and logic.sky_kind('Hail') == 'storm',
      'what a station sees falling comes before its clouds')
check(logic.obs_words(seen({'weather': 'rain', 'inVicinity': True}, layers=('SCT',))) == 'Partly Cloudy'
      and logic.obs_words(seen({'weather': 'dust'}, layers=('FEW',))) == 'A Few Clouds'
      and logic.obs_words(seen('junk', {'weather': 7}, layers=('XYZ',))) == ''
      and logic.obs_words(dict(blank, cloudLayers=None, presentWeather=None)) == ''
      and logic.obs_words(None) == '' and logic.city_reading(dict(obs, properties=seen()), noon, ny) == (72, '', ''),
      'rain nearby, odd weather and odd data leave the picture to the clouds, or blank')
check(logic.obs_words(dict(blank, textDescription='Fair', cloudLayers=[{'amount': 'OVC'}])) == 'Fair',
      "a station's own description wins")
check(logic.weather_info({'properties': seen(layers=('BKN',))}, [period('Tonight', 'x', False, 60, 'Rain')])['kind']
      == 'cloud', 'the local screen also reads the clouds before falling back to the forecast')
readings = {'New York': (40, 'sun', 'Sunny'), 'Miami': (80, 'sun', 'Clear'), 'Denver': (30, 'snow'),
            'Seattle': (45, 'rain', 'Light Rain')}
check(logic.city_rows(readings) == [('New York', 40, 'sun', 'Sunny'), ('Miami', 80, 'sun', 'Clear'),
                                    ('Denver', 30, 'snow', ''), ('Seattle', 45, 'rain', 'Light Rain')]
      and logic.city_rows({}) == [],
      'the cities that have answered, in order')
zips_known = {'06896': (41.30, -73.38), '32801': (28.54, -81.38)}
picked, err = logic.read_cities('Denver, 06896\nnew york; st louis, Denver', zips_known.get)
check(picked == ['Denver', '06896', 'New York', 'St. Louis'] and not err,
      'weather cities are read in order, by name in any case or by ZIP, without repeats')
check(logic.read_cities('', zips_known.get) == ([], '') and logic.read_cities('Gotham', zips_known.get)[0] is None
      and logic.read_cities('99999', zips_known.get)[0] is None and
      logic.read_cities(', '.join(c[0] for c in logic.CITIES[:11]), zips_known.get)[0] is None and
      logic.read_cities(', '.join(c[0] for c in logic.CITIES[:10]), zips_known.get)[0] is not None,
      'none is allowed; an unknown city, an unknown ZIP or more than ten is refused')
check(logic.city_list({}) == list(logic.DEFAULT_CITIES) and len(logic.DEFAULT_CITIES) == 10 and
      logic.city_list({'cities': []}) == [] and logic.city_list({'cities': ['Denver', 'bad', '06896']}) ==
      ['Denver', '06896'], 'without a pick the board shows ten big cities')
pl = logic.city_places(['Tampa'], zips_known.get)
check(logic.city_rows({'Tampa': (77, 'sun', 'Sunny')}, pl) == [('Tampa', 77, 'sun', 'Sunny')], 'one picked city shows on its own')
check(len(logic.CITIES) == len(set(c[0] for c in logic.CITIES)) and
      all(c[1].isalpha() and c[1].isupper() and len(c[1]) == 4 for c in logic.CITIES) and
      all(logic.zone_rule(c[2]) == logic.ZONES[c[2]] for c in logic.CITIES), 'every city has its station and zone')

# ---------- the ZIP code table ----------
zips = os.path.join(ROOT, 'zips.bin')
size = os.path.getsize(zips)
check(size % 9 == 0 and size // 9 > 30000, 'the ZIP table holds more than 30,000 ZIP codes')
with open(zips, 'rb') as f:
    orlando = logic.find_zip(f, size, '32801')
    nyc = logic.find_zip(f, size, '10001')
    first = logic.find_zip(f, size, '00601')
    check(orlando and abs(orlando[0] - 28.54) < 0.05 and abs(orlando[1] + 81.38) < 0.05, 'ZIP 32801 is Orlando')
    check(nyc and abs(nyc[0] - 40.75) < 0.01, 'ZIP 10001 is New York')
    check(first is not None, 'the first ZIP in the table is found')
    check(logic.find_zip(f, size, '00000') is None and logic.find_zip(f, size, '3280') is None and
          logic.find_zip(f, size, 'abcde') is None, 'a ZIP that is not real is not found')
    recs = f.seek(0) or f.read()
    zs = [int.from_bytes(recs[i:i + 3], 'big') for i in range(0, len(recs), 9)]
    check(zs == sorted(zs) and len(set(zs)) == len(zs), 'the table is sorted with no ZIP twice')

# ---------- updates ----------
check(updater.safe_path('sky/app.py') and updater.safe_path('sky/logic.py') and updater.safe_path('lib/a/b.py'),
      'plain board paths may be updated')
for bad in ('main.py', 'startup.py', 'sky/updater.py', 'MAIN.py', 'update_from.txt', 'boot.py', 'code.py',
            'config.json', 'config.json.tmp', 'manifest.json', 'update.trial', 'x.py.old', '../x.py', 'sky/../main.py',
            '/main.py', '.hidden',
            'sky/.x', 'a/b/c/d.py', 'x.py.new', 'sky//x.py', 'sp ace.py', 'x\\y.py', '', 'a' * 81,
            'BOOT.py', 'Boot.PY', 'CONFIG.JSON', 'Code.py', 'x.py.NEW', 'x.py.Old', 'UPDATE.TRIAL', 'update.swap',
            'boot.py.', 'config.json.', 'code.py..', 'sky./app.py', 'sky/app.py.new.', 'lib./x.py',
            'sky/app.py.old/extra.py', 'sky/app.old/x.py', 'sky.new/x.py', 'sky/App.py', 'a.b.py', 'sky/x',
            'sky/x.sh', 'sky/-x.py', 'config.json.tmp/x.py', 'settings.toml'):
    check(not updater.safe_path(bad), 'never updated: ' + repr(bad[:20]))
shipped = json.load(open(os.path.join(ROOT, 'manifest.json')))
check(all(updater.safe_path(p) for p in shipped['files']) and updater.plan_update({}, shipped),
      'every file the board ships with fits the update rules')
sha = 'a' * 64
remote = {'files': {'sky/app.py': {'sha': sha, 'size': 10}, 'sky/new.py': {'sha': 'b' * 64, 'size': 5}}}
local = {'files': {'sky/app.py': {'sha': sha, 'size': 10}, 'sky/old.py': {'sha': 'c' * 64, 'size': 5}}}
check(updater.plan_update(local, remote) == ([('sky/new.py', 'b' * 64, 5)], ['sky/old.py']),
      'only changed files are fetched, dropped ones removed')
check(updater.plan_update({}, remote)[0] == [('sky/app.py', sha, 10), ('sky/new.py', 'b' * 64, 5)],
      'a board with no list fetches everything')
check(updater.plan_update(local, {'files': dict(remote['files'], sky={'sha': sha, 'size': 1})}) is None,
      'a list naming a file sky beside the folder sky is refused')
check(updater.plan_update({'files': {'lib/a/b.py': {'sha': sha, 'size': 1}}},
                        {'files': dict(remote['files'], **{'lib/a': {'sha': sha, 'size': 1}})}) is None,
      'a list naming a file where the board has a folder is refused')
for alias in ('boot.py.', 'config.json.', 'sky/app.py.', 'sky/app.py.old/extra.py'):
    check(updater.plan_update(local, {'files': dict(remote['files'], **{alias: {'sha': sha, 'size': 1}})}) is None,
          'a list naming %r is refused' % alias)
check(updater.plan_update(local, remote, refused={'files': remote['files']}) is None,
      'the list that startup.py had to take back is not fetched again')
check(updater.plan_update(local, remote, refused={'files': {}}) is not None, 'a different list is fetched')
for name in ('main.py', 'startup.py', 'sky/updater.py', 'boot.py'):
    check(updater.plan_update(local, {'files': {'sky/app.py': {'sha': sha, 'size': 10}, name: {'sha': sha, 'size': 1}}})
          is None, 'a list naming %s is refused whole' % name)
check(updater.plan_update(local, {'files': {'sky/app.py': {'sha': sha, 'size': 10}, 'SKY/App.py': {'sha': sha, 'size': 1}}})
      is None, 'a list with two spellings of one file is refused')
check(updater.plan_update({'files': {'Sky/Old.py': {'sha': sha, 'size': 1}}},
                        {'files': {'sky/app.py': {'sha': sha, 'size': 10}, 'sky/old.py': {'sha': sha, 'size': 1}}})[1]
      == [], 'a file kept under another spelling is not removed')
check(updater.plan_update(local, {'files': {'sky/app.py': {'sha': 'xyz', 'size': 10}}}) is None, 'a bad checksum')
check(updater.plan_update(local, {'files': {'sky/x.py': {'sha': sha, 'size': 1}}}) is None, 'a list with no app')
check(updater.plan_update(local, {'files': {'sky/app.py': {'sha': sha, 'size': 10 ** 7}}}) is None, 'a huge file')
check(updater.plan_update(local, None) is None and updater.plan_update(local, {'files': []}) is None, 'junk lists')
check(updater.hex_of(b'\x00\xff') == '00ff', 'checksums print as hex')

# the update list in the repository is current
import subprocess   # noqa: E402
res = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'board_manifest.py'), '--check'],
                     capture_output=True, text=True)
check(res.returncode == 0, 'board/i75w/manifest.json is up to date')
with open(os.path.join(ROOT, 'manifest.json')) as f:
    man = json.load(f)
check(updater.plan_update({}, man) is not None, 'the repository list passes the board\'s own checks')
check(not any(k in man['files'] for k in ('main.py', 'startup.py', 'sky/updater.py', 'config.json', 'update_key.txt',
                                           'manifest.sig')),
      'the list never names main.py, startup.py, the updater, settings, the key or the signature')

# ---------- startup.py finishes an update ----------
tree = ast.parse(open(os.path.join(ROOT, 'startup.py')).read())


class PowerCut(Exception):
    pass


def run_startup(drive, cut_after=None):
    """Run startup.py against a stand-in drive. cut_after stops it, as a power cut would, after that many steps on the
    drive, where a step is a rename, a removal or one write into a file (which stays half written)."""
    real = os
    steps = [0]

    def step():
        if cut_after is not None and steps[0] >= cut_after:
            raise PowerCut()
        steps[0] += 1

    def rename(a, b):
        step()
        real.rename(at(a), at(b))

    def remove(p):
        if real.path.exists(at(p)):
            step()
        real.remove(at(p))

    class Cutting:
        def __init__(self, f):
            self.f = f

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.f.close()

        def write(self, text):
            step()
            self.f.write(text)

        def __iter__(self):
            return iter(self.f)

    def opener(p, mode='r', *a, **k):
        f = open(at(p), mode, *a, **k)
        return Cutting(f) if 'w' in mode else f

    def at(p):
        return real.path.join(drive, p.lstrip('/'))

    fake_os = types.SimpleNamespace(
        remove=remove, rename=rename,
        stat=lambda p: real.stat(at(p)))
    mods = {'os': fake_os}
    saved = {k: sys.modules.get(k) for k in mods}
    sys.modules.update(mods)
    try:
        exec(compile(tree, 'startup.py', 'exec'), {'open': opener, '__name__': 'startup'})
    except PowerCut:
        return True
    finally:
        for k, v in saved.items():
            if v is None:
                del sys.modules[k]
            else:
                sys.modules[k] = v


def write(drive, path, text):
    p = os.path.join(drive, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w') as f:
        f.write(text)


def read(drive, path):
    try:
        with open(os.path.join(drive, path)) as f:
            return f.read()
    except OSError:
        return None


with tempfile.TemporaryDirectory() as drive:
    write(drive, 'sky/app.py', 'old')
    write(drive, 'sky/gone.py', 'old')
    write(drive, 'manifest.json', 'old list')
    write(drive, 'sky/app.py.new', 'new')
    write(drive, 'sky/added.py.new', 'added')
    write(drive, 'manifest.json.new', 'new list')
    write(drive, 'update.todo', 'put sky/app.py\nput sky/added.py\ndel sky/gone.py\nput manifest.json\nend\n')
    run_startup(drive)
    check(read(drive, 'sky/app.py') == 'new' and read(drive, 'sky/added.py') == 'added' and
          read(drive, 'sky/app.py.new') is None, 'startup.py swaps in the new files')
    check(read(drive, 'sky/gone.py') is None and read(drive, 'manifest.json') == 'new list', 'and drops removed ones')
    check(read(drive, 'update.todo') is None and read(drive, 'sky/app.py.old') == 'old', 'keeping the old ones aside')
    check(read(drive, 'update.trial').split('\n')[0] == '1', 'the first start of the new version is counted')
    run_startup(drive)
    run_startup(drive)
    check(read(drive, 'sky/app.py') == 'new' and read(drive, 'update.trial').split('\n')[0] == '3',
          'three starts that stopped early are counted')
    run_startup(drive)
    check(read(drive, 'sky/app.py') == 'old' and read(drive, 'sky/gone.py') == 'old' and
          read(drive, 'sky/added.py') is None and read(drive, 'manifest.json') == 'old list',
          'on the fourth start the earlier version comes back')
    check(read(drive, 'manifest.refused') == 'new list' and read(drive, 'update.trial') is None,
          'and the failed list is kept so it is not fetched again')

with tempfile.TemporaryDirectory() as drive:
    write(drive, 'sky/app.py', 'old')
    write(drive, 'sky/app.py.new', 'new')
    write(drive, 'manifest.json.new', 'new list')
    write(drive, 'update.todo', 'put sky/app.py\nput manifest.json\nend\n')
    run_startup(drive)
    sys.modules.pop('sky.store', None)
    from sky import store   # noqa: E402

    real_open, real_remove, real_stat = open, os.remove, os.stat
    updater.open = lambda p, *a, **k: real_open(os.path.join(drive, p.lstrip('/')), *a, **k)
    updater.os = types.SimpleNamespace(remove=lambda p: real_remove(os.path.join(drive, p.lstrip('/'))),
                                       stat=lambda p: real_stat(os.path.join(drive, p.lstrip('/'))),
                                       rename=lambda p, q: os.rename(os.path.join(drive, p.lstrip('/')),
                                                                     os.path.join(drive, q.lstrip('/'))))
    check(updater.update_on_trial(), 'the program can tell an update is on trial')
    updater.update_worked()
    check(read(drive, 'sky/app.py.old') is None and read(drive, 'manifest.json.old') is None and
          read(drive, 'update.trial') is None, 'after ten good minutes the old version is cleared away')
    check(not updater.update_on_trial(), 'and the next update may come')
    run_startup(drive)
    check(read(drive, 'sky/app.py') == 'new', 'a version that proved itself stays')
    write(drive, 'sky/app.py.new', 'newer')
    updater.write_list(updater.TODO, ['put sky/app.py'])
    run_startup(drive)
    check(read(drive, 'sky/app.py') == 'newer' and updater.update_on_trial(),
          'the list the updater writes is the one startup.py reads')

with tempfile.TemporaryDirectory() as drive:
    write(drive, 'sky/app.py', 'old')
    write(drive, 'sky/a.py', 'old')
    write(drive, 'sky/a.py.new', 'new')
    write(drive, 'update.todo', 'put sky/a.py\nput sky/app.py\nend\n')    # sky/app.py.new never finished downloading
    run_startup(drive)
    check(read(drive, 'sky/app.py') == 'old' and read(drive, 'sky/a.py') == 'old', 'half an update is not swapped in')
    check(read(drive, 'sky/a.py.new') is None and read(drive, 'update.todo') is None, 'its pieces are cleared away')

def staged(drive):
    write(drive, 'sky/app.py', 'old app')
    write(drive, 'sky/net.py', 'old net')
    write(drive, 'sky/gone.py', 'old gone')
    write(drive, 'manifest.json', 'old list')
    for name, text in (('sky/app.py', 'new app'), ('sky/net.py', 'new net'), ('sky/added.py', 'new added'),
                       ('manifest.json', 'new list')):
        write(drive, name + '.new', text)
    write(drive, 'update.todo', 'put sky/app.py\nput sky/net.py\nput sky/added.py\ndel sky/gone.py\n'
                                'put manifest.json\nend\n')


NEW = {'sky/app.py': 'new app', 'sky/net.py': 'new net', 'sky/added.py': 'new added', 'sky/gone.py': None,
       'manifest.json': 'new list'}
OLD = {'sky/app.py': 'old app', 'sky/net.py': 'old net', 'sky/added.py': None, 'sky/gone.py': 'old gone',
       'manifest.json': 'old list'}
JOURNALS = ('update.todo', 'update.swap', 'update.trial')


def leftovers(drive):
    return [n for j in JOURNALS for n in (j, j + '.new') if read(drive, n) is not None]


whole = True
for cut in range(0, 200):
    with tempfile.TemporaryDirectory() as drive:
        staged(drive)
        if not run_startup(drive, cut_after=cut):
            break
        run_startup(drive)
        now = {k: read(drive, k) for k in NEW}
        if now != NEW or read(drive, 'update.swap') is not None or read(drive, 'update.todo') is not None:
            whole = False
            print('      power cut after %d steps left %r' % (cut, now))
check(whole and cut > 20, 'a power cut at any step of the swap, writes included, is finished at the next start')

whole, tried = True, 0
for which in range(5):   # the start that loses power: the swap, the three that count, the one that takes it back
    for cut in range(0, 200):
        with tempfile.TemporaryDirectory() as drive:
            staged(drive)
            for _ in range(which):
                run_startup(drive)
            if not run_startup(drive, cut_after=cut):
                break
            tried += 1
            for _ in range(6):
                run_startup(drive)
            if ({k: read(drive, k) for k in OLD} != OLD or read(drive, 'manifest.refused') != 'new list' or
                    leftovers(drive)):
                whole = False
                print('      power cut on start %d after %d steps left %r, refused %r, lists %r' % (
                    which + 1, cut, {k: read(drive, k) for k in OLD}, read(drive, 'manifest.refused'),
                    leftovers(drive)))
check(whole and tried > 50, 'a power cut at any step of any start on trial still ends with the earlier version back')

whole, tried = True, 0
for which in range(5):   # two power cuts in a row: one start, then the very next start, each cut at any step
    for cut in range(0, 200):
        for cut2 in range(0, 200):
            with tempfile.TemporaryDirectory() as drive:
                staged(drive)
                for _ in range(which):
                    run_startup(drive)
                if not run_startup(drive, cut_after=cut):
                    break
                if not run_startup(drive, cut_after=cut2):
                    break
                tried += 1
                for _ in range(6):
                    run_startup(drive)
                if ({k: read(drive, k) for k in OLD} != OLD or read(drive, 'manifest.refused') != 'new list' or
                        leftovers(drive)):
                    whole = False
                    print('      power cuts on start %d after %d then %d steps left %r, lists %r' % (
                        which + 1, cut, cut2, {k: read(drive, k) for k in OLD}, leftovers(drive)))
        else:
            continue
        if cut2 == 0:
            break
check(whole and tried > 500, 'two power cuts in a row, at any steps, still end with the earlier version back')


def store_on(drive, cut_after=None):
    """Point sky/store.py and sky/updater.py at a stand-in drive, losing power after cut_after removals, renames or writes."""
    steps = [0]

    def at(p):
        return os.path.join(drive, p.lstrip('/'))

    def step():
        if cut_after is not None and steps[0] >= cut_after:
            raise PowerCut()
        steps[0] += 1

    def remove(p):
        if os.path.exists(at(p)):
            step()
        os.remove(at(p))

    def rename(a, b):
        step()
        os.rename(at(a), at(b))

    class Cutting:
        def __init__(self, f):
            self.f = f

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.f.close()

        def write(self, text):
            step()
            self.f.write(text)

    def opener(p, mode='r', *a, **k):
        f = open(at(p), mode, *a, **k)
        return Cutting(f) if 'w' in mode else f

    for m in (store, updater):
        m.open = opener
        m.os = types.SimpleNamespace(remove=remove, rename=rename, stat=lambda p: os.stat(at(p)))


whole, tried = True, 0
for which in range(3):   # the start on which the new version reaches ten good minutes
    for cut in range(0, 200):
        with tempfile.TemporaryDirectory() as drive:
            staged(drive)
            for _ in range(which + 1):
                run_startup(drive)
            store_on(drive, cut)
            try:
                updater.update_worked()
                break
            except PowerCut:
                pass
            tried += 1
            def whole_text(n):
                t = read(drive, n) or ''
                return t if t.endswith('end\n') else None
            # the mark counts once it is the list startup.py will read: in place, or the only whole copy
            mark = whole_text('update.trial') or whole_text('update.trial.new') or ''
            marked = mark.startswith('worked\n')
            run_startup(drive)
            store_on(drive)
            updater.update_worked()   # the next start that runs ten good minutes
            for _ in range(4):
                run_startup(drive)
            now = {k: read(drive, k) for k in NEW}
            olds = [k for k in NEW if read(drive, k + '.old') is not None]
            if now not in (NEW, OLD) or (marked and now != NEW) or olds or leftovers(drive):
                whole = False
                print('      power cut on start %d after %d steps of clearing left %r, old %r, lists %r' % (
                    which + 1, cut, {k: read(drive, k) for k in NEW}, olds, leftovers(drive)))
check(whole and tried > 3, 'a power cut while clearing away the earlier version never leaves a mix or takes it back')

with tempfile.TemporaryDirectory() as drive:
    store_on(drive)
    write(drive, 'config.json.tmp', json.dumps({'ssid': 'Home', 'lat': 28.5, 'lon': -81.4}))
    check((store.load_config() or {}).get('ssid') == 'Home', 'settings saved just as the power went are found')
    check(read(drive, 'config.json') is not None and read(drive, 'config.json.tmp') is None,
          'and put in their place before anything writes the spare again')
    lost = []
    for cut in range(0, 50):   # then the next save loses power at any step
        store.remove('/config.json')
        write(drive, 'config.json.tmp', json.dumps({'ssid': 'Home', 'lat': 28.5, 'lon': -81.4, 'fresh': True}))
        store_on(drive)
        store.load_config()   # found in the spare after a first power cut
        store_on(drive, cut)
        try:
            store.save_config({'ssid': 'Home', 'lat': 28.5, 'lon': -81.4, 'fresh': False})
            break
        except PowerCut:
            pass
        store_on(drive)
        if (store.load_config() or {}).get('ssid') != 'Home':
            lost.append(cut)
    store_on(drive)
    check(not lost, 'a power cut during the next save never loses the settings')
    write(drive, 'config.json', json.dumps({'ssid': 'Old', 'lat': 1, 'lon': 2}))
    write(drive, 'config.json.tmp', '{"ssid": "Ha')
    check((store.load_config() or {}).get('ssid') == 'Old', 'a half-written spare copy leaves the settings alone')
    store.save_config({'ssid': 'New', 'lat': 1, 'lon': 2})
    check(store.load_config()['ssid'] == 'New' and read(drive, 'config.json.tmp') is None, 'settings are saved')

with tempfile.TemporaryDirectory() as drive:
    staged(drive)
    write(drive, 'update.todo', 'put sky/app.py\nput sky/net.py\n')   # cut before the rest of the list was written
    run_startup(drive)
    check(read(drive, 'sky/app.py') == 'old app' and read(drive, 'sky/net.py') == 'old net' and
          read(drive, 'update.trial') is None, 'a half-written to-do list is not trusted')
    staged(drive)
    write(drive, 'update.swap', 'put sky/app.py\n')                       # the first line of a swap list, no end
    run_startup(drive)
    check({k: read(drive, k) for k in NEW} == NEW and not read(drive, 'update.swap'),
          'a half-written swap list is passed over for the whole to-do list')

with tempfile.TemporaryDirectory() as drive:
    write(drive, 'main.py', 'mine')
    write(drive, 'MAIN.PY.new', 'evil')
    write(drive, 'update.todo', 'put MAIN.PY\nend\n')
    run_startup(drive)
    check(read(drive, 'main.py') == 'mine' and read(drive, 'MAIN.PY') is None, 'a to-do naming MAIN.PY is refused too')

with tempfile.TemporaryDirectory() as drive:
    write(drive, 'main.py', 'mine')
    write(drive, 'main.py..new', 'evil')
    write(drive, 'update.todo', 'put main.py.\nend\n')
    run_startup(drive)
    check(read(drive, 'main.py') == 'mine' and read(drive, 'main.py.') is None,
          'a to-do naming main.py with a dot on the end is refused')

with tempfile.TemporaryDirectory() as drive:
    write(drive, 'sky/app.py', 'old')
    write(drive, 'sky/app.py.new', 'new')
    write(drive, 'sky/app.py.old.new/extra.py', 'x')
    write(drive, 'update.todo', 'put sky/app.py\nput sky/app.py.old/extra.py\nend\n')
    run_startup(drive)
    check(read(drive, 'sky/app.py') == 'old', 'a to-do naming a folder sky/app.py.old is refused')

with tempfile.TemporaryDirectory() as drive:
    write(drive, 'sky/app.py', 'old')
    write(drive, 'sky.new', 'a file')
    write(drive, 'sky/app.py.new', 'new')
    write(drive, 'update.todo', 'put sky\nput sky/app.py\nend\n')
    run_startup(drive)
    check(read(drive, 'sky/app.py') == 'old' and not os.path.exists(os.path.join(drive, 'sky.old')),
          'a to-do naming a file and a folder the same is refused')
    write(drive, 'sky.new', 'a file')
    write(drive, 'update.todo', 'put sky\nend\n')
    run_startup(drive)
    check(read(drive, 'sky/app.py') == 'old' and os.path.isdir(os.path.join(drive, 'sky')),
          'a to-do that would put a file over a folder is refused')

with tempfile.TemporaryDirectory() as drive:
    for name in ('main.py', 'startup.py', 'sky/updater.py', 'boot.py', 'config.json'):
        write(drive, name, 'mine')
        write(drive, name + '.new', 'evil')
        write(drive, 'update.todo', 'put %s\nend\n' % name)
        run_startup(drive)
        check(read(drive, name) == 'mine', 'a to-do naming %s is refused' % name)


# ---------- the setup page ----------
check(logic.escape('<a href="x">&\'') == '&lt;a href=&quot;x&quot;&gt;&amp;&#39;', 'text on the page is escaped')
check(logic.form_fields(b'ssid=My+Home%21&password=p%26ss%3Dw0rd&zip=32801') ==
      {'ssid': 'My Home!', 'password': 'p&ss=w0rd', 'zip': '32801'}, 'a form is read with its escapes')
check(logic.form_fields(b'ssid=Caf%C3%A9&x') == {'ssid': 'Café', 'x': ''}, 'accented Wi-Fi names survive')
check(logic.form_fields(b'a=%zz%4') == {'a': '%zz%4'}, 'a broken escape is kept as typed')
check(logic.antenna_address('192.168.50.224') == 'http://192.168.50.224:8099/data/aircraft.json', 'antenna address')
check(logic.antenna_address('http://10.0.0.5:8080/') == 'http://10.0.0.5:8080/data/aircraft.json', 'with a port')
check(logic.antenna_address('') == '', 'no antenna is fine')
for bad in ('8.8.8.8', 'example.com', '192.168.1.300', '192.168.1.2:99999', '172.32.0.1'):
    check(logic.antenna_address(bad) is None, 'not a home antenna: ' + bad)


def lookup(z):
    return (28.54, -81.38) if z == '32801' else None


# ---------- an exact spot: latitude and longitude or a street address ----------
check(logic.read_spot('') == ('', None) and logic.read_spot('28.5501, -81.3702') == ('latlon', (28.5501, -81.3702))
      and logic.read_spot('28.5501 N 81.3702 W') == ('latlon', (28.5501, -81.3702))
      and logic.read_spot('28.5501N, 81.3702W') == ('latlon', (28.5501, -81.3702)),
      'latitude and longitude are read with a minus sign or with N, S, E and W')
check(logic.read_spot('12 Main St, Orlando FL') == ('address', '12 Main St, Orlando FL') and
      logic.read_spot('91, 200')[0] == 'bad' and logic.read_spot('Main St')[0] == 'bad' and
      logic.read_spot('1 2 3')[0] == 'bad', 'an address needs a number; numbers out of range are refused')
check(logic.address_url('12 Main St, Orlando FL & 5#') == logic.GEOCODER + '12+Main+St%2C+Orlando+FL+%26+5%23' and
      logic.GEOCODER.startswith('https://geocoding.geo.census.gov/'), 'an address is asked of the Census Bureau, made safe')
census = {'result': {'addressMatches': [{'coordinates': {'x': -81.3702, 'y': 28.5501},
                                          'matchedAddress': '12 MAIN ST, ORLANDO, FL, 32801'}]}}
check(logic.address_place(census) == (28.5501, -81.3702) and logic.address_place({'result': {'addressMatches': []}})
      is None and logic.address_place({}) is None, 'the Census answer gives latitude (y) and longitude (x), or none')
check(logic.near_zip((28.55, -81.37), (28.54, -81.38)) and not logic.near_zip((28.55, 81.37), (28.54, -81.38)),
      'a spot must be near the ZIP code (a missing minus sign is caught)')
form_ok = {'pick': 'Home', 'password': 'longenough', 'zip': '32801'}
g, e = web.read_choice(dict(form_ok, wipes='off', apps_form='1', app_flights='on', app_clock='on', stay='clock'), lookup)
g2, e2 = web.read_choice(form_ok, lookup, g)
check(g['wipes'] is False and g['apps_off'] == ['weather', 'forecast', 'cities', 'scores', 'holidays'] and g['stay'] == 'clock' and
      g2['wipes'] is False and g2['apps_off'] == g['apps_off'] and g2['stay'] == 'clock' and
      web.read_choice(dict(form_ok, wipes='on'), lookup)[0]['wipes'] is True and
      web.read_choice(dict(form_ok, routes='off'), lookup)[0]['routes'] is False and
      web.read_choice(form_ok, lookup, {'routes': False})[0]['routes'] is False and
      'routes' not in web.read_choice(form_ok, lookup)[0] and logic.routes_on({}) and
      not logic.routes_on({'routes': False}),
      'apps, the one to stay on and transitions are saved from the phone, and kept when not on the form')
check(web.read_choice(dict(form_ok, flip='on'), lookup)[0]['flip'] is True and
      web.read_choice(form_ok, lookup, {'flip': True})[0]['flip'] is True and
      web.read_choice(dict(form_ok, flip='off'), lookup)[0]['flip'] is False and
      'name="flip"' in web.form_page([], {}) and '<option value="on" selected>Flip clock' in web.form_page([], {'flip': True}),
      'the clock face (plain or flip) is picked on the Apps tab and kept')
page_html = web.form_page([], g)
web.route_status = logic.route_words([('adsb.im', 2, 5, None), ('adsb.lol', 1, 3, None)])
web.flight_source = 'airplanes.live'
rp = web.form_page([], {})
check('name="routes"' in rp and 'found 3 of the last 5 flights looked up (adsb.im knew 2 of 5; adsb.lol knew 1 of 3)'
      in rp and 'National Weather Service' in rp and 'coming from airplanes.live now' in rp and
      rp.index('National Weather Service') > rp.index('class="pane p3"'),
      'the Flights tab has the from-and-to setting and how the last route look went; the credits under every tab')
check(logic.route_words([('adsb.im', 0, 4, 403), ('adsb.lol', 0, 4, 0)]).endswith(
      'found 0 of the last 4 flights looked up (adsb.im refused the board (403); adsb.lol did not answer).') and
      'no airline flight' in logic.route_words([]) and logic.route_words([], False).endswith('turned off.'),
      'the route status in plain words: refused, no answer, nothing looked up yet, turned off')
web.route_status = web.flight_source = ''
check('name="wipes"' in page_html and 'name="app_flights" value="on" checked' in page_html and
      'name="app_weather" value="on">' in page_html and '<option value="clock" selected>Only Clock' in page_html and
      'for="t4">Apps' in page_html, 'the Apps tab shows which apps are on and the one the board stays on')
check(logic.allowed_kinds({}) == {'follow', 'flight', 'weather', 'forecast', 'cities', 'scores', 'clock',
                                  'holiday', 'santa'} and
      logic.allowed_kinds({'apps_off': ['clock', 'holidays']}) == {'follow', 'flight', 'weather', 'forecast',
                                                                    'cities', 'scores'} and
      logic.allowed_kinds({'stay': 'weather'}) == {'weather'} and
      logic.allowed_kinds({'stay': 'forecast'}) == {'forecast'} and
      logic.allowed_kinds({'apps_off': [a[0] for a in logic.APPS]}) == {'clock'} and
      not logic.holidays_on({'apps_off': ['holidays']}) and logic.holidays_on({'apps_off': ['bogus']}),
      'the screens that take turns come from the apps that are on, or the one to stay on')
check(logic.read_apps({}) is None and logic.read_apps({'apps_form': '1', 'stay': 'nope'}) ==
      ([a[0] for a in logic.APPS], ''), 'a page without the apps part keeps the saved apps')
g, e = web.read_choice(dict(form_ok, spot='28.5501, -81.3702'), lookup)
check(g and g['lat'] == 28.5501 and g['lon'] == -81.3702 and g['exact'] and g['spot'] == '28.5501, -81.3702'
      and 'look_up' not in g, 'typed latitude and longitude are used as the board\'s spot')
g, e = web.read_choice(dict(form_ok, spot='28.5501, 81.3702'), lookup)
check(g is None and 'minus sign' in e, 'a spot far from the ZIP code is refused with a hint')
g, e = web.read_choice(dict(form_ok, spot=' 12 Main St,  Orlando FL '), lookup)
check(g and g['lat'] == 28.54 and g['look_up'] == '12 Main St, Orlando FL' and not g.get('exact'),
      'an address keeps the ZIP\'s middle until the board looks it up')
old_found = dict(g, lat=28.5501, lon=-81.3702, exact=True)
old_found.pop('look_up')
g2, _ = web.read_choice(dict(form_ok, spot='12 Main St, Orlando FL'), lookup, old_found)
check(g2['lat'] == 28.5501 and g2['exact'] and 'look_up' not in g2, 'an address already found is not looked up again')
g3, _ = web.read_choice(dict(form_ok, spot=''), lookup, old_found)
check(g3['lat'] == 28.54 and 'spot' not in g3 and not g3.get('exact'), 'clearing the spot goes back to the ZIP')
check(web.read_choice(dict(form_ok, spot='Main St'), lookup)[0] is None, 'an address with no number is refused')
pg = web.form_page([], old_found)
check('name="spot"' in pg and '28.5501, -81.3702' in pg and '12 Main St, Orlando FL' in pg,
      'the settings page shows the exact spot box and the spot in use')
check('<select class="cs" name="city1" aria-label="City 1"><option value="">None</option><option selected>New York'
      '</option><option value="zip">Other: type a ZIP code</option></select>' in pg and
      'name="city2"' in pg and '<option selected>Chicago</option>' in pg and 'name="city10"' in pg and
      'name="city11"' not in pg and 'Washington DC' in pg and pg.index('name="city1"') > pg.index('class="pane p4"'),
      'the Apps tab has a drop-down for each weather city, the ten by default picked, and the names it knows')
check('Pick a big city, or pick Other and type the ZIP code of any town' in pg and
      pg.index('Pick a big city') > pg.index('name="city10"') and pg.count('<script>') >= 1 and
      len(pg) < 20000, 'a one-line hint sits right under them, and the city list goes in once, for the page\'s script')
web.city_names = {'34677': 'Oldsmar'}
pg2 = web.form_page([], dict(old_found, cities=['Miami', '34677']), '', True)
check('<option value="zip" selected>Other: type a ZIP code</option></select><input name="cityzip2" inputmode="numeric"'
      in pg2 and 'value="34677"' in pg2 and '<span class="zn">Oldsmar</span>' in pg2,
      'a saved ZIP code shows as Other, with its box and the town the Weather Service names for it')
web.city_names = {}
_zf = web.zip_slots({'city1': 'Miami', 'city2': 'zip', 'cityzip2': '34677', 'city3': '', 'cityzip3': '99999'})
check(_zf['city1'] == 'Miami' and _zf['city2'] == '34677' and _zf['city3'] == '',
      'a city picked as Other takes the ZIP code typed beside it; a ZIP left in a box set to None is ignored')
fields = web.join_lines({'city1': 'Atlanta', 'city2': '', 'city3': '06896', 't': 'x'}, 'city', 10, 'cities')
check(fields['cities'].split('\n')[:3] == ['Atlanta', '', '06896'] and
      logic.read_cities(fields['cities'], lambda z: (1, 2))[0] == ['Atlanta', '06896'] and
      web.join_lines({'zip': '1'}, 'city', 10, 'cities') == {'zip': '1'},
      'the city boxes come back as one list, empty boxes skipped; a page with no boxes is left alone')
check(web.typed_list({'cities': 'Atlanta\n\nDenver'}, 'cities', ['x']) == ['Atlanta', '', 'Denver'] and
      web.typed_list({}, 'cities', ['x']) == ['x'], 'a page sent back with an error keeps what was typed in the boxes')
g4, e4 = web.read_choice(dict(form_ok, cities='Denver\r\n32801'), lookup)
check(g4 and g4['cities'] == ['Denver', '32801'], 'weather cities typed on the page are saved in order')
check(web.read_choice(dict(form_ok, cities='Gotham'), lookup)[0] is None, 'an unknown weather city is refused')
check('cities' not in web.read_choice(form_ok, lookup)[0], 'a form without the box leaves the cities as they were')
good, err = web.read_choice({'pick': 'Home', 'password': 'longenough', 'zip': '32801'}, lookup)
check(good and good['ssid'] == 'Home' and good['lat'] == 28.54 and good['fresh'] and not err, 'a good form is taken')
check(web.read_choice({'ssid': ' Typed ', 'pick': 'Home', 'password': '', 'zip': '32801'}, lookup)[0]['ssid'] ==
      'Typed', 'a typed name wins over the list')
check(web.read_choice({'pick': 'Home', 'password': 'short', 'zip': '32801'}, lookup)[0] is None,
      'a password under 8 characters is refused')
check(web.read_choice({'pick': 'Home', 'password': 'longenough', 'zip': '99999'}, lookup)[0] is None,
      'an unknown ZIP is refused')
check(web.read_choice({'pick': '', 'zip': '32801'}, lookup)[0] is None, 'no network is refused')
check(web.read_choice({'pick': 'Home', 'zip': '32801', 'antenna': '8.8.8.8'}, lookup)[0] is None,
      'an antenna outside the home is refused')
pg = web.form_page(['<script>alert(1)</script>', 'Home'], {'zip': '32801'}, 'Oops & more')
check('<script>alert' not in pg and '&lt;script&gt;' in pg and 'Oops &amp; more' in pg,
      'network names and errors cannot add to the page')


TOKEN = 'abc123def4567890'


def ask(raw, networks=('Home',), old=None, home=False, hosts=()):
    a, b = socket.socketpair()
    out = {}

    def serve():
        out['choice'] = web.handle(b, list(networks), old or {}, lookup, TOKEN, home, hosts)
        b.close()

    th = threading.Thread(target=serve)
    th.start()
    a.sendall(raw)
    got = b''
    while True:
        chunk = a.recv(4096)
        if not chunk:
            break
        got += chunk
    th.join(5)
    a.close()
    return got.decode('utf-8', 'replace'), out.get('choice')


html, choice = ask(b'GET /hotspot-detect.html HTTP/1.1\r\nHost: captive.apple.com\r\n\r\n')
check(html.startswith('HTTP/1.1 200') and 'Set up your SkyPuppy3D' in html and choice is None and
      'id="w1" checked' in html and 'value="abc123def4567890"' in html,
      'any address shows the simple setup, on its Wi-Fi step, carrying this start\'s token')
html, choice = ask(b'GET /all HTTP/1.1\r\nHost: 192.168.4.1\r\n\r\n')
check('SkyPuppy3D settings' in html and 'id="t2" checked' in html and 'value="abc123def4567890"' in html,
      'All settings (/all) shows the full form on its Wi-Fi tab')
html, choice = ask(b'GET / HTTP/1.1\r\nHost: skypuppy3d.local\r\n\r\n', home=True, hosts=web.home_hosts(''))
check('SkyPuppy3D settings' in html and 'Set up your SkyPuppy3D' not in html and 'Add to Home Screen' in html,
      'on the home Wi-Fi the full settings page shows, with how to keep it on the phone')
html, choice = ask(b'GET /manifest.webmanifest HTTP/1.1\r\nHost: skypuppy3d.local\r\n\r\n', home=True,
                   hosts=web.home_hosts(''))
man_head, _, man_body = html.partition('\r\n\r\n')
check('application/manifest+json' in man_head and json.loads(man_body)['name'] == 'SkyPuppy3D' and
      json.loads(man_body)['display'] == 'standalone', 'the page offers a web app manifest named SkyPuppy3D')
_real_open = open
web.open = lambda p, m='r': _real_open(os.path.join(ROOT, p.lstrip('/')), m)
a2, b2 = socket.socketpair()
a2.sendall(b'GET /icon.png HTTP/1.1\r\n\r\n')
web.handle(b2, [], {}, lookup, TOKEN)
b2.close()
got2 = b''
while True:
    chunk = a2.recv(65536)
    if not chunk:
        break
    got2 += chunk
a2.close()
del web.open
icon_head, _, icon_body = got2.partition(b'\r\n\r\n')
check(b'image/png' in icon_head and icon_body[:8] == b'\x89PNG\r\n\x1a\n' and
      icon_body == _real_open(os.path.join(ROOT, 'brand', 'icon.bin'), 'rb').read() and
      'apple-touch-icon' in web.page('x', '') and 'manifest.webmanifest' in web.page('x', ''),
      'the SkyPuppy3D icon is served for the home screen')
check(logic.team_names({}) == list(logic.DEFAULT_TEAMS) and logic.mlb_on({}) and logic.team_names({'teams': []}) == []
      and not logic.mlb_on({'teams': []}) and logic.DEFAULT_TEAMS[0] == 'Miami Marlins',
      'a new board starts with the Marlins and their minor league teams; a saved list wins')
wz = web.wizard_page(['Home', 'Home 5G'], {'zip': '06896', 'spot': '1 Main St', 'cities': ['Denver'],
                                           'follow': ['DAL'], 'range_miles': 25, 'wipes': False}, '', TOKEN)
check('Step 1 of 4' in wz and 'Step 4 of 4' in wz and 'Choose your Wi-Fi' in wz and '06896' not in wz and
      '1 Main St' not in wz and 'Miami Marlins' in wz and 'name="mlb" value="on" checked' in wz and
      'name="range" value="25"' in wz and 'name="cities" value="Denver"' in wz and 'name="follow" value="DAL"' in wz
      and 'name="wipes" value="off"' in wz and 'href="/all"' in wz and ' required' not in wz,
      'the simple setup asks Wi-Fi, ZIP and teams fresh, and carries every other setting over')
body = (b'step=on&t=abc123def4567890&wizard=1&teams_form=1&range=25&planes=5&overhead=60&card=12&screens=30'
        b'&cities=Denver&follow=DAL&antenna=&wipes=off&pick=Home&ssid=&password=longenough&zip=32801&spot='
        b'&teams=Miami+Marlins%2C+Jupiter+Hammerheads')
html, choice = ask(b'POST /save HTTP/1.1\r\nContent-Length: %d\r\n\r\n' % len(body) + body,
                   old={'range_miles': 25, 'mlb': True, 'teams': ['Hartford Yard Goats']})
check(choice and choice['ssid'] == 'Home' and choice['zip'] == '32801' and choice['range_miles'] == 25 and
      choice['teams'] == ['Miami Marlins', 'Jupiter Hammerheads'] and choice['mlb'] is False and
      choice['follow'] == ['DAL'] and choice['wipes'] is False and 'Add to Home Screen' in html,
      'saving the simple setup keeps the carried settings; an unticked major league box turns it off')
body = (b't=abc123def4567890&wizard=1&teams_form=1&pick=Home&password=longenough&zip=12345&teams=Miami+Marlins'
        b'&mlb=on')
html, choice = ask(b'POST /save HTTP/1.1\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
check(choice is None and 'Set up your SkyPuppy3D' in html and 'id="w2" checked' in html and 'not one the board knows'
      in html and 'value="12345"' in html, 'a bad ZIP in the simple setup opens it again on the location step')
body = b't=abc123def4567890&wizard=1&teams_form=1&pick=&ssid=&password=&zip=32801'
html, choice = ask(b'POST /save HTTP/1.1\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
check(choice is None and 'id="w1" checked' in html, 'no Wi-Fi picked opens the simple setup on the Wi-Fi step')
body = b'pick=Home&ssid=&password=longenough&zip=32801&antenna=&t=abc123def4567890'
html, choice = ask(b'POST /save HTTP/1.1\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: %d\r\n\r\n'
                   % len(body) + body)
check('Saved' in html and choice and choice['zip'] == '32801', 'posting the form saves the settings')
body = b'pick=Home&password=longenough&zip=12345&t=abc123def4567890'
html, choice = ask(b'POST /save HTTP/1.1\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
check('not one the board knows' in html and choice is None and 'value="12345"' in html,
      'a bad ZIP shows the form again with the error and what was typed')
html, choice = ask(b'POST /save HTTP/1.1\r\nContent-Length: 999999\r\n\r\n')
check(html.startswith('HTTP/1.1 400') and choice is None, 'an oversized form is refused')
class Feed:
    def __init__(self, data):
        self.data = data

    def recv_into(self, buf):
        n = min(len(buf), len(self.data))
        buf[:n], self.data = self.data[:n], self.data[n:]
        return n


check(web.read_request(Feed(b'GET / HTTP/1.1\r\nX: ' + b'y' * 3000 + b'\r\n\r\n')) is None,
      'oversized headers are refused')
check(web.read_request(Feed(b'GET /a HTTP/1.1\r\n\r\n')) == ('GET', '/a', b'', '') and
      web.read_request(Feed(b'GET / HTTP/1.1\r\nHost: SkyPuppy3D.local:80\r\n\r\n'))[3] == 'skypuppy3d.local',
      'a short request is read, with the name it was asked under')
html, _ = ask(b'GET / HTTP/1.1\r\n\r\n', old={'error': "Couldn't join that Wi-Fi."})
check("Couldn&#39;t join that Wi-Fi." in html, 'the form says why the board came back to setup')

# ---------- main.py stays out of the way with button B held ----------
def run_main(b_held, app_fails=False):
    seen = []

    class Pin:
        IN, PULL_UP = 0, 1

        def __init__(self, n, *a):
            seen.append(('pin', n))

        def value(self):
            return 0 if b_held else 1

    class Startup(types.ModuleType):
        pass

    def fake_import(name, *a, **k):
        if name == 'startup':
            seen.append('startup')
            return types.ModuleType('startup')
        if name == 'sky.app':
            seen.append('app')
            if app_fails:
                raise ValueError('broken update')
            return types.ModuleType('sky')
        return real_import(name, *a, **k)

    machine = types.SimpleNamespace(Pin=Pin, reset=lambda: seen.append('reset'))
    real_import = __builtins__.__import__ if hasattr(__builtins__, '__import__') else __import__
    saved = sys.modules.get('machine')
    sys.modules['machine'] = machine
    sleeps = []
    g = {'__name__': '__main__', '__builtins__': dict(vars(__import__('builtins')), __import__=fake_import,
                                                       print=lambda *a: None)}
    real_sleep = __import__('time').sleep
    __import__('time').sleep = lambda s: sleeps.append(s)
    try:
        exec(compile(open(os.path.join(ROOT, 'main.py')).read(), 'main.py', 'exec'), g)
    finally:
        __import__('time').sleep = real_sleep
        if saved is None:
            sys.modules.pop('machine', None)
        else:
            sys.modules['machine'] = saved
    return seen


check(run_main(True) == [('pin', 15)], 'with button B held main.py starts nothing, so Thonny has a quiet board')
check(run_main(False) == [('pin', 15), 'startup', 'app'], 'otherwise it runs startup.py, then the board program')
check(run_main(False, app_fails=True)[-1] == 'reset', 'a board program that stops with an error restarts the board')

# ---------- the flight card ----------
dal = dict(plane(flight='DAL1234', t='B738'), alt=12500, speed=251, miles=2.34, climb=1200, track=45, dir='SW')
ans = {'_airports': [{'iata': 'MCO', 'location': 'Orlando', 'name': 'Orlando International Airport'},
                     {'iata': 'ATL', 'location': 'Atlanta', 'name': 'Hartsfield-Jackson'}]}
leg = logic.leg_for(logic.route_airports(ans), dal)
check(leg == {'codes': 'MCO-ATL', 'from': 'Orlando', 'to': 'Atlanta', 'a': None, 'b': None},
      'a route gives the leg: its codes and the towns the airports serve')
lines, under, climb = logic.card(dal, leg, 0)
check(lines == ['DL1234', 'MCO-ATL', 'Delta'] and under == (('From', 'Orlando'), ('To', 'Atlanta'))
      and climb == 0, 'the card: flight number, route codes and the airline beside the logo, the airports under it')
mxy = dict(plane(flight='MXY284', t=''), alt=6000, miles=3.1, dir='N')
check(logic.card(mxy, leg, 0)[0] == ['MX284', 'MCO-ATL', 'Breeze'] and
      ('Breeze Airways', '3.1 mi N of you') in [logic.card(mxy, leg, ph)[1] for ph in range(3)],
      'a Breeze flight with a route names Breeze beside its logo, and Breeze Airways under it')
check(all(a[1] for a in logic.AIRLINES.values()), 'every airline with a logo has a name to show')
check([logic.card(dal, leg, ph)[1:] for ph in range(4)] ==
      [((('From', 'Orlando'), ('To', 'Atlanta')), 0), (('12,500 ft', 'Flying NE at 251 kt'), 1),
       (('Boeing 737-800', '2.3 mi SW of you'), 0),
       ((('From', 'Orlando'), ('To', 'Atlanta')), 0)],
      'the two lines under the logo take turns: the airports, the height and speed (with the climb mark), the '
      'airline and how far away; no departed line without airport positions')
check(logic.card(dal, leg, 1)[0] == lines, 'the three lines beside the logo stay put while the lines under it turn')
check(logic.card(dal, None, 0)[0] == ['DL1234', 'Delta', 'Boeing 737-800'] and
      [logic.card(dal, None, ph)[1][0] for ph in range(2)] == ['12,500 ft', 'Delta Air Lines'],
      'no route: the airline takes the second line, and no airports are guessed')
down = dict(dal, climb=-800)
check(logic.card(down, None, 0)[2] == -1 and logic.card(dict(dal, climb=100), None, 0)[2] == 0 and
      logic.card(dict(dal, climb=None), None, 0)[2] == 0 and logic.card(dal, None, 1)[2] == 0,
      'descending, level and unknown climbs, and the mark only on the height turn')
gen = dict(plane(flight='N172SP', t='C172'), reg='N172SP')
check(logic.card(gen, None, 0)[0] == ['N172SP', 'Private', 'Cessna 172'] and
      logic.card(gen, None, 1)[1][0] == 'Private', 'a plane with no airline says Private and names its type')
check(logic.card(dict(gen, type=''), None, 0)[0] == ['N172SP', 'Private', '5,000 ft'], 'or its height with no type')
check(logic.card(dict(dal, alt=None), None, 0)[1][0] == 'Height not known', 'no height is said plainly')
bare = dict(dal, track=None, speed=None, dir='')
check([logic.card(bare, leg, ph)[1] for ph in range(3)] ==
      [(('From', 'Orlando'), ('To', 'Atlanta')), ('12,500 ft', ''), ('Boeing 737-800', '2.3 mi away')],
      'a line with nothing to say is left blank')
# airports with positions: the leg it is on, and departed and arriving estimates
placed = {'_airports': [{'iata': 'MCO', 'name': 'Orlando International Airport', 'lat': 28.43, 'lon': -81.31},
                        {'iata': 'ATL', 'name': 'Hartsfield-Jackson Atlanta International Airport',
                         'location': 'Atlanta', 'lat': 33.64, 'lon': -84.43}]}
mid = dict(dal, lat=31.0, lon=-82.9, speed=450)
pleg = logic.leg_for(logic.route_airports(placed), mid)
check(pleg['to'] == 'Atlanta' and pleg['a'] == (28.43, -81.31), 'an airport name too long for a line gives its town')
t = logic.times_lines(mid, pleg)
check(t and t[0].startswith('Departed ~') and t[0].endswith(' ago') and t[1].startswith('Arriving in ~') and
      all(len(x) <= logic.BOTTOM_WIDTH for x in t), 'departed and arriving, marked as estimates, fit a line')
check([logic.card(mid, pleg, ph)[1] for ph in range(5)][1] == t, 'with airport positions the times take a turn')
check(logic.times_lines(dict(mid, lat=28.44, lon=-81.32), pleg)[0] == 'Just departed' and
      logic.times_lines(dict(mid, lat=33.63, lon=-84.42), pleg)[1] == 'Arriving now', 'just off and nearly there')
check(logic.times_lines(dict(mid, speed=None), pleg) is None and logic.times_lines(dict(mid, speed=40), pleg) is None
      and logic.times_lines(dict(mid, lat=45.0, lon=-70.0), pleg) is None and logic.times_lines(mid, leg) is None
      and logic.times_lines(mid, None) is None,
      'no times without a speed, when slow, when off the route, or without airport positions')
check([logic.duration_text(h) for h in (0.05, 0.4, 0.93, 1.5, 4.1, 11.4)] ==
      ['5 min', '25 min', '1 hr', '1.5 hr', '4 hr', '11 hr'], 'how long reads plainly')
three = logic.route_airports({'_airports': [{'iata': 'AAA', 'lat': 0, 'lon': 0}, {'iata': 'BBB', 'lat': 0, 'lon': 10},
                                            {'iata': 'CCC', 'lat': 0, 'lon': 20}]})
check(logic.leg_for(three, dict(mid, lat=0.1, lon=15))['codes'] == 'BBB-CCC' and
      logic.leg_for(three, dict(mid, lat=0.1, lon=4))['codes'] == 'AAA-BBB', 'a stopping flight shows the leg it is on')
check(logic.leg_for(logic.route_airports({'_airports': [{'iata': 'AAA'}, {'iata': 'BBB'}, {'iata': 'CCC'}]}),
                    mid)['codes'] == 'AAA-CCC', 'without positions, first to last')
check(logic.route_airports({'_airports': [{'iata': 'MCO', 'lat': 'x', 'lon': 200}, {'iata': 'ATL'}]})[0]['lat'] is None
      and logic.route_airports(None) == [] and logic.route_airports({'_airports': [{'iata': 'MCO'}, {'iata': 'MCO'}]})
      == [] and logic.route_airports({'plausible': False, '_airports': ans['_airports']}) == [],
      'bad positions are dropped; no route for nothing, a loop, or one the service doubts')
check(logic.airport_short('Westchester County Airport') == 'Westchester' and
      logic.airport_short('Vero Beach Municipal Airport', 'Vero Beach') == 'Vero Beach' and
      logic.airport_short('Westchester County', 'White Plains, New York') == 'White Plains' and
      logic.airport_short('San Francisco International Airport') == 'San Francisco' and
      logic.airport_short('Dallas/Fort Worth International Airport', 'Dallas-Fort Worth') == 'Dallas-Fort Worth' and
      logic.airport_short('<b>Bad\nName</b>') == '<b>Bad Name</b>'[:24], 'airport names made short')
check(logic.full_name(dict(dal, flight='SWA12')) == 'Southwest Airlines' and logic.full_name(gen) == '',
      "the airline's full name")
check(logic.badge_of(dal) == ('DL', 0xc8102e, 'logos/dal.bin'), 'an airline badge: its code, colour and logo file')
check(logic.badge_of(gen) == ('C172', logic.PLAIN, 'logos/gen_prop.bin'),
      'a small private plane shows its type, and the small plane picture when it is on the board')
# kinds of aircraft with no airline, and the military
heli = dict(gen, flight='N911HX', type='EC35')
jet = dict(gen, flight='N650GA', type='GLF6')
check([logic.kind_of(x) for x in (dal, gen, heli, dict(gen, type='', cat='A7'), jet, dict(gen, type='', cat='A2'))]
      == ['airline', 'plane', 'helicopter', 'helicopter', 'jet', 'jet'], 'airline, small plane, helicopter, jet')
check(logic.badge_of(heli)[2] == 'logos/gen_heli.bin' and logic.badge_of(jet)[2] == 'logos/gen_jet.bin' and
      logic.card(heli, None, 0)[0][1] == 'Helicopter' and logic.card(jet, None, 0)[0][1] == 'Private jet',
      'a helicopter and a business jet get their pictures and say what they are')
raw = {'ac': [{'hex': 'ae1234', 'flight': 'RCH871 ', 'lat': 28.6, 'lon': -81.3, 't': 'C17', 'alt_baro': 24000},
              {'hex': 'a12345', 'flight': 'DAL123 ', 'lat': 28.6, 'lon': -81.3, 'alt_baro': 9000, 'dbFlags': 1},
              {'hex': '43c123', 'flight': 'RRR123 ', 'lat': 28.6, 'lon': -81.3, 'alt_baro': 9000, 'dbFlags': 1},
              {'hex': 'a00001', 'flight': 'N1AB ', 'lat': 28.6, 'lon': -81.3, 'alt_baro': 3000, 'dbFlags': 2,
               'category': 'A1'}]}
mil = {x['flight']: x for x in logic.planes_from(raw, 28.54, -81.38)}
check(mil['RCH871']['mil'] == 'us' and mil['DAL123']['mil'] == 'us' and mil['RRR123']['mil'] == 'other' and
      mil['N1AB']['mil'] == '' and mil['N1AB']['cat'] == 'A1',
      'military from the U.S. military address block or the network database flag; other flags are not military')
check(logic.badge_of(mil['RCH871']) == ('MIL', logic.PLAIN, 'logos/mil.bin') and
      logic.card(mil['RCH871'], None, 0)[0] == ['RCH871', 'US Military', 'C17'] and
      logic.card(mil['RCH871'], None, 1)[1][0] == 'US Military',
      'the U.S. military gets the roundel and says US Military, with no route')
check(logic.airline_of(mil['DAL123']) is None and logic.badge_of(mil['RRR123'])[2] == '' and
      logic.card(mil['RRR123'], None, 0)[0][1] == 'Military',
      'a military flag beats a look-alike airline code, and another country\'s military gets no roundel')
edv = dict(dal, flight='EDV5123', type='CRJ9')
check(logic.badge_of(edv) == ('DL', 0xc8102e, 'logos/dal.bin') and logic.colour_of(edv) == 0xc8102e and
      logic.full_name(edv) == 'Endeavor Air for Delta' and logic.card(edv, None, 0)[0][:2] == ['9E5123', 'Delta Connection'],
      'a regional airline shows its parent\'s logo, colour and brand, with its own flight number and its own name')
rpa = dict(dal, flight='RPA4512', type='E75L')
check(logic.brand_name(rpa) == 'Republic' and logic.full_name(rpa) == 'Republic Airways' and
      logic.brand_name(dict(dal, flight='ENY3301')) == 'American Eagle' and
      logic.brand_name(dict(dal, flight='QXE2101')) == 'Alaska Airlines' and logic.brand_name(dal) == 'Delta',
      'Republic flies for several airlines, so it keeps its own name; one-partner regionals show their brand')
check(logic.badge_of(dict(dal, flight='SKW3344'))[2] == 'logos/skw.bin' and
      logic.badge_of(dict(dal, flight='RPA4521'))[2] == 'logos/rpa.bin',
      'SkyWest and Republic, which fly for several airlines, keep their own')
check(logic.type_name('B77W') == 'Boeing 777-300ER' and logic.type_name('ZZZZ') == 'ZZZZ', 'aircraft type names')
check(logic.miles_text(dict(dal, miles=12.6)) == '13 mi SW of you' and
      logic.miles_text(dict(dal, miles=12.6, dir='')) == '13 mi away', 'far flights in whole miles')
got = logic.planes_from({'ac': [{'hex': 'a', 'flight': 'DAL1', 'alt_baro': 3000, 'baro_rate': -960,
                                 'lat': 28.54, 'lon': -81.38}]}, 28.5384, -81.3789)
check(got and got[0]['climb'] == -960, 'the climb rate is read from the flight network')

# ---------- where updates may come from ----------
check(updater.allowed_source(updater.DEFAULT_SOURCE), 'the repository on GitHub serves the board its files')
check(updater.allowed_source('https://skypuppy3d.com/board/i75w/') and
      updater.allowed_source('https://boards.skypuppy3d.com/i75w/'), 'and so may skypuppy3d.com')
for bad in ('http://skypuppy3d.com/board/', 'https://skypuppy3d.com.evil.com/x/', 'https://evilskypuppy3d.com/x/',
            'https://raw.githubusercontent.com/someone/else/main/', 'https://skypuppy3d.com/x',
            'https://skypuppy3d.com/../x/', 'https://user@skypuppy3d.com/x/', 'https://skypuppy3d.com:444/x/', None):
    check(not updater.allowed_source(bad), 'never fetched from: ' + repr(bad))


class FakeResponse:
    def __init__(self, status, body, headers=None):
        self.status_code, self.body, self.headers = status, body, headers or {}
        self.raw = io.BytesIO(body)

    def read(self, n=1024):
        return self.raw.read(min(n, 13))     # a few bytes at a time, as a slow network gives them

    def json(self):
        return json.loads(self.body)

    def close(self):
        pass


class FakeSock:
    """A stand-in for a TLS connection. It hands the request to answer(host, request bytes), then gives back the
    answer a few bytes at a time, as a slow network would."""

    def __init__(self, host, answer, step=7):
        self.host, self.answer, self.step = host, answer, step
        self.sent, self.out, self.closed = b'', None, False

    def write(self, data):
        self.sent += bytes(data)
        return len(data)

    def read(self, n):
        if self.out is None:
            self.out = self.answer(self.host, self.sent)
        data, self.out = self.out[:min(n, self.step)], self.out[min(n, self.step):]
        return data

    def close(self):
        self.closed = True


def http_answer(status, body, headers=(), chunked=False, chunk=5):
    head = 'HTTP/1.1 %s\r\n' % status + ''.join('%s: %s\r\n' % kv for kv in headers)
    if chunked:
        parts = b''.join(b'%x;ext=1\r\n' % len(body[i:i + chunk]) + body[i:i + chunk] + b'\r\n'
                         for i in range(0, len(body), chunk))
        return (head + 'Transfer-Encoding: chunked\r\n\r\n').encode() + parts + b'0\r\nX-Trailer: 1\r\n\r\n'
    return (head + 'Content-Length: %d\r\n\r\n' % len(body)).encode() + body


# A throwaway signing key for these checks, made fresh by openssl on every run and deleted at the end; no private key
# is ever kept in the repository. OTHER_PEM stands for anyone else's key.
import atexit      # noqa: E402
import shutil      # noqa: E402
import importlib.util   # noqa: E402
_spec = importlib.util.spec_from_file_location('board_sign', os.path.join(HERE, 'board_sign.py'))
board_sign = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(board_sign)
KEY_DIR = tempfile.mkdtemp()
atexit.register(shutil.rmtree, KEY_DIR, True)
TEST_PEM, OTHER_PEM = os.path.join(KEY_DIR, 'test.pem'), os.path.join(KEY_DIR, 'other.pem')
for _pem in (TEST_PEM, OTHER_PEM):
    subprocess.run(['openssl', 'genrsa', '-out', _pem, '3072'], check=True, capture_output=True)
TEST_KEY_TEXT = board_sign.public_key_text(TEST_PEM)
next_version = [1000]


def give_key(drive):
    """Put the public key on a stand-in board, as loading the files over USB does."""
    write(drive, 'update_key.txt', TEST_KEY_TEXT)


def serve_updates(files, manifest=None, signature='good', version=None, tamper=None):
    """A stand-in for the board's source on the far side of the updater's own HTTP/1.1 client. The list comes in
    chunks, the files with Content-Length. The list is signed with TEST_PEM and gets a new, higher version each time,
    unless signature says otherwise: 'missing' (no manifest.sig), 'other' (signed with someone else's key), or any
    other text to send as it is. tamper changes the list's bytes after it was signed."""
    asked = []
    man = dict(manifest) if manifest is not None else {'files': {
        k: {'sha': __import__('hashlib').sha256(v).hexdigest(), 'size': len(v)} for k, v in files.items()}}
    if version is None:
        next_version[0] += 1
        version = next_version[0]
    if version is not False and 'version' not in man:
        man['version'] = version
    body = json.dumps(man).encode()
    if signature == 'good':
        sig = board_sign.sign(TEST_PEM, body).encode()
    elif signature == 'other':
        sig = board_sign.sign(OTHER_PEM, body).encode()
    elif signature == 'missing':
        sig = None
    else:
        sig = signature.encode()
    if tamper:
        body = tamper(body)

    def answer(host, sent):
        line = sent.split(b'\r\n', 1)[0].decode()
        asked.append('https://' + host + line.split(' ')[1])
        path = line.split(' ')[1].split('/board/i75w/', 1)[-1]
        if not line.endswith(' HTTP/1.1') or b'\r\nHost: ' + host.encode() + b'\r\n' not in sent:
            return http_answer('426 Upgrade Required', b'')
        if path == 'manifest.json':
            return http_answer('200 OK', body, chunked=True, chunk=40)
        if path == 'manifest.sig' and sig is not None:
            return http_answer('200 OK', sig + b'\n')
        if path in files:
            return http_answer('200 OK', files[path])
        return http_answer('404 Not Found', b'')

    def connect(host, port, secure, timeout):
        assert secure and port == 443
        return FakeSock(host, answer)
    return connect, asked


with tempfile.TemporaryDirectory() as drive:
    store_on(drive)
    updater.free_bytes = lambda: 10 * 1024 * 1024
    updater.make_folders = lambda p: os.makedirs(os.path.dirname(os.path.join(drive, p)) or drive, exist_ok=True)
    write(drive, 'sky/app.py', 'old app')
    write(drive, 'sky/gone.py', 'old')
    old_man = {'files': {'sky/app.py': {'sha': 'c' * 64, 'size': 7}, 'sky/gone.py': {'sha': 'd' * 64, 'size': 3}}}
    write(drive, 'manifest.json', json.dumps(old_man))
    fake, asked = serve_updates({'sky/app.py': b'new app', 'sky/net.py': b'new net'})
    updater._connect = fake
    check(updater.check() is False and asked == [] and read(drive, 'update.todo') is None,
          'a board with no key loaded takes no update at all, and does not even ask')
    give_key(drive)
    check(updater.check() is True, 'a new version with a good signature is downloaded and the board asks to restart')
    check(asked[:2] == [updater.DEFAULT_SOURCE + 'manifest.json', updater.DEFAULT_SOURCE + 'manifest.sig'],
          'the board fetches the list and its signature')
    check(read(drive, 'sky/app.py.new') == 'new app' and read(drive, 'sky/net.py.new') == 'new net' and
          read(drive, 'sky/app.py') == 'old app', 'the new files wait beside the old ones')
    check(read(drive, 'update.todo') == 'put sky/app.py\nput sky/net.py\ndel sky/gone.py\nput manifest.json\nend\n',
          'and the to-do list names them, the dropped file and the new list')
    run_startup(drive)
    check(read(drive, 'sky/app.py') == 'new app' and read(drive, 'sky/gone.py') is None and
          updater.update_on_trial(), 'startup.py swaps the downloaded version in and puts it on trial')
    check(updater.check() is False, 'no new update is fetched while one is on trial')
    updater.update_worked()
    asked.clear()
    check(updater.check() is False and asked == [updater.DEFAULT_SOURCE + 'manifest.json',
                                                  updater.DEFAULT_SOURCE + 'manifest.sig'],
          'once it proved itself, the next look finds nothing new and downloads nothing')

with tempfile.TemporaryDirectory() as drive:
    store_on(drive)
    give_key(drive)
    write(drive, 'sky/app.py', 'old app')
    man = {'files': {'sky/app.py': {'sha': 'e' * 64, 'size': 7}}}
    fake, asked = serve_updates({'sky/app.py': b'new app'}, man)
    updater._connect = fake
    check(updater.check() is False and read(drive, 'sky/app.py.new') is None and read(drive, 'update.todo') is None,
          'a download whose checksum does not match is thrown away')
    fake, asked = serve_updates({'sky/app.py': b'a much longer file than the list says'},
                                {'files': {'sky/app.py': {'sha': 'e' * 64, 'size': 7}}})
    updater._connect = fake
    check(updater.check() is False and read(drive, 'sky/app.py.new') is None, 'and so is one longer than listed')
    fake, asked = serve_updates({}, {'files': {}, 'moved_to': 'https://boards.skypuppy3d.com/i75w/'})
    updater._connect = fake
    check(updater.check() is False and read(drive, 'update_from.txt') == 'https://boards.skypuppy3d.com/i75w/',
          'a list that says the files moved is followed from the next look')
    check(updater.source() == 'https://boards.skypuppy3d.com/i75w/', 'and the board asks the new address')
    write(drive, 'update_from.txt', 'https://evil.example.com/x/')
    check(updater.source() == updater.DEFAULT_SOURCE, 'an address that is not allowed is never followed')
    os.remove(os.path.join(drive, 'update_from.txt'))
    fake, asked = serve_updates({}, {'files': {}, 'moved_to': 'https://evil.example.com/x/'})
    updater._connect = fake
    check(updater.check() is False and read(drive, 'update_from.txt') is None, 'nor is a move to anywhere else')

# ---------- the signature on the update list ----------
APP = {'sky/app.py': b'new app'}
APP_SHA = __import__('hashlib').sha256(b'new app').hexdigest()


def nothing_taken(drive):
    return read(drive, 'sky/app.py.new') is None and read(drive, 'update.todo') is None and \
        read(drive, 'manifest.json.new') is None


key = board_sign.key_from_text(TEST_KEY_TEXT)
data = b'{"files": {}}'
good = board_sign.sign(TEST_PEM, data)
check(key is not None and updater.signed(key, data, good), 'a signature made by openssl checks out on the board')
check(updater.signed(key, data, good.upper() + '\n'), 'whatever case it is written in')
check(not updater.signed(key, data + b' ', good), 'a list changed by one byte fails its signature')
check(not updater.signed(key, data, board_sign.sign(OTHER_PEM, data)), 'a signature from another key fails')
for bad in ('', 'zz' * 384, good[:-2], good + '00', '00' * 384, 'ff' * 384, '0x' + good[2:], None):
    check(not updater.signed(key, data, bad), 'a broken signature fails: %r' % (bad or '')[:12])
check(not updater.signed(None, data, good), 'with no key, nothing checks out')
for text in ('', 'rsa3072-sha256', TEST_KEY_TEXT.replace('10001', '3'), TEST_KEY_TEXT.replace('rsa3072', 'rsa2048'),
             'rsa3072-sha256\n' + '1' * 768 + '\n10001\n', 'rsa3072-sha256\n7f' + 'f' * 766 + '\n10001\n',
             'rsa3072-sha256\n' + 'g' * 768 + '\n10001\n', TEST_KEY_TEXT + 'extra'):
    check(board_sign.key_from_text(text) is None, 'a key file that is not a full key is refused: %r' % text[:20])
check(not updater.safe_path('update_key.txt') and not updater.safe_path('manifest.sig'),
      'an update can never replace the key or the signature')

_t = {}
exec(compile(open(os.path.join(ROOT, '..', 'i75w_tests', 'sky_sign_test.py')).read().split('print(')[0].replace(
    'from sky import updater', ''), 'sky_sign_test.py', 'exec'), {'updater': updater, 'time': None}, _t)
check(updater.signed(_t['KEY'], _t['MESSAGE'], _t['SIGNATURE']), 'the board\'s signature timing test holds a good signature')

with tempfile.TemporaryDirectory() as drive:
    store_on(drive)
    give_key(drive)
    write(drive, 'sky/app.py', 'old app')
    write(drive, 'manifest.json', json.dumps({'files': {'sky/app.py': {'sha': 'c' * 64, 'size': 7}}, 'version': 500}))

    def tries(what, **kw):
        fake, asked = serve_updates(APP, **kw)
        updater._connect = fake
        check(updater.check() is False and nothing_taken(drive), what)
        return asked

    tries('a list whose bytes were changed after signing is refused',
          tamper=lambda b: b.replace(APP_SHA.encode(), b'e' * 64))
    tries('a list with no signature beside it is refused', signature='missing')
    tries('a list signed with someone else\'s key is refused', signature='other')
    tries('a list with a signature that is not hex is refused', signature='not a signature')
    tries('a signed list older than the one the board has is refused', version=400)
    tries('so is the same version sent again', version=500)
    tries('and a signed list with no version', version=False)
    tries('a list that says the files moved is ignored unless it is signed', signature='missing',
          manifest={'files': {}, 'moved_to': 'https://boards.skypuppy3d.com/i75w/'})
    check(read(drive, 'update_from.txt') is None, 'so the board stays where it was')
    fake, asked = serve_updates({'sky/app.py': b'not the app the list names'},
                                {'files': {'sky/app.py': {'sha': APP_SHA, 'size': 7}}})
    updater._connect = fake
    check(updater.check() is False and nothing_taken(drive), 'a file changed on the way fails the signed checksum')
    fake, asked = serve_updates(APP, version=501)
    updater._connect = fake
    check(updater.check() is True and read(drive, 'sky/app.py.new') == 'new app', 'a newer signed list is taken')
    check(json.loads(read(drive, 'manifest.json.new'))['version'] == 501,
          'and the board keeps the signed list exactly as it came')

    # rollback still works with a signed update: three starts that stop early bring the earlier version back
    for _ in range(4):
        run_startup(drive)
    check(read(drive, 'sky/app.py') == 'old app' and json.loads(read(drive, 'manifest.json'))['version'] == 500,
          'a signed update that keeps failing is taken back, with the earlier list')
    check(json.loads(read(drive, 'manifest.refused'))['version'] == 501, 'and the failed signed list is set aside')
    updater._connect = fake
    check(updater.check() is False and nothing_taken(drive), 'so the same signed list is not fetched again')
    fake, asked = serve_updates({'sky/app.py': b'fixed app'}, version=502)
    updater._connect = fake
    check(updater.check() is True and read(drive, 'sky/app.py.new') == 'fixed app',
          'and the next signed version is taken as usual')

# ---------- the board's HTTP/1.1 client, in sky/http.py and the updater's own copy ----------
from sky import http as httpmod   # noqa: E402

src = open(os.path.join(ROOT, 'sky', 'http.py')).read()
check(src[src.index('LINE_MOST = '):] in open(os.path.join(ROOT, 'sky', 'updater.py')).read(),
      "the updater's copy of the HTTP client matches sky/http.py")
for name, mod in (('sky/http.py', httpmod), ('sky/updater.py', updater)):
    sent = []

    def using(answer, step=7):
        def connect(host, port, secure, timeout):
            sock = FakeSock(host, answer, step)
            sent.append(sock)
            return sock
        mod._connect = connect

    using(lambda h, req: http_answer('200 OK', b'{"ac": [1, 2]}', [('Date', 'Wed, 02 Dec 2026 00:10:36 GMT')]))
    r = mod.request('GET', 'https://api.adsb.lol/v2/point/41.3000/-73.3800/9', None, {'User-Agent': 'x'}, 5)
    req = sent[-1].sent.decode()
    check(req.startswith('GET /v2/point/41.3000/-73.3800/9 HTTP/1.1\r\nHost: api.adsb.lol\r\n') and
          'Connection: close' in req and 'User-Agent: x' in req and req.endswith('\r\n\r\n'),
          name + ': asks in HTTP/1.1 with Host and Connection: close')
    check(r.status_code == 200 and r.headers.get('date', '').startswith('Wed') and r.json() == {'ac': [1, 2]},
          name + ': reads an answer sent with Content-Length')
    body = b'{"files": {"a": "' + b'x' * 300 + b'"}}'
    using(lambda h, req: http_answer('200 OK', body, chunked=True, chunk=17), step=3)
    check(mod.request('GET', 'https://h/x').json()['files']['a'] == 'x' * 300,
          name + ': reads an answer sent in chunks, with chunk extensions and a trailer')
    using(lambda h, req: b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\nuntil the end')
    check(mod.request('GET', 'https://h/x').content == b'until the end', name + ': reads to the end with no length')
    using(lambda h, req: http_answer('200 OK', b'abcdefghij' * 10, chunked=True, chunk=13))
    r = mod.request('GET', 'https://h/x')
    pieces = []
    while True:
        piece = r.raw.read(8)
        if not piece:
            break
        pieces.append(piece)
    check(b''.join(pieces) == b'abcdefghij' * 10 and max(len(x) for x in pieces) <= 8,
          name + ': streams a chunked answer a piece at a time, for downloads')
    using(lambda h, req: http_answer('200 OK', b'{"ok": 1}'))
    mod.request('POST', 'https://h/api/0/routeset', '{"planes": []}', {'Content-Type': 'application/json'})
    check(sent[-1].sent.endswith(b'Content-Length: 14\r\n\r\n{"planes": []}'), name + ': sends a body with its length')
    answers = iter([b'HTTP/1.1 308 Permanent Redirect\r\nLocation: /api/0/routeset/\r\nContent-Length: 0\r\n\r\n',
                    http_answer('200 OK', b'[]')])
    using(lambda h, req: next(answers))
    r = mod.request('POST', 'https://h/api/0/routeset', '{"planes": []}', {'Content-Type': 'application/json'})
    check(r.status_code == 200 and sent[-1].sent.startswith(b'POST /api/0/routeset/ HTTP/1.1') and
          sent[-1].sent.endswith(b'{"planes": []}'), name + ': a POST follows a 307 or 308 redirect with its body')
    using(lambda h, req: http_answer('200 OK', b'0123456789')[:-4])
    r = mod.request('GET', 'https://h/x')
    try:
        r.content
        cut = False
    except OSError:
        cut = True
    check(cut, name + ': an answer cut short is an error, not half a file')
    using(lambda h, req: b'HTTP/1.1 200 OK\r\nX: ' + b'y' * 5000 + b'\r\n\r\n')
    try:
        mod.request('GET', 'https://h/x')
        refused = False
    except OSError:
        refused = True
    check(refused, name + ': a header line that never ends is refused')
    using(lambda h, req: http_answer('403 Forbidden', b'no'))
    check(mod.request('GET', 'https://h/x').status_code == 403, name + ': a refusal comes back as its code')
    hosts = []

    def moved(h, req):
        hosts.append(h + req.split(b' ')[1].decode())
        if len(hosts) == 1:
            return http_answer('301 Moved Permanently', b'', [('Location', '/points/41.3,-73.38')])
        return http_answer('200 OK', b'{"properties": {}}')
    using(moved)
    r = mod.request('GET', 'https://api.weather.gov/points/41.3000,-73.3800')
    check(r.json() == {'properties': {}} and hosts[-1] == 'api.weather.gov/points/41.3,-73.38',
          name + ': follows a redirect on the same site')
    r.close()
    check(sent[-2].closed and sent[-1].closed, name + ': the redirect\'s connection and the answer\'s are closed')
    using(lambda h, req: http_answer('302 Found', b'', [('Location', 'http://plain.example.com/')]))
    try:
        mod.request('GET', 'https://h/x')
        followed = True
    except OSError:
        followed = False
    check(not followed, name + ': never follows a redirect to a plain http address')
    using(lambda h, req: http_answer('302 Found', b'', [('Location', 'https://elsewhere.example.com/x')]))
    check(mod.request('GET', 'https://h/x', None, None, 5, 0).status_code == 302,
          name + ': with redirects off, a redirect is just an answer')
updater._connect = lambda *a: (_ for _ in ()).throw(OSError('no network in the checks'))

# ---------- stand-ins for Pimoroni's modules, for the screen, setup and internet code ----------
class FakeGraphics:
    def __init__(self):
        self.calls, self.font, self.off = [], 'bitmap8', []

    def create_pen(self, r, g, b):
        assert all(0 <= v <= 255 for v in (r, g, b))
        return (r << 16) | (g << 8) | b

    def set_pen(self, p):
        self.calls.append(('pen', p))

    def clear(self):
        self.calls = [('clear',)]

    def set_font(self, f):
        self.font = f

    def measure_text(self, text, scale=1, spacing=1):
        return len(text) * (6 if self.font == 'bitmap8' else 5) * scale

    def text(self, text, x, y, wrap=-1, scale=1):
        self.calls.append(('text', text, x, y, scale))
        if x < 0 or y < 0 or x + self.measure_text(text, scale) > 129 or y + 8 * scale > 64:
            self.off.append(text)

    def rectangle(self, x, y, w, h):
        self.calls.append(('rect', x, y, w, h))
        if x < 0 or y < 0 or x + w > 128 or y + h > 64:
            self.off.append(('rect', x, y, w, h))

    def triangle(self, *a):
        self.calls.append(('tri',) + a)

    def pixel(self, x, y):
        self.calls.append(('px', x, y))

    def circle(self, x, y, r):
        self.calls.append(('circle', x, y, r))
        if x - r < 0 or y - r < 0 or x + r > 127 or y + r > 63:
            self.off.append(('circle', x, y, r))

    def get_bounds(self):
        return 128, 64


class FakeI75:
    PANEL_GENERIC, PANEL_FM6126A = 0, 1
    DISPLAY_INTERSTATE75_128X64 = 'd128x64'
    pushed = []
    every = []    # every frame these checks push, kept even where pushed is emptied

    COLOR_ORDER_RGB, COLOR_ORDER_RBG, COLOR_ORDER_GRB, COLOR_ORDER_GBR, COLOR_ORDER_BRG, COLOR_ORDER_BGR = range(6)
    made = []

    def __init__(self, display, panel_type=0, stb_invert=False, color_order=0):
        self.display = FakeGraphics()
        self.held = set()
        FakeI75.made.append((panel_type, color_order))

    def update(self, g=None):
        FakeI75.pushed.append(list(self.display.calls))
        FakeI75.every.append(FakeI75.pushed[-1])

    def switch_pressed(self, n):
        return n in self.held

    def set_led(self, r, g, b):
        pass


sys.modules['interstate75'] = types.SimpleNamespace(Interstate75=FakeI75, SWITCH_A=0, SWITCH_B=1)
for m in ('sky.screen', 'sky.setup', 'sky.net'):
    sys.modules.pop(m, None)
from sky import screen as scr   # noqa: E402

with tempfile.TemporaryDirectory() as d:
    pf = os.path.join(d, 'panel.txt')
    check(scr.panel_settings(pf) == ('generic', 'rgb'), 'with no panel.txt the board uses generic panels, red-green-blue')
    for text, want in (('fm6126a bgr\n', ('fm6126a', 'bgr')), ('GENERIC GRB', ('generic', 'grb')),
                       ('junk', ('generic', 'rgb')), ('fm6126a purple', ('fm6126a', 'rgb'))):
        with open(pf, 'w') as f:
            f.write(text)
        check(scr.panel_settings(pf) == want, 'panel.txt %r is read as %r' % (text.strip(), want))
    real_file = scr.PANEL_FILE
    scr.PANEL_FILE = pf
    scr.panel_settings.__defaults__ = (pf,)
    with open(pf, 'w') as f:
        f.write('fm6126a gbr\n')
    scr.Screen()
    check(FakeI75.made[-1] == (FakeI75.PANEL_FM6126A, FakeI75.COLOR_ORDER_GBR),
          'the board drives the panels the way the panel test saved')
    scr.PANEL_FILE = real_file
    scr.panel_settings.__defaults__ = (real_file,)
_app_src = open(os.path.join(ROOT, 'sky', 'app.py')).read()
check(_app_src.index('panels = early_panels()') < _app_src.index('from sky import logic') and
      'screen = Screen(panels)' in _app_src and 'from sky' not in _app_src[:_app_src.index('panels = early_panels()')],
      'the board makes the panels first, before reading its program, so their 32 KB buffers are found in one piece')
check(not updater.safe_path('panel.txt') or 'panel.txt' not in json.load(open(os.path.join(ROOT, 'manifest.json')))['files'],
      'panel.txt is never in the update list')
s = scr.Screen()
s.flight(logic.badge_of(dal), *logic.card(dal, leg, 0)[:2], 0, logic.colour_of(dal))
texts = [c[1] for c in s.g.calls if c[0] == 'text']
check('DL' in texts and 'DL1234' in texts and 'MCO-ATL' in texts and 'Orlando' in texts and
      'Atlanta' in texts, 'a flight card draws the badge, the lines beside it and the two under it')
check(all(c[3] >= scr.UNDER_Y[0] and c[2] < scr.LEFT for c in s.g.calls if c[0] == 'text' and
          c[1] in ('Orlando', 'Atlanta')), 'the two lines under the logo run the full width')
names = [c for c in s.g.calls if c[0] == 'text' and c[1] in ('Orlando', 'Atlanta')]
labels = [c for c in s.g.calls if c[0] == 'text' and c[1] in ('From', 'To')]
check(len(labels) == 2 and len(names) == 2 and names[0][2] == names[1][2] > max(c[2] for c in labels) and
      abs(labels[0][3] - names[0][3]) <= 1 and abs(labels[1][3] - names[1][3]) <= 1,
      'the airports read From and To, the labels before the names and the two names lined up')
check(not s.g.off, 'nothing on the flight card runs off the panels')
check(any(c[0] == 'text' and c[1] == 'DL1234' and c[2] >= scr.LEFT for c in s.g.calls) and
      all(c[2] < scr.LEFT for c in s.g.calls if c[0] == 'text' and c[1] == 'DL'),
      'the badge sits in the left third and the flight in the right two thirds')
n = len(FakeI75.pushed)
s.flight(logic.badge_of(dal), *logic.card(dal, leg, 0)[:2], 0, logic.colour_of(dal))
check(len(FakeI75.pushed) == n, 'the same card is not drawn again')
s.flight(logic.badge_of(dal), *logic.card(dal, leg, 1)[:2], 1, logic.colour_of(dal), True)
tri = [c for c in s.g.calls if c[0] == 'tri']
check(tri and all(scr.UNDER_Y[0] <= c[2] <= scr.UNDER_Y[0] + 8 for c in tri) and not s.g.off,
      'the climb mark sits after the height, and the flash draws')
s.flight(('C172', logic.PLAIN, ''), ['A very long callsign line', 'Something long as well', 'And a third one'],
         ('Dallas-Fort Worth International', 'Departed ~11 hr ago and more'), 0)
check(not s.g.off, 'long lines are made smaller or cut so they stay on the panels')
def frame_amps(calls):
    """What a pushed frame asks of the supply, worked out again from what was drawn: each shape's box clipped to the
    panels, words at half their row, as the board counts them."""
    weight, light = 0, 0
    for c in calls:
        if c[0] == 'pen':
            p = c[1]
            weight = ((p >> 16) & 255) + ((p >> 8) & 255) + (p & 255)
        elif c[0] == 'rect':
            x, y, w, h = c[1:5]
            light += max(0, min(x + w, 128) - max(x, 0)) * max(0, min(y + h, 64) - max(y, 0)) * weight
        elif c[0] == 'px':
            light += weight
        elif c[0] == 'circle':
            light += (2 * c[3] + 1) ** 2 * weight
        elif c[0] == 'tri':
            xs, ys = c[1::2], c[2::2]
            light += (max(xs) - min(xs) + 1) * (max(ys) - min(ys) + 1) * weight
        elif c[0] == 'text':
            light += len(c[1]) * 6 * c[4] * 4 * c[4] * weight
    return scr.screen_amps(light)


def brightest(calls):
    return max([max((p >> 16) & 255, (p >> 8) & 255, p & 255) for p in (c[1] for c in calls if c[0] == 'pen')] or [0])


check(brightest(FakeI75.pushed[-1]) == 255 and frame_amps(FakeI75.pushed[-1]) <= scr.BUDGET_AMPS,
      'a flight card is mostly dark, so it shows at full brightness and stays inside the power budget')
s.night(True)
s.page('Now 72F Partly Cloudy', ['Today 81F Sunny and', 'warm'])
check(brightest(s.g.calls) <= int(255 * scr.NIGHT) and brightest(s.g.calls) >= int(255 * scr.NIGHT) - 1
      and not s.g.off, 'late at night everything is dimmer, by the night share')
s.night(False)
s.clock('10:04 AM', 'Sun Nov 22')
check(not s.g.off and brightest(s.g.calls) == 255, 'the clock fits the panels and shows at full brightness by day')
# power: one 5 volt 4 amp supply runs the controller and both panels, so no screen may ask more than the budget
check(scr.BUDGET_AMPS <= scr.SUPPLY_AMPS - 0.25 and 0 < scr.NIGHT < scr.BRIGHT <= 1.0,
      'the budget stays inside the supply, and night is dimmer than day')
check(scr.fit_level(1.0, 128 * 64 * 765) is not None and scr.fit_level(1.0, 128 * 64 * 765 // 10) is None,
      'an all-white screen is over the budget at full; one lit a tenth is not')


@scr.budget
def all_white(self, colour=0xffffff):
    if not self._start(('white', colour)):
        return
    self.pen(colour, lift=False)
    self.g.rectangle(0, 0, 128, 64)
    self._finish()


n = len(FakeI75.pushed)
all_white(s)
white = FakeI75.pushed[n:]
check(len(white) == 1 and frame_amps(white[0]) <= scr.BUDGET_AMPS and 80 <= brightest(white[0]) <= 100,
      'an all-white screen is drawn again dimmer before it shows, about 0.36 of full (%d of 255, %.2f amps)'
      % (brightest(white[0]) if white else 0, frame_amps(white[0]) if white else 0))
check(s.drawn == brightest(white[0]) / 255 or abs(s.drawn - brightest(white[0]) / 255) < 0.01,
      'the screen remembers the level it was drawn at')
s.night(True)
n = len(FakeI75.pushed)
all_white(s)
check(len(FakeI75.pushed) == n + 1 and frame_amps(FakeI75.pushed[-1]) <= scr.BUDGET_AMPS,
      'at night an all-white screen still fits the budget')
s.night(False)
s.clock('10:05 AM', 'Sun Nov 22')
check(brightest(s.g.calls) == 255, 'after a bright screen, the next dark one is back at full brightness')
s.shown = None
# ---------- the waiting puppy ----------
real_brand = scr.BRAND_DIR
scr.BRAND_DIR = os.path.join(d0 := tempfile.mkdtemp(), 'none') + '/'
b = scr.Screen()
b.waiting('Joining Wi-Fi', 'Home')
check([c[1] for c in b.g.calls if c[0] == 'text'] == ['Joining Wi-Fi', 'Home'],
      'without the puppy\'s file a waiting screen is a plain message')
n = len(FakeI75.pushed)
b.spin()
check(len(FakeI75.pushed) == n, 'with no puppy there is nothing to spin')
scr.BRAND_DIR = os.path.join(ROOT, 'brand') + '/'
check(os.path.getsize(scr.BRAND_DIR + scr.PUPPY_FILE) == 40 * 40 * 3, 'the puppy file is whole')
b = scr.Screen()
b.waiting('Joining Wi-Fi', 'Home')
rects = [c for c in b.g.calls if c[0] == 'rect']
pens = [c[1] for c in b.g.calls if c[0] == 'pen']
check(len(rects) > 40 and not b.g.off and all(c[4] == 1 for c in rects), 'the puppy draws a row at a time')
check(frame_amps(FakeI75.pushed[-1]) <= scr.BUDGET_AMPS and brightest(b.g.calls) == 255,
      'the puppy shows at full brightness and stays inside the power budget')
texts = [c for c in b.g.calls if c[0] == 'text']
check([c[1] for c in texts] == ['Joining Wi-Fi', 'Home'] and all(c[2] == 50 for c in texts) and not b.g.off,
      'the waiting screen shows the puppy with its two lines beside it')
first_ball = b.ball
moves = []
for _ in range(logic.WAIT_STEPS):
    n = len(b.g.calls)
    b.spin()
    moves.append(b.g.calls[n:])
check(b.ball == first_ball and b.ball != logic.ball_spot(1), 'twelve spins take the ball once round the collar')
check(all(m and all(c[0] in ('pen', 'px') for c in m) and len([c for c in m if c[0] == 'px']) <= 18 for m in moves),
      'each spin only redraws where the ball was and where it is')


def scaled(colour, level=scr.BRIGHT):
    return (int(((colour >> 16) & 255) * level) << 16 | int(((colour >> 8) & 255) * level) << 8 |
            int((colour & 255) * level))


face_lit = []
for step, m in enumerate(moves, 1):
    pen = None
    for c in m:
        if c[0] == 'pen':
            pen = c[1]
        elif c[0] == 'px':
            x, y = c[1] - scr.PUPPY_AT[0], c[2] - scr.PUPPY_AT[1]
            span = b.face[y]
            if span and span[0] <= x <= span[1] and pen != scaled(b._puppy_at(x, y)):
                face_lit.append((step, x, y))
check(not face_lit and any(sp for sp in b.face), 'as the ball goes round, no light of his face, nose or mouth changes')
check(all(scr.PUPPY_AT[0] <= c[1] < scr.PUPPY_AT[0] + 40 and scr.PUPPY_AT[1] <= c[2] < scr.PUPPY_AT[1] + 40
          for m in moves for c in m if c[0] == 'px'), 'the ball stays on the puppy')
n = len(FakeI75.pushed)
b.waiting('Joining Wi-Fi', 'Home')
check(len(FakeI75.pushed) == n, 'asking for the same waiting screen again keeps the ball going instead of redrawing')
b.clock('10:04 AM', 'Sun Nov 22')
n = len(FakeI75.pushed)
b.spin()
check(len(FakeI75.pushed) == n, 'spin does nothing once another screen shows')
scr.BRAND_DIR = real_brand
_pt = open(os.path.join(ROOT, '..', 'i75w_tests', 'sky_panel_test.py')).read()
_pt_bright = float(re.search(r'^BRIGHT = ([0-9.]+)', _pt, re.M).group(1))
check(scr.PANELS * scr.PANEL_AMPS * _pt_bright + scr.CONTROLLER_AMPS <= scr.BUDGET_AMPS + 0.2 and
      re.search(r'^ALL_WHITE = BRIGHT\b', _pt, re.M) is not None and 'level = min(level, BRIGHT)' in _pt,
      "the panel test's all-white screen stays inside the supply")
with tempfile.TemporaryDirectory() as drive:
    os.makedirs(os.path.join(drive, 'logos'))
    with open(os.path.join(drive, 'logos', 'dal.bin'), 'wb') as f:
        f.write(bytes([200, 0, 0]) * (40 * 40))
    real_open = open
    scr.open = lambda p, *a, **k: real_open(os.path.join(drive, p.lstrip('/')), *a, **k)
    s.night(False)
    s.flight(logic.badge_of(dal), ['DL1234'], ('MCO', 'ATL'), 0, logic.colour_of(dal))
    px = [c for c in s.g.calls if c[0] == 'px']
    check(len(px) == 1600 and all(0 < x <= 40 and 1 < y <= 42 for _, x, y in px),
          'a logo file is drawn 40 by 40 in the left third')
    with open(os.path.join(drive, 'logos', 'dal.bin'), 'wb') as f:
        f.write(b'short')
    s.logo_name = None
    s.flight(logic.badge_of(dal), ['DL1234 '], ('MCO', 'ATL'), 0, logic.colour_of(dal))
    check(not [c for c in s.g.calls if c[0] == 'px'] and 'DL' in [c[1] for c in s.g.calls if c[0] == 'text'],
          'a broken logo file falls back to the badge')
    del scr.open

# ---------- setup mode's connection for web.py ----------
sys.modules['network'] = types.SimpleNamespace(STA_IF=0, AP_IF=1, STAT_WRONG_PASSWORD=-3, STAT_NO_AP_FOUND=-2,
                                               STAT_CONNECT_FAIL=-1, STAT_CONNECTING=1, STAT_GOT_IP=3,
                                               country=lambda c: None, WLAN=None)
sys.modules['machine'] = types.SimpleNamespace(reset=lambda: None)
from sky import setup   # noqa: E402

a, b = socket.socketpair()
a.sendall(b'GET / HTTP/1.1\r\nHost: 192.168.4.1\r\n\r\n')
choice = web.handle(setup.Conn(b), ['Home'], {}, lookup, TOKEN)
b.close()
got = b''
while True:
    chunk = a.recv(4096)
    if not chunk:
        break
    got += chunk
a.close()
check(got.startswith(b'HTTP/1.1 200') and b'Set up your SkyPuppy3D' in got and choice is None,
      'setup mode serves the simple setup through MicroPython-style sockets')


class Scanner:
    def __init__(self, i):
        pass

    def active(self, *a):
        return True

    def scan(self):
        return [(b'Weak', b'', 1, -80, 3, 0), (b'Home', b'', 6, -40, 3, 0), (b'', b'', 1, -50, 0, 1),
                (b'Home', b'', 11, -60, 3, 0), (b'\xff\xfe', b'', 1, -30, 3, 0)]


sys.modules['network'].WLAN = Scanner
check(setup.heard_networks() == ['Home', 'Weak'], 'the setup page lists heard networks, strongest first, once each')

# ---------- when the saved Wi-Fi is gone (a board that has moved house) ----------
check(logic.AWAY_TRIES >= 4 and logic.AWAY_RETRY == 600, 'setup opens by itself after a few failed tries, and gives up '
      'after ten quiet minutes')
check(logic.away_why('Greer Home', 'Network not found') ==
      "Couldn't find Greer Home. Pick the Wi-Fi network where the board is now." and
      'password' in logic.away_why('Greer Home', 'Wrong password'), 'the setup page says why it opened by itself')
check(logic.away_lines('Greer Home', 'Network not found') == ['Greer Home', 'Pick your Wi-Fi', 'on your phone'] and
      logic.away_lines('X', 'Wrong password')[1] == 'Check its password', 'the board says why on its own screen too')
check(logic.setup_gives_up(600, 601, False) and not logic.setup_gives_up(600, 601, True) and
      not logic.setup_gives_up(600, 300, False) and not logic.setup_gives_up(None, 99999, False),
      'setup mode gives up only when it opened by itself, no phone is on it, and ten minutes have passed')
_app = open(os.path.join(ROOT, 'sky', 'app.py')).read()
check("not config.get('fresh') and tries >= logic.AWAY_TRIES" in _app and 'logic.AWAY_RETRY)' in _app,
      'a board whose saved Wi-Fi is gone opens setup by itself, with the ten-minute retry')


class FakeUdp:
    def __init__(self, n):
        self.n, self.sent = n, 0

    def recvfrom(self, size):
        if self.n <= 0:
            raise OSError(11)
        self.n -= 1
        return b'not a query', ('192.168.4.2', 5353)

    def sendto(self, data, to):
        self.sent += 1


check(setup.answer_names(FakeUdp(2), '192.168.4.1') == 2 and setup.answer_names(FakeUdp(0), '192.168.4.1') == 0,
      'setup mode counts the name lookups it answers, to know a phone is using it')


class Ap:
    def __init__(self, stations):
        self.stations = stations

    def status(self, what=None):
        if self.stations is None:
            raise ValueError('unknown status param')
        return self.stations


check(setup.phone_on(Ap([(b'\x01' * 6,)])) and not setup.phone_on(Ap([])) and not setup.phone_on(Ap(None)),
      'setup mode sees a phone on its network, and counts a radio that cannot say as no phone')


class Gone(Exception):
    pass


class Clock:
    def __init__(self):
        self.t = 1000.0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += max(s, 1)


class FakeServer:
    def setsockopt(self, *a):
        pass

    def bind(self, *a):
        pass

    def listen(self, *a):
        pass

    def settimeout(self, *a):
        pass

    def accept(self):
        raise OSError(11)


class FakeScreen:
    def __init__(self):
        self.said = []

    def show(self, *a):
        self.said.append(a)

    def led(self, *a):
        pass

    def page(self, top, lines, *a):
        self.said.append((top,) + tuple(lines))

    def code_page(self, *a):
        pass


def run_setup(retry_after, stations):
    clock = Clock()
    saved = (setup.time, setup.socket, setup.machine, setup.network, setup.start_names, setup.start_network,
             setup.heard_networks)
    setup.time = clock
    setup.socket = types.SimpleNamespace(socket=lambda *a: FakeServer(), getaddrinfo=lambda *a: [[0, 0, 0, 0, 0]],
                                         AF_INET=0, SOCK_STREAM=0, SOL_SOCKET=0, SO_REUSEADDR=0)

    def reset():
        raise Gone()
    setup.machine = types.SimpleNamespace(reset=reset)
    setup.network = types.SimpleNamespace(AP_IF=1, WLAN=lambda i: Ap(stations))
    setup.start_names = lambda: FakeUdp(0)
    setup.start_network = lambda: '192.168.4.1'
    setup.heard_networks = lambda: ['Beach House']
    scr_ = FakeScreen()
    gone = False
    try:
        while clock.t < 1000 + 3600:      # run never returns on its own: a reset or the test's clock ends it
            setup.run(scr_, {'ssid': 'Greer Home'}, logic.away_why('Greer Home', 'Network not found'), "Can't find Wi-Fi",
                      logic.away_lines('Greer Home', 'Network not found'), retry_after)
    except Gone:
        gone = True
    finally:
        (setup.time, setup.socket, setup.machine, setup.network, setup.start_names, setup.start_network,
         setup.heard_networks) = saved
    return gone, clock.t - 1000, scr_.said


class StopAt(Exception):
    pass


gone, took, said = run_setup(600, [])
check(gone and 600 <= took < 700 and ("Can't find Wi-Fi", 'Greer Home', 'Pick your Wi-Fi', 'on your phone') in said and
      ('Trying Wi-Fi', 'Greer Home') in said,
      'opened by itself, setup shows why, then after ten quiet minutes restarts to try the saved Wi-Fi (%d s)' % took)
_old_sleep = Clock.sleep


def _stop_sleep(self, s):
    self.t += max(s, 1)
    if self.t > 1000 + 2000:
        raise StopAt()


Clock.sleep = _stop_sleep
try:
    run_setup(600, [(b'\x01' * 6,)])
    phone_kept = False
except StopAt:
    phone_kept = True
except Gone:
    phone_kept = False
try:
    run_setup(None, [])
    first_kept = False
except StopAt:
    first_kept = True
except Gone:
    first_kept = False
Clock.sleep = _old_sleep
check(phone_kept and first_kept, 'setup mode waits as long as it takes while a phone is on it, and when it was opened '
      'by hand or for new settings')

# ---------- the internet code ----------
class Radio:
    def __init__(self, i):
        self.state = 3

    def active(self, *a):
        return True

    def config(self, **k):
        pass

    def isconnected(self):
        return self.state == 3

    def status(self):
        return self.state

    def connect(self, *a):
        pass


sys.modules['network'].WLAN = Radio
answers = []


def fake_request(method, url, data=None, headers=None, timeout=None):
    answers.append(url)
    if 'adsb.lol' in url:
        raise OSError('no answer')
    if 'adsb.fi' in url:
        return FakeResponse(200, json.dumps({'ac': [{'hex': 'a1', 'flight': 'DAL1234', 'alt_baro': 5000,
                                                     'lat': 28.55, 'lon': -81.38}]}).encode(),
                            {'Date': 'Sun, 22 Nov 2026 15:04:05 GMT'})
    return FakeResponse(500, b'')


from sky import net as netmod   # noqa: E402
netmod.http = types.SimpleNamespace(request=fake_request)

nt = netmod.Net()
got = nt.planes(28.5384, -81.3789)
check(got and got[0]['flight'] == 'DAL1234' and nt.source == 'adsb.fi' and 'adsb.lol' in answers[0],
      'ADSB.lol is asked first, and when it does not answer the next network is')
check(nt.utc() is not None and logic.clock_lines(nt.utc(), 'America/New_York')[1] == 'Sunday, November 22',
      'the time of day comes from the answer\'s Date')
_between = []
nt.between = lambda: _between.append(1)
nt.planes(28.5384, -81.3789)
check(_between, 'before each ask of the internet the board first answers any phone waiting for the settings page')
nt.between = None
answers.clear()
nt.planes(28.5384, -81.3789)
check('adsb.fi' in answers[0], 'the network that answered is asked first next time')
answers.clear()
nt = netmod.Net()


def refusing(method, url, data=None, headers=None, timeout=None):
    answers.append(url)
    if 'adsb.lol' in url:
        return FakeResponse(403, b'Forbidden')
    if 'adsb.fi' in url:
        return FakeResponse(429, b'', {'Retry-After': '300'})
    if 'airplanes.live' in url:
        return FakeResponse(200, json.dumps({'ac': [{'hex': 'a2', 'flight': 'AAL99', 'alt_baro': 9000,
                                                     'lat': 28.55, 'lon': -81.38}]}).encode())
    return FakeResponse(500, b'')


netmod.http.request = refusing
got = nt.planes(28.5384, -81.3789)
check(got and got[0]['flight'] == 'AAL99' and nt.source == 'airplanes.live',
      'a 403 from one flight network and a 429 from the next moves on to the third')
check(nt.resting[0] - netmod.seconds() > 5 * 3600 and 250 < nt.resting[1] - netmod.seconds() <= 300,
      'the refusing network rests six hours, the busy one as long as it asked')
answers.clear()
nt.network = 0
nt.planes(28.5384, -81.3789)
check(answers and all('airplanes.live' in a for a in answers), 'resting networks are not asked again meanwhile')
nt.resting = [0, 0, 0]
nt.network = 0
answers.clear()
netmod.http.request = lambda m, url, *a, **k: (answers.append(url), FakeResponse(429, b'', {'Retry-After': '99999'}))[1]
check(nt.planes(28.5384, -81.3789) is None and max(nt.resting) - netmod.seconds() <= 3600,
      'when every network is busy the board shows none and waits at most an hour for any')
netmod.http.request = fake_request
nt.wlan.state = -3
check(nt.connect('Home', 'pw', timeout=1) is False and nt.why_not() == 'Wrong password',
      'a wrong Wi-Fi password is reported plainly')
ticks = []
nt.wlan.state = 1
real_now = netmod.seconds
clock_now = [0.0]
netmod.seconds = lambda: clock_now[0]
real_nap = netmod.time.sleep
netmod.time.sleep = lambda t: clock_now.__setitem__(0, clock_now[0] + t)
check(nt.connect('Home', 'pw', timeout=2, tick=lambda: ticks.append(1)) is False and 15 <= len(ticks) <= 25,
      'while it waits for the Wi-Fi it calls the waiting screen about ten times a second')
netmod.seconds, netmod.time.sleep = real_now, real_nap
# ---------- following flights, airport towns and the live line ----------
check([logic.follow_callsign(t) for t in ('DL1234', 'dl1234', 'B61234', 'UA0045', 'DAL1234', 'N12345', 'EDV5012')]
      == ['DAL1234', 'DAL1234', 'JBU1234', 'UAL45', 'DAL1234', 'N12345', 'EDV5012'],
      'flight numbers become the callsigns planes send; callsigns and tail numbers stay as typed')
check([logic.follow_callsign(t) for t in ('', 'X', 'DL12;rm', 'ABCDEFGHI', 'DL/12', '../x')] == [''] * 6,
      'anything but letters and digits, or too short or long, is not a flight to follow')
check(logic.follow_list('DL1234, UA 455') == (['DAL1234', 'UAL455'], ''), 'two flights, one typed with a space')
check(logic.follow_list('DL1234 dl1234') == (['DAL1234'], ''), 'the same flight twice is followed once')
check(logic.follow_list('') == ([], ''), 'following nothing is fine')
check(logic.follow_list('DL1, DL2, DL3, DL4')[0] == [] and 'three' in logic.follow_list('DL1, DL2, DL3, DL4')[1],
      'a fourth flight is refused')
check(logic.follow_list('DL1234, <b>')[0] == [] and logic.follow_list('DL1234, <b>')[1], 'a bad entry is refused')
check(logic.route_text(ans) == 'MCO>ATL', 'a route reads its airport codes')
close = dict(plane(miles=2.0), track=45, climb=1800)
check(logic.live_text(close) == 'Flying NE at 250 kt', 'which way it flies and how fast')
check(all(logic.live_text(dict(close, track=t, speed=v)).startswith('Flying ' + logic.compass(t)) and
          len(logic.live_text(dict(close, track=t, speed=v))) <= logic.BOTTOM_WIDTH
          for t in range(0, 360, 15) for v in (0, 95.4, 250, 999, 1200)),
      'that line never cuts the direction and always fits')
check(logic.live_text(dict(close, track=None)) == 'Speed 250 kt' and
      logic.live_text(dict(close, track=None, speed=None)) == '', 'no heading: the speed alone, or nothing')
check(logic.compass(logic.bearing(0, 0, 1, 0)) == 'N' and logic.compass(logic.bearing(0, 0, 0, 1)) == 'E' and
      logic.compass(logic.bearing(0, 0, -1, -1)) == 'SW' and logic.compass(None) == '', 'compass directions')
far = dict(plane(miles=412.4), dir='NW')
check(logic.card(far, None, 1)[1][1] == '412 mi NW of you' and logic.miles_text(dict(far, miles=1234.0)) ==
      '1,234 mi NW of you', 'a followed flight far away says how far and which way')
check(logic.miles_text(plane(miles=3.24)) == '3.2 mi away', 'a flight with no direction still says how far away')
got = logic.planes_from({'ac': [{'hex': 'a1', 'flight': 'DAL1 ', 'lat': 29.55, 'lon': -81.38, 'track': 270,
                                 'alt_baro': 30000}]}, 28.54, -81.38)
check(got[0]['track'] == 270 and got[0]['dir'] == 'N' and 69 < got[0]['miles'] < 71,
      'each aircraft carries its heading and its direction from the board')
rf = logic.Rotation(card_seconds=1, screen_seconds=1, credit_seconds=1)
kinds = [rf.frame(t, [plane()], True, 2)[0] for t in range(0, 10, 1)]
check(kinds[:5] == ['follow', 'follow', 'flight', 'weather', 'clock'], 'each round starts with the followed flights')
rf = logic.Rotation(card_seconds=5)
check(rf.frame(0, [], False, 1) == ('follow', 0) and rf.frame(1, [], False, 0)[0] != 'follow',
      'a followed flight that lands leaves the screen at once')

follow_asked = []


def follow_answer(method, url, data=None, headers=None, timeout=None):
    follow_asked.append(url)
    if '/callsign/DAL1234' in url:
        return FakeResponse(200, json.dumps({'ac': [{'hex': 'b1', 'flight': 'DAL1234 ', 'alt_baro': 35000,
                                                     'lat': 33.64, 'lon': -84.43, 'track': 10}]}).encode())
    if '/callsign/UAL9' in url:
        return FakeResponse(200, json.dumps({'ac': [{'hex': 'b2', 'flight': 'UAL9', 'alt_baro': 'ground',
                                                     'lat': 33.64, 'lon': -84.43}]}).encode())
    if '/callsign/' in url:
        return FakeResponse(200, b'{"ac": []}')
    if 'routeset' in url:
        return FakeResponse(200, json.dumps([{'callsign': 'DAL1234', '_airports': ans['_airports']}]).encode())
    return FakeResponse(500, b'')


netmod.http.request = follow_answer
nt = netmod.Net()
got = nt.follow(28.54, -81.38, ['DAL1234', 'UAL9'])
check(len(got) == 1 and got[0]['flight'] == 'DAL1234' and got[0]['dir'] in ('N', 'NW') and
      follow_asked == ['https://api.adsb.lol/v2/callsign/DAL1234'],
      'a followed flight is asked for by its callsign only, and found far from the board')
follow_asked.clear()
check(nt.follow(28.54, -81.38, ['DAL1234', 'UAL9']) == got and not follow_asked,
      'followed flights are asked after at most every half minute')
nt.follow_asked = -999
nt.follow(28.54, -81.38, ['DAL1234', 'UAL9'])
check(follow_asked == ['https://api.adsb.lol/v2/callsign/UAL9'] and len(nt.follow(28.54, -81.38, ['DAL1234', 'UAL9']))
      == 1, 'the followed flights are asked after in turn, and one on the ground is not shown')
nt.followed['DAL1234'] = (nt.followed['DAL1234'][0], netmod.seconds() - netmod.FOLLOW_GONE - 1)
check(nt.follow(28.54, -81.38, ['DAL1234', 'UAL9']) == [], 'a followed flight not heard of lately leaves the screen')
check(nt.follow(28.54, -81.38, []) == [] and nt.followed == {}, 'flights no longer followed are forgotten')
nt.ask_routes([dict(plane(), flight='DAL1234', lat=33.6, lon=-84.4)])
check(nt.leg(dict(plane(), flight='DAL1234'))['codes'] == 'MCO-ATL' and nt.leg(dict(plane(), flight='UAL9')) is None,
      'routes are kept with their airports, and a flight with none has no leg')

# routes on the board (December 8: commercial flights showed no route on the rebuilt board)
check(logic.route_list(json.dumps([{'callsign': 'dal1234 ', '_airports': []}])) == {'DAL1234': {'callsign': 'dal1234 ',
      '_airports': []}} and logic.route_list({'planes': [{'callsign': 'X1'}]}) == {'X1': {'callsign': 'X1'}} and
      logic.route_list('not json') is None and logic.route_list(None) is None and logic.route_list(5) is None,
      'a route answer is read as a list, as a JSON string or wrapped, and callsigns are matched trimmed')
check(logic.route_host('https://api.adsb.lol/api/0/routeset') == 'adsb.lol' and
      logic.route_host('https://adsb.im/api/0/routeset') == 'adsb.im', 'route services go by short names')
route_asks = []


def routes_split(method, url, data=None, headers=None, timeout=None):
    route_asks.append((url, json.loads(data), timeout))
    if 'adsb.im' in url:
        return FakeResponse(200, json.dumps([{'callsign': 'DAL1234', '_airports': ans['_airports']},
                                             {'callsign': 'UAL77', 'airport_codes': 'unknown', '_airports': []}]).encode())
    return FakeResponse(200, json.dumps([{'callsign': 'UAL77', '_airports': [{'iata': 'EWR'}, {'iata': 'DEN'}]}]).encode())


netmod.http.request = routes_split
nr = netmod.Net()
nr.ask_routes([dict(plane(), flight='DAL1234', lat=33.6, lon=-84.4), dict(plane(), flight='UAL77', lat=40.0, lon=-74.0),
               dict(plane(), flight='N12345', lat=40.0, lon=-74.0), dict(plane(), flight='DAL9', lat=None, lon=None)])
check(len(route_asks) == 2 and [w['callsign'] for w in route_asks[0][1]['planes']] == ['DAL1234', 'UAL77'] and
      [w['callsign'] for w in route_asks[1][1]['planes']] == ['UAL77'] and
      all(set(w) == {'callsign', 'lat', 'lng'} for u, b, t in route_asks for w in b['planes']),
      'only airline flights with a position are asked, and one the first service does not know is asked of the next')
check(nr.leg(dict(plane(), flight='DAL1234'))['codes'] == 'MCO-ATL' and nr.leg(dict(plane(), flight='UAL77'))['codes']
      == 'EWR-DEN' and nr.route_note == 'adsb.im 1/2, adsb.lol 1/1', 'both services fill in routes, and the note says so')
check(route_asks[0][2] == netmod.ROUTE_TIMEOUT >= 10, 'the route services get longer to answer than a flight list')
route_asks.clear()
netmod.http.request = lambda *a, **k: FakeResponse(403, b'no')
nq = netmod.Net()
nq.ask_routes([dict(plane(), flight='DAL1234', lat=33.6, lon=-84.4)])
check(nq.routes == {} and nq.route_note.startswith('adsb.im 403, adsb.lol 403'),
      'when no service answers nothing is kept, so the next minute asks again, and the note gives the codes')
table_asks = []


def table_only(method, url, data=None, headers=None, timeout=None):
    table_asks.append((method, url))
    if url == netmod.STANDING % ('KA', 'KAP1234'):
        return FakeResponse(200, json.dumps({'callsign': 'KAP1234', '_airports': ans['_airports']}).encode())
    if 'vrs-standing-data' in url:
        return FakeResponse(404, b'')
    return FakeResponse(500, b'')


netmod.http.request = table_only
nq = netmod.Net()
nq.ask_routes([dict(plane(), flight='KAP1234', lat=41.3, lon=-73.4), dict(plane(), flight='DAL55', lat=41.3, lon=-73.4)])
check(nq.leg(dict(plane(), flight='KAP1234'))['codes'] == 'MCO-ATL' and nq.routes['DAL55'][0] == [] and
      ('GET', netmod.STANDING % ('KA', 'KAP1234')) in table_asks and
      ('the route table', 1, 2, None) in nq.route_tries,
      'when neither route service answers, the route table they are built from is read, as the SkyPuppy3D app does')
table_asks.clear()
nq.ask_routes([dict(plane(), flight='KAP1234', lat=41.3, lon=-73.4)])
check(not table_asks, 'routes are asked about at most every %d seconds' % netmod.ROUTES_EVERY)

good, err = web.read_choice({'pick': 'Home', 'password': 'longenough', 'zip': '32801', 'follow': 'DL1234, ua455'},
                            lookup)
check(good and good['follow'] == ['DAL1234', 'UAL455'] and not err, 'the setup page takes flights to follow')
check(web.read_choice({'pick': 'Home', 'password': 'longenough', 'zip': '32801', 'follow': 'DL1;x'}, lookup)[0] is None,
      'a flight to follow that is not one is refused')
old = {'ssid': 'Home', 'password': 'savedpass1'}
check(web.read_choice({'pick': 'Home', 'password': '', 'zip': '32801'}, lookup, old)[0]['password'] == 'savedpass1',
      'an empty password on the same network keeps the saved one')
check(web.read_choice({'pick': 'Other', 'password': '', 'zip': '32801'}, lookup, old)[0]['password'] == '',
      'an empty password on another network is not taken from the old one')
pg = web.form_page(['Home'], {'zip': '32801', 'ssid': 'Home', 'follow': ['"><script>']})
check('&quot;&gt;&lt;script&gt;' in pg and 'leave empty to keep the saved one' in pg and 'name="follow"' in pg,
      'the follow box is on the form, and what is typed in it cannot add to the page')
html, choice = ask(b'GET / HTTP/1.1\r\n\r\n', old={'ssid': 'Home', 'follow': ['DAL1234']})
check('value="DAL1234"' in html, 'the form shows the flights already followed')

# ---------- airline logo files (tools/board_logos.py) ----------
import struct   # noqa: E402
spec = importlib.util.spec_from_file_location('board_logos', os.path.join(HERE, 'board_logos.py'))
board_logos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(board_logos)
spec = importlib.util.spec_from_file_location('board_manifest_t', os.path.join(HERE, 'board_manifest.py'))
board_manifest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(board_manifest)


def bmp24(w, h, colour):
    stride = ((24 * w + 31) // 32) * 4
    row = bytes(colour[::-1]) * w + b'\0' * (stride - 3 * w)
    pixels = row * h
    return (b'BM' + struct.pack('<IHHI', 54 + len(pixels), 0, 0, 54) +
            struct.pack('<IiiHHIIiiII', 40, w, h, 1, 24, 0, len(pixels), 2835, 2835, 0, 0) + pixels)


def bmp32_alpha(w, h):
    """Top half opaque red, bottom half see-through green, top-down rows, with an alpha mask."""
    pixels = b''
    for y in range(h):
        for x in range(w):
            pixels += struct.pack('<I', 0xffff0000 if y < h // 2 else 0x0000ff00)
    head = struct.pack('<IiiHHIIiiII', 108, w, -h, 1, 32, 3, len(pixels), 2835, 2835, 0, 0)
    head += struct.pack('<IIII', 0x00ff0000, 0x0000ff00, 0x000000ff, 0xff000000) + b'\0' * (108 - 56)
    return b'BM' + struct.pack('<IHHI', 14 + len(head) + len(pixels), 0, 0, 14 + len(head)) + head + pixels


with tempfile.TemporaryDirectory() as d:
    src, out = os.path.join(d, 'pictures'), os.path.join(d, 'out')
    os.makedirs(src)
    for name, data in (('DL.bmp', bmp24(80, 40, (200, 16, 46))), ('United.bmp', bmp32_alpha(20, 20)),
                       ('dal_copy.bmp', bmp24(4, 4, (1, 2, 3))), ('notes.txt', b'x'), ('jbu.bmp', b'BMnot really')):
        with open(os.path.join(src, name), 'wb') as f:
            f.write(data)
    so = io.StringIO()
    real_stdout, sys.stdout = sys.stdout, so
    try:
        board_logos.main([src, out])
    finally:
        sys.stdout = real_stdout
    made = sorted(os.listdir(os.path.join(out, 'logos')))
    check(made == ['dal.bin', 'ual.bin'], 'logo pictures named DL or United become dal.bin and ual.bin; others skipped')
    report = so.getvalue()
    check('dal_copy.bmp: not an airline' in report and 'jbu.bmp:' in report and 'notes.txt' not in report,
          'the tool says which pictures it skipped and why')
    dl = open(os.path.join(out, 'logos', 'dal.bin'), 'rb').read()
    check(len(dl) == logic.LOGO_SIZE ** 2 * 3, 'a logo file is 40 by 40 lights, 3 bytes each')
    check(dl[:3] == b'\0\0\0' and dl[(20 * 40 + 20) * 3:(20 * 40 + 20) * 3 + 3] == bytes((200, 16, 46)),
          'a wide picture keeps its shape: centred on black, its colours as drawn')
    ua = open(os.path.join(out, 'logos', 'ual.bin'), 'rb').read()
    check(ua[(5 * 40 + 20) * 3:(5 * 40 + 20) * 3 + 3] == bytes((255, 0, 0)) and
          ua[(35 * 40 + 20) * 3:(35 * 40 + 20) * 3 + 3] == b'\0\0\0',
          'see-through parts of a picture stay dark')
    logos_dir = os.path.join(ROOT, 'logos')
    made_dir = not os.path.exists(logos_dir)
    try:
        os.makedirs(logos_dir, exist_ok=True)
        with open(os.path.join(logos_dir, 'zzz.bin'), 'wb') as f:
            f.write(b'x')
        check(not any(p.startswith('logos/') for p in board_manifest.listing('i75w')['files']),
              'logos on a build computer are never put in the update list')
    finally:
        os.remove(os.path.join(logos_dir, 'zzz.bin'))
        if made_dir:
            os.rmdir(logos_dir)
check('board/i75w/logos/' in open(os.path.join(ROOT, '..', '..', '.gitignore')).read(),
      'git ignores the logos folder, so logos never reach the public repository')


# ---------- the owner's settings (December 4) ----------
check(logic.board_settings({}) == {'range_miles': 10, 'max_planes': 5, 'overhead_seconds': 20, 'card_seconds': 12,
                                   'screen_seconds': 30},
      'settings start at 10 miles, the nearest 5 flights, 20 seconds overhead, 12 seconds a flight, 8 a screen')
check(logic.board_settings({'range_miles': 25, 'max_planes': 11, 'overhead_seconds': 4, 'card_seconds': True,
                            'screen_seconds': '12'})
      == {'range_miles': 25, 'max_planes': 5, 'overhead_seconds': 20, 'card_seconds': 12, 'screen_seconds': 30},
      'saved settings outside their limits, or not whole numbers, fall back to the defaults')
check(logic.read_settings({'range': '15', 'planes': '8', 'overhead': '45', 'card': '12', 'screens': ''}) ==
      ({'range_miles': 15, 'max_planes': 8, 'overhead_seconds': 45, 'card_seconds': 12, 'screen_seconds': 30}, ''),
      'the settings page\'s numbers are read, and an empty box keeps the default')
for field, value in (('planes', '11'), ('planes', '0'), ('range', '30'), ('range', '1'), ('overhead', '200'), ('card', 'ten'), ('screens', '-5'),
                     ('range', '1e3'), ('overhead', '12345')):
    got, err = logic.read_settings({field: value})
    check(got is None and 'from' in err, 'a setting of %s=%s is refused with its limits' % (field, value))
check(logic.search_radius(10) == 9 and logic.search_radius(25) == 22 and logic.search_radius(2) == 2,
      'the circle asked for covers the range in nautical miles')
spread = [plane('r%d' % i, miles=m) for i, m in enumerate((1, 4, 9, 14, 24))]
check([p['hex'] for p in logic.nearby(spread, 5)] == ['r0', 'r1'] and len(logic.nearby(spread, 25)) == 5 and
      len(logic.nearby(spread, 25, 3)) == 3,
      'the range sets which flights show, the nearest five unless set otherwise')


# ---------- only the nearest few are kept while the flight list is read (December 4) ----------
def busy_sky(n=150):
    import random
    rnd = random.Random(7)
    rows = []
    for i in range(n):
        a = {'hex': 'a%05x' % i, 'flight': 'TST%d   ' % i, 't': 'B738', 'r': 'N%dQ' % i,
             'lat': 40.64 + rnd.uniform(-0.35, 0.35), 'lon': -73.78 + rnd.uniform(-0.45, 0.45),
             'alt_baro': 'ground' if i % 9 == 0 else rnd.randint(500, 38000), 'gs': 250.5, 'track': 90.1,
             'mlat': [], 'tisb': [], 'nav_modes': ['autopilot', 'tcas'], 'seen_pos': 1.2, 'dbFlags': 0,
             'lastPosition': {'lat': 40.6, 'lon': -73.7, 'seen_pos': 3}, 'category': 'A3'}
        if i == 3:
            a['flight'] = 'Q\\"{[,'        # quotes, a backslash and brackets inside a name must not confuse it
        rows.append(a)
    return rows


rows = busy_sky()
whole = [p for p in logic.planes_from({'ac': rows}, 40.64, -73.78) if logic.airborne(p) and p['miles'] <= 25][:5]
for text, label in ((json.dumps({'ac': rows, 'msg': 'No error', 'now': 1, 'total': len(rows)}), 'a network'),
                    (json.dumps({'now': 1, 'messages': 9, 'aircraft': rows}, indent=1).replace('":', '" :'),
                     'an antenna')):
    body = text.encode()
    for step in (1, 7, 1024):
        rd = logic.NearestReader(40.64, -73.78, 25, 5)
        most = 0
        for i in range(0, len(body), step):
            rd.feed(body[i:i + step])
            most = max(most, len(rd._carry))
        if step == 1024:
            check([p['hex'] for p in rd.planes()] == [p['hex'] for p in whole] and rd.rows == len(rows),
                  'from %s\'s list of %d aircraft (%d KB) only the nearest five in the air are kept' %
                  (label, len(rows), len(body) // 1024))
            check(most < 2 * logic.OBJECT_MOST, 'and no more than one aircraft\'s text is held at a time (%d bytes '
                  'at most)' % most)
        else:
            check([p['hex'] for p in rd.planes()] == [p['hex'] for p in whole],
                  '%s\'s list read %d bytes at a time gives the same five' % (label, step))
rd = logic.NearestReader(40.64, -73.78, 25, 10)
rd.feed(json.dumps({'ac': rows}).encode())
check(len(rd.planes()) == 10 and all(not p['ground'] for p in rd.planes()), 'ten when ten are asked for, none on '
      'the ground')
rd = logic.NearestReader(40.64, -73.78, 2, 5)
rd.feed(json.dumps({'ac': rows}).encode())
check(all(p['miles'] <= logic.OVERHEAD_MILES for p in rd.planes()), 'a short range keeps flights out to 3 miles, '
      'for the overhead screen')
rd = logic.NearestReader(40.64, -73.78, 25, 5)
rd.feed(json.dumps({'msg': 'No error', 'ac': [dict(rows[1], pad='x' * 9000), rows[2]]}).encode())
check([p['hex'] for p in rd.planes()] == [rows[2]['hex']], 'one aircraft with far too much text is skipped')
rd = logic.NearestReader(40.64, -73.78, 25, 5)
rd.feed(b'{"msg":"No error","ac":[],"now":1}')
check(rd.planes() == [], 'an empty sky reads as no flights')
try:
    logic.NearestReader(40.64, -73.78, 25, 5).feed(b'"' + b'x' * 9000)
    check(False, 'a list that is not JSON is refused')
except ValueError:
    check(True, 'a list that is not JSON is refused')
quick = logic.Overhead(seconds=5)
quick.update(0, [plane('q1', miles=1, alt=2000)])
check(quick.update(4, [])['hex'] == 'q1' and quick.update(6, []) is None,
      'an overhead flight keeps the screen for the owner\'s overhead time')
good, err = web.read_choice({'pick': 'Home', 'password': 'longenough', 'zip': '32801', 'range': '20',
                             'overhead': '60', 'card': '15', 'screens': '6'}, lookup)
check(good['range_miles'] == 20 and good['overhead_seconds'] == 60 and good['card_seconds'] == 15 and
      good['screen_seconds'] == 6, 'the settings page saves the four numbers')
check('should be a whole number from 2 to 25' in web.read_choice({'pick': 'Home', 'zip': '32801', 'range': '99'},
                                                                 lookup)[1], 'and says the limits of a bad one')

# ---------- the settings page: tabs, token, the home network ----------
saved_cfg = {'ssid': 'Home', 'password': 'savedpass1', 'zip': '32801', 'lat': 28.54, 'lon': -81.38,
             'follow': ['DAL1234'], 'range_miles': 15}
pg = web.form_page([], saved_cfg, '', True, TOKEN)
check('animateMotion' not in pg, 'the settings page has no spinner')
done = web.done_page('Home')
check('animateMotion' in done and done.count('<svg') == 1, 'the saved page shows the puppy with its ball going round')
import xml.dom.minidom   # noqa: E402
xml.dom.minidom.parseString(web._puppy_svg(96, True))
check(True, 'the spinning puppy picture is well formed')
check('id="t1" checked' in pg and 'value="15"' in pg and 'value="Home"' in pg and 'savedpass1' not in pg and
      'The board is on <b>Home</b>' in pg, 'on the home Wi-Fi the page opens on Flights, shows the saved settings '
      'and the network, and never the password')
check(all(x in pg for x in ('>Flights<', '>Wi-Fi<', '>Help<', 'skypuppy3d.local', 'button A', 'skypuppy3d-setup')),
      'three tabs, and Help says how to get back: skypuppy3d.local, button A, or the setup network')
pg = web.form_page(['Home', 'Other'], saved_cfg, '', False, TOKEN)
check('<option value="Home" selected>' in pg and 'id="ssid" name="ssid" maxlength="32" autocapitalize="none" '
      'autocomplete="off" value=""' in pg, 'in setup mode the saved network is picked in the list, the typed box empty')
body = b'pick=Home&password=longenough&zip=32801&t=wrongtoken000000'
html, choice = ask(b'POST /save HTTP/1.1\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
check(choice is None and 'from before the board restarted' in html, 'a save without this start\'s token is refused')
hosts = web.home_hosts('192.168.1.23')
html, choice = ask(b'GET / HTTP/1.1\r\nHost: evil.example\r\n\r\n', old=saved_cfg, home=True, hosts=hosts)
check(html.startswith('HTTP/1.1 403') and choice is None, 'on the home Wi-Fi a page asked under another name is refused')
for name in (b'skypuppy3d.local', b'192.168.1.23'):
    html, choice = ask(b'GET / HTTP/1.1\r\nHost: ' + name + b'\r\n\r\n', old=saved_cfg, home=True, hosts=hosts)
    check(html.startswith('HTTP/1.1 200') and 'id="t1" checked' in html, 'the page answers at ' + name.decode())
body = b'ssid=Home&password=&zip=32801&range=20&overhead=30&card=9&screens=8&follow=&antenna=&t=' + TOKEN.encode()
html, choice = ask(b'POST /save HTTP/1.1\r\nHost: skypuppy3d.local\r\nContent-Length: %d\r\n\r\n' % len(body) + body,
                   old=saved_cfg, home=True, hosts=hosts)
check(choice and choice['password'] == 'savedpass1' and choice['range_miles'] == 20 and choice['fresh'] is False and
      'back in about a minute' in html and 'Back to settings' in html and "location.replace('/')" in html and
      "fetch('/manifest.webmanifest'" in html,
      'saving from home keeps the Wi-Fi, takes the new settings and restarts; the page comes back to the settings by '
      'itself once the board answers, or with its button')
body = b'ssid=Cabin&password=cabinpass1&zip=32801&t=' + TOKEN.encode()
html, choice = ask(b'POST /save HTTP/1.1\r\nHost: skypuppy3d.local\r\nContent-Length: %d\r\n\r\n' % len(body) + body,
                   old=saved_cfg, home=True, hosts=hosts)
check(choice and choice['ssid'] == 'Cabin' and choice['fresh'] is True and 'joining <b>Cabin</b>' in html,
      'a new Wi-Fi from home is tried, and the board goes back to setup if it cannot join')


class NoPhone:
    def accept(self):
        raise OSError(11)


check(web.serve_one(NoPhone(), [], {}, lookup, TOKEN) is None, 'with no phone waiting the board carries on at once')


class OnePhone:
    def __init__(self, sock):
        self.sock = sock

    def accept(self):
        return self.sock, ('192.168.1.50', 5000)


a, b = socket.socketpair()
a.sendall(b'GET / HTTP/1.1\r\nHost: skypuppy3d.local\r\n\r\n')
check(web.serve_one(OnePhone(b), [], saved_cfg, lookup, TOKEN, True, hosts) is None and
      b'SkyPuppy3D settings' in a.recv(65536), 'a waiting phone is answered')
a.close()
check(web.new_token(bytes(range(8))) == '0001020304050607', 'the token is 16 hex letters')
q = b'\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x07captive\x05apple\x03com\x00\x00\x01\x00\x01'
ans = web.dns_answer(q, '192.168.4.1')
check(ans[:2] == b'\x12\x34' and ans[2] & 0x80 and ans[6:8] == b'\x00\x01' and ans.endswith(bytes((192, 168, 4, 1))),
      'every name a phone looks up on the setup network is the board, so the page opens by itself')
aaaa = web.dns_answer(q[:-4] + b'\x00\x1c\x00\x01', '192.168.4.1')
check(aaaa[6:8] == b'\x00\x00' and len(aaaa) == len(q), 'other lookups get an empty answer')
check(web.dns_answer(b'\x00' * 5, '192.168.4.1') is None and web.dns_answer(ans, '192.168.4.1') is None and
      web.dns_answer(q[:-3], '192.168.4.1') is None, 'answers, scraps and cut lookups get no reply')
check(setup.JOIN_CODE == 'WIFI:S:skypuppy3d-setup;;', 'the setup code joins the open setup network')

# ---------- more airlines for logo names ----------
codes = [v[0] for v in logic.AIRLINES.values() if v[0]]
names = [v[1].lower() for v in logic.AIRLINES.values()]
check(len(codes) == len(set(codes)) and len(names) == len(set(names)), 'no two airlines share a code or a name')
check(board_logos.prefix_for('Cathay', logic.AIRLINES) == 'cpa' and board_logos.prefix_for('JL', logic.AIRLINES) ==
      'jal' and board_logos.prefix_for('Edelweiss', logic.AIRLINES) == 'edw' and
      board_logos.prefix_for('airnz', logic.AIRLINES) == 'anz', 'Cathay, JAL, Edelweiss and Air NZ pictures are known')
check(all(len(v[1]) <= 14 and 0 <= v[2] <= 0xffffff for v in logic.AIRLINES.values()),
      'every airline name fits the card and every colour is a colour')

# ---------- the new screens ----------
s = scr.Screen()
for kind in ('sun', 'moon', 'partly', 'partlymoon', 'cloud', 'rain', 'storm', 'snow', 'fog', 'wind'):
    for size, x, y in ((28, 3, 3), (18, 50, 13), (16, 2, 45)):
        s.shown = None
        s._start(('icon', kind, size))
        s.icon(kind, x, y, size)
        drawn = [c for c in s.g.calls if c[0] in ('rect', 'circle', 'tri')]
        inside = all(x - 1 <= c[1] <= x + size and y - 4 <= c[2] <= y + size + 1 for c in drawn if c[0] != 'tri')
        check(drawn and inside and not s.g.off, 'the %s picture draws inside its %d light square' % (kind, size))
s.weather_now(info)
texts = [c[1] for c in s.g.calls if c[0] == 'text']
check('72F' in texts and 'Partly Cloudy' in texts and 'High 81  Low 62' in texts and not s.g.off,
      'the weather now: picture, temperature, words, high and low, all on the panels')
s.weather_now(dict(info, town='Redding, CT'))
texts = [c[1] for c in s.g.calls if c[0] == 'text']
check('Redding, CT' in texts and '72F' in texts and 'High 81  Low 62' in texts and not s.g.off,
      'the weather now shows its town under the temperature')
s.forecast(info['days'])
texts = [c[1] for c in s.g.calls if c[0] == 'text']
check(texts[:4] == ['Sat', '64', '41', 'Sun'] and not s.g.off, 'the next days in columns')
five = [('Sat', 64, 41, 'rain'), ('Sun', 50, 30, 'partly'), ('Mon', 38, 25, 'snow'), ('Tue', 100, -12, 'sun'),
        ('Wed', 44, 30, 'storm'), ('Thu', 1, 2, 'cloud')]
s.forecast(five)
texts = [c for c in s.g.calls if c[0] == 'text']
check([c[1] for c in texts if c[1].isalpha()] == ['Sat', 'Sun', 'Mon', 'Tue', 'Wed'] and
      all(0 <= c[2] and c[2] + len(c[1]) * 6 <= 128 for c in texts) and not s.g.off and
      frame_amps(FakeI75.pushed[-1]) <= scr.BUDGET_AMPS,
      'the 5-day forecast: five columns that fit the panels, inside the power budget')
s.cities([('Los Angeles', 102, 'sun', 'Sunny'), ('New York', -5, 'snow', 'Light Snow'), ('Las Vegas', 75, 'moon')])
texts = [c[1] for c in s.g.calls if c[0] == 'text']
check('Sunny' in texts and 'Light Snow' in texts and not s.g.off, 'each city shows its sky in words: New York 41F Cloudy')
s.cities([('Los Angeles', 102, 'sun'), ('New York', -5, 'snow'), ('Las Vegas', 75, 'moon')])
texts = [c[1] for c in s.g.calls if c[0] == 'text']
check('Los Angeles' in texts and '-5F' in texts and not s.g.off, 'three cities with their temperatures')
ten = [(c[0], 50 + i, 'sun') for i, c in enumerate(logic.CITIES[:10])]
s.cities(ten, 0)
texts = [c[1] for c in s.g.calls if c[0] == 'text']
check(texts.count('New York') == 1 and 'Los Angeles' in texts and 'Miami' not in texts and not s.g.off,
      'ten cities start with the first three on the screen')
s.cities(ten, 30)
ys = {c[1]: c[3] for c in s.g.calls if c[0] == 'text'}
check('New York' not in ys and 'Chicago' in ys and 'Atlanta' in ys and ys['Chicago'] < ys['Los Angeles'] < 64,
      'scrolled up, the first city has gone off the top and the next ones have come up')
s.cities(ten, 9 * logic.CITY_ROW)
ys = {c[1]: c[3] for c in s.g.calls if c[0] == 'text'}
check('Phoenix' in ys and 'New York' in ys and ys['Phoenix'] < ys['New York'] and 'Chicago' in ys,
      'after the last city the first comes round again')
s.g.off = []   # a scrolling city half off the edge is meant: the panel's own drawing clips it
s.clock('12:59 PM', 'Wednesday, September 30')
check(not s.g.off, 'the longest day and date still fits under the clock')
scr.BRAND_DIR = os.path.join(ROOT, 'brand') + '/'
s.fonts = {}
s.g.off = []
s.shown = None
s.clock('12:59 PM', 'Wednesday, September 30')
rects = [c for c in s.g.calls if c[0] == 'rect']
check(not [c for c in s.g.calls if c[0] == 'text'] and len(rects) > 300 and not s.g.off and
      min(c[2] for c in rects) >= scr.CLOCK_TOP and max(c[1] + c[3] for c in rects) <= 126,
      'with its lettering files the clock is drawn smooth, time, PM and date all on the panels')
pens = set(c[1] for c in s.g.calls if c[0] == 'pen')
check(len(pens) > 8, 'its edges use many brightness levels, so they look soft rather than stepped')
check(s.soft_width(s._font(scr.CLOCK_BIG), '10:00') == s.soft_width(s._font(scr.CLOCK_BIG), '18:88'),
      'every digit is the same width, so the time does not shift as it changes')
_sm = s._font(scr.CLOCK_SMALL)
check(all(_sm[2][st + k] in (0, 15) for ch, (w, adv, st) in _sm[1].items() for k in range(w * _sm[0])),
      'the small letters (AM, PM and the date) are crisp: every light fully on or off, none half-lit')
s.shown = None
s.clock('9:14 AM', 'Friday, December 18', 'Out of memory')
_pens = [c[1] for c in s.g.calls if c[0] == 'pen']
check(any((p & 255) == 0 and (p >> 16) > ((p >> 8) & 255) > 0 for p in _pens if isinstance(p, int)),
      'a reason under the clock shows in amber, on the panels')
s.shown, s.flip_was = None, None
s.flip_clock('9:59 AM', 'Friday, December 18')
_rects = [c for c in s.g.calls if c[0] == 'rect']
check(any(c[1:5] == (1, 0, 50, 41) for c in _rects) and any(c[1:5] == (1, 44, 40, 20) for c in _rects),
      'the flip clock: hours, minutes and AM on big cards, the day and date on small ones')
_pushes = len(FakeI75.pushed)
s.flip_clock('10:00 AM', 'Friday, December 18')
check(len(FakeI75.pushed) - _pushes == scr.FLIP_STEPS, 'when the minute changes the cards flip, in %d pictures'
      % scr.FLIP_STEPS)
_pushes = len(FakeI75.pushed)
s.flip_clock('10:00 AM', 'Friday, December 18')
check(len(FakeI75.pushed) == _pushes, 'nothing is drawn again while the time stays the same')
s.allow_buffers = False
check(not s._buffers() and not s.no_buffers, 'the transitions wait for their memory until the board allows it')
s.allow_buffers = True
s.drop_buffers()
check(s.fb is None and s.last is None and s.no_buffers and not s._buffers(),
      'when the internet runs short of memory, the transitions give theirs back for good')
s.fonts = {scr.CLOCK_BIG: None, scr.CLOCK_SMALL: None}
s.clock('7:05 AM', 'Monday, December 8')
check(any(c[0] == 'text' and c[1] == '7:05 AM' for c in s.g.calls), 'without the files the clock uses the plain font')
scr.BRAND_DIR = real_brand
s.fonts = {}

# ---------- transitions between screens (sky/wipe.py) ----------
from sky import wipe   # noqa: E402

old_b, new_b, fb_b = bytearray(b'abcdefgh'), bytearray(b'ABCDEFGH'), bytearray(8)   # 4 by 2, one byte a light
wipe.frame('slide', fb_b, old_b, new_b, 1, 4, 4, 2, 1)
check(bytes(fb_b) == b'bcdAfghE', 'a slide pushes the old screen left as the new one comes in from the right')
wipe.frame('up', fb_b, old_b, new_b, 1, 2, 4, 2, 1)
check(bytes(fb_b) == b'efghABCD', 'a push up moves the old screen up as the new one comes in from below')
wipe.frame('curtain', fb_b, old_b, new_b, 1, 2, 4, 2, 1)
check(bytes(fb_b) == b'aBCdeFGh', 'a curtain opens the new screen from the middle out')
check(all(wipe.frame(k, fb_b, old_b, new_b, 4, 4, 4, 2, 1) and bytes(fb_b) == bytes(new_b)
          for k in ('slide', 'up', 'curtain')), 'the last frame of each is the new screen whole')
order = list(wipe.scattered())
check(len(order) == len(set(order)) == wipe.LIGHTS and min(order) == 0 and max(order) == wipe.LIGHTS - 1 and
      sum(wipe.dissolve_parts(wipe.LIGHTS, wipe.STEPS)) == wipe.LIGHTS,
      'a dissolve changes every light of the screen exactly once, in steps of the same size')
check(set(wipe.KINDS) == {'slide', 'up', 'curtain', 'dissolve', 'swap'} and wipe.SECONDS == 0.5,
      'four transitions and a plain swap, half a second each')


class BufGraphics(bytearray):
    """A drawing buffer the transitions can read, 4 bytes a light (blue, green, red, nothing) as on the board."""
    def __init__(self):
        super().__init__(128 * 64 * 4)
        self.pen, self.font, self.calls, self.off = (0, 0, 0), 'bitmap8', [], []

    def create_pen(self, r, g, b):
        return (r, g, b)

    def set_pen(self, p):
        self.pen = p

    def set_font(self, f):
        self.font = f

    def measure_text(self, text, scale=1, spacing=1):
        return len(text) * 6 * scale

    def clear(self):
        self.rectangle(0, 0, 128, 64)

    def rectangle(self, x, y, w, h):
        r, g, b = self.pen
        for yy in range(max(0, y), min(64, y + h)):
            for xx in range(max(0, x), min(128, x + w)):
                i = (yy * 128 + xx) * 4
                self[i:i + 4] = bytes((b, g, r, 0))

    def text(self, text, x, y, wrap=-1, scale=1):
        self.rectangle(x, y, self.measure_text(text, scale), 7 * scale)

    def pixel(self, x, y):
        self.rectangle(x, y, 1, 1)

    def circle(self, x, y, r):
        self.rectangle(x - r, y - r, 2 * r + 1, 2 * r + 1)

    def triangle(self, *a):
        pass

    def get_bounds(self):
        return 128, 64


class BufI75:
    def __init__(self, g):
        self.g, self.frames = g, []

    def update(self, g=None):
        self.frames.append(bytes(self.g))


def buffered():
    sb = scr.Screen()
    sb.real = BufGraphics()
    sb.g = scr.Lights(sb.real)
    sb.i75 = BufI75(sb.real)
    return sb


real_pace, real_random = scr._pace, scr._random
scr._pace = lambda start, due, total: True
sb = buffered()
sb.show('First screen', '')
first = sb.i75.frames[-1]
check(len(sb.i75.frames) == 1, 'the first screen goes up as it is')
for n, kind in enumerate(wipe.KINDS):
    scr._random = lambda k, n=n: n
    sb.change()
    sb.i75.frames.clear()
    sb.show('Screen ' + 'x' * (n + 1), 'a different one' + '!' * n)
    frames = sb.i75.frames
    want = 1 if kind == 'swap' else wipe.STEPS
    check(len(frames) == want and frames[-1] == bytes(sb.real) == bytes(sb.last) and
          (kind == 'swap' or (sb.wipe_shown == kind and frames[0] != frames[-1])),
          '%s: %d frame%s, ending on the new screen' % (kind, want, '' if want == 1 else 's'))
scr._random = lambda k: 0
sb.change(cut=True)
sb.i75.frames.clear()
sb.show('Overhead', 'now')
check(len(sb.i75.frames) == 1, 'a flight that has just come overhead cuts straight in')
sb.wipes = False
sb.change()
sb.i75.frames.clear()
sb.show('Another', 'screen')
check(len(sb.i75.frames) == 1, 'with transitions off every change is a plain swap')
sb.wipes = True
sb.i75.frames.clear()
sb.show('Another', 'screen, again')
sb.show('Another', 'screen, redrawn')
check(len(sb.i75.frames) == 2, 'a screen that only redraws itself (a card line taking turns) has no transition')
bright = buffered()
bright.real[:] = bytes([200, 200, 200, 0]) * (128 * 64)
bright._buffers()
bright.last[:] = bright.real
bright.i75.frames.clear()
bright.pending = 'slide'
bright.real[:] = bytes([0, 0, 200, 0]) * (128 * 64)
bright._finish(check=False)
check(len(bright.i75.frames) == 1 and bright.wipe_shown == 'swap',
      'when the two screens together would be over the power budget, the board swaps instead')
scr._pace = lambda start, due, total: False
slow = buffered()
slow.show('One', '')
slow.pending = 'dissolve'
slow.show('Two screens', 'later')
check(slow.i75.frames[-1] == bytes(slow.real) and 'dissolve' in slow.slow and
      all(slow.change() or slow.pending != 'dissolve' for _ in range(20)),
      'a transition the board cannot keep up with ends on the new screen at once and is not used again')
plain = scr.Screen()
plain.change()
plain.show('No buffer', 'here')
check(not plain._buffers(), 'where the drawing buffer cannot be read, screens just swap')
scr._pace, scr._random = real_pace, real_random

# ---------- holiday scenes ----------
eve = logic.days_from_civil(2026, 12, 24) * 86400 + 17 * 3600      # noon in Connecticut on Christmas Eve
check(logic.holiday_of(eve, 'America/New_York') == 'christmas' and
      logic.holiday_of(eve + 86400, 'America/New_York') == 'christmas' and
      logic.holiday_of(eve + 2 * 86400, 'America/New_York') == '' and
      logic.holiday_of(eve - 86400, 'America/New_York') == '' and logic.holiday_of(None, 'America/New_York') == '',
      'Christmas Eve and Christmas Day bring the Christmas scene, the days around them do not')
check(logic.holiday_of(logic.days_from_civil(2026, 12, 26) * 86400 + 3 * 3600, 'America/Los_Angeles') ==
      'christmas', 'the day is the board\'s own: still Christmas evening in California after midnight in London')
check(logic.holidays_on({}) and not logic.holidays_on({'apps_off': ['holidays']}), 'holiday scenes are on unless turned off')
flakes = [logic.snowflake(i, t) for i in range(36) for t in range(0, 20000, 250)]
check(all(0 <= x < 128 and -2 <= y < 66 for x, y, b in flakes) and
      logic.snowflake(3, 1000)[1] > logic.snowflake(3, 0)[1], 'snowflakes stay on the screen and fall')
rh = logic.Rotation(card_seconds=5, screen_seconds=5)
seen = []
for t in range(0, 3600, 1):
    f = rh.frame(t, [], ('weather', 'holiday'))
    if not seen or seen[-1][0] != f:
        seen.append((f, t))
starts = [t for f, t in seen if f[0] == 'holiday']
check(len(starts) == 4 and all(b - a >= logic.HOLIDAY_EVERY for a, b in zip(starts, starts[1:])) and
      all(rh.frame(t, [], ('weather',))[0] != 'holiday' for t in range(4000, 4100)),
      'on a holiday its scene plays four times an hour, and not on other days')
ra = logic.Rotation(card_seconds=5, screen_seconds=5)
ra.allowed = logic.allowed_kinds({'apps_off': ['weather', 'forecast', 'clock']})
kinds = set(ra.frame(t, [{'hex': 'a'}], ('weather', 'forecast', 'cities'))[0] for t in range(0, 300))
check(kinds == {'flight', 'cities'}, 'apps turned off never show')
rb = logic.Rotation(card_seconds=5, screen_seconds=5)
order = []
for t in range(0, 60):
    f = rb.frame(t, [], ('weather', 'forecast', 'cities'))[0]
    if not order or order[-1] != f:
        order.append(f)
check(order[:3] == ['weather', 'forecast', 'cities'], 'the 5-day forecast comes right after the weather here')
ra = logic.Rotation(card_seconds=5, screen_seconds=5)
ra.allowed = logic.allowed_kinds({'stay': 'clock'})
check(set(ra.frame(t, [{'hex': 'a'}], ('weather', 'cities'))[0] for t in range(300, 600)) == {'clock'},
      'the board can stay on one app')
ra = logic.Rotation(card_seconds=5, screen_seconds=5)
ra.allowed = logic.allowed_kinds({'stay': 'flights'})
check(ra.frame(700, [], ('weather',)) == ('clock', 0) and ra.frame(720, [{'hex': 'a'}], ('weather',)) == ('flight', 0),
      'staying on flights with none near shows the clock until one comes')

rb = logic.Rotation(card_seconds=5, screen_seconds=30)
first = rb.frame(0, [], ('weather', 'cities'))
rb.allowed = logic.allowed_kinds({'apps_off': [k for k, _, kinds in logic.APPS if first[0] in kinds]})
check(rb.frame(1, [], ('weather', 'cities'))[0] != first[0], 'an app turned off mid-turn stops at once')
FakeI75.pushed.clear()
s.fonts = {}
scr.BRAND_DIR = os.path.join(ROOT, 'brand') + '/'
for t in range(0, 12000, 500):
    s.christmas(t)
check(len(FakeI75.pushed) == 24 and all(frame_amps(f) <= scr.BUDGET_AMPS for f in FakeI75.pushed) and
      FakeI75.pushed[0] != FakeI75.pushed[1], 'the Christmas scene moves from frame to frame and stays inside the budget')
scr.BRAND_DIR = real_brand
s.fonts = {}

# Santa (December 8, "Needs Santa"): the sleigh over the tree, and his flight card on Christmas Eve evening
spots = [logic.sleigh_spot(t) for t in range(0, 20000, 50)]
check(spots[0][0] == 128 and spots[1][0] < spots[0][0] and min(x for x, y in spots) < -logic.SLEIGH_WIDTH and
      any(x == 128 for x, y in spots[1:]) and all(2 <= y <= 5 for x, y in spots),
      'the sleigh comes in at the right, flies left across the top of the sky, and comes round again')
at6 = logic.days_from_civil(2026, 12, 24) * 86400 + 23 * 3600          # 6 PM in Connecticut on Christmas Eve
check(logic.santa_time(at6, 'America/New_York') and not logic.santa_time(at6 - 60, 'America/New_York') and
      logic.santa_time(at6 + 6 * 3600 - 60, 'America/New_York') and not logic.santa_time(at6 + 6 * 3600, 'America/New_York')
      and not logic.santa_time(at6, 'America/Los_Angeles') and not logic.santa_time(None, 'America/New_York'),
      'Santa\'s flight shows on Christmas Eve from 6 PM to midnight, by the board\'s own clock')
check(logic.santa_card(0)[0] == ['SANTA1', 'NPL-HOME', 'Sleigh, 9 deer'] and
      len(set(logic.santa_card(p)[1] for p in range(3))) == 3 and logic.santa_card(3) == logic.santa_card(0),
      'Santa\'s card reads like a flight\'s, and its two lower lines take turns')
rs = logic.Rotation(card_seconds=5, screen_seconds=5)
order = []
for t in range(0, 900):
    f = rs.frame(t, [], ('weather', 'holiday', 'santa'))
    if not order or order[-1] != f[0]:
        order.append(f[0])
check('santa' in order and order[order.index('santa') - 1] == 'holiday' and order.count('santa') == 1,
      'on Christmas Eve evening Santa\'s card follows the Christmas scene')
rs = logic.Rotation(card_seconds=5, screen_seconds=5)
rs.allowed = logic.allowed_kinds({'apps_off': ['holidays']})
check(all(rs.frame(t, [], ('weather', 'holiday', 'santa'))[0] not in ('holiday', 'santa') for t in range(0, 900)),
      'turning off holiday scenes turns off Santa\'s card too')
FakeI75.pushed.clear()
s.flight(('', 0, '@sleigh'), *logic.santa_card(0))
check(len(FakeI75.pushed) == 1 and frame_amps(FakeI75.pushed[0]) <= scr.BUDGET_AMPS and
      sum(1 for c in FakeI75.pushed[0] if c[0] == 'rect' and c[1] < 41 and c[3] == 2) > 50,
      'Santa\'s card draws his sleigh where a logo goes, inside the budget')


# New Year's (December 8): a countdown to midnight, then champagne and confetti, and the scene all January 1
mid = logic.days_from_civil(2027, 1, 1) * 86400 + 5 * 3600            # midnight in Connecticut
ny = 'America/New_York'
check(logic.new_year_takeover(mid - 10, ny) == ('count', 10) and logic.new_year_takeover(mid - 1, ny) == ('count', 1)
      and logic.new_year_takeover(mid, ny) == ('party', 0) and logic.new_year_takeover(mid + 59, ny) == ('party', 59)
      and logic.new_year_takeover(mid + 60, ny) is None and logic.new_year_takeover(mid - 11, ny) == ('quiet', 11) and
      logic.new_year_takeover(mid - logic.QUIET - 1, ny) is None and logic.new_year_takeover(mid, 'America/Los_Angeles')
      is None and logic.new_year_takeover(None, ny) is None,
      'the countdown runs the last ten seconds of the year, the celebration the first minute, by the board\'s own clock')
check(logic.holiday_of(mid + 3600, ny) == 'newyear' and logic.holiday_of(mid - 3600, ny) == '' and
      logic.holiday_of(mid + 86400, ny) == '' and logic.local_year(mid, ny) == 2027 and logic.local_year(mid - 1, ny) == 2026,
      'the New Year scene takes its turns all of January 1, with the new year on it')
bits = [logic.confetti(i, t) for i in range(40) for t in range(0, 20000, 250)]
check(all(0 <= x < 128 and -3 <= y < 67 and 0 <= c < len(scr.CONFETTI) for x, y, c, u in bits) and
      logic.confetti(5, 1000)[1] != logic.confetti(5, 0)[1], 'confetti stays on the screen and falls')
FakeI75.pushed.clear()
s.fonts = {}
scr.BRAND_DIR = os.path.join(ROOT, 'brand') + '/'
for t in range(0, 9000, 300):
    s.new_year(t, 2027)
for n in range(10, 0, -1):
    s.countdown(n, 0)
check(len(FakeI75.pushed) == 40 and all(frame_amps(f) <= scr.BUDGET_AMPS for f in FakeI75.pushed) and
      FakeI75.pushed[0] != FakeI75.pushed[3], 'the countdown and the champagne move from frame to frame, inside the budget')
FakeI75.pushed.clear()
s.holiday('newyear', 1000, 2027)
check(len(FakeI75.pushed) == 1, 'the holiday turn draws the New Year scene')
scr.BRAND_DIR = real_brand
s.fonts = {}

# the rest of the year's holidays (December 8)
check(logic.easter(2026) == (4, 5) and logic.easter(2027) == (3, 28) and logic.easter(2028) == (4, 16) and
      logic.easter(2030) == (4, 21), 'Easter is reckoned for any year')
check(logic.thanksgiving(2026) == (11, 26) and logic.thanksgiving(2027) == (11, 25) and logic.thanksgiving(2030) ==
      (11, 28), 'Thanksgiving is the fourth Thursday in November')


def noon(y, m, d):
    return logic.days_from_civil(y, m, d) * 86400 + 17 * 3600


check(logic.hanukkah_night(noon(2026, 12, 4), ny) == 1 and logic.hanukkah_night(noon(2026, 12, 11), ny) == 8 and
      logic.hanukkah_night(noon(2026, 12, 12), ny) == 0 and logic.hanukkah_night(noon(2026, 12, 3), ny) == 0 and
      logic.hanukkah_night(noon(2028, 1, 1), ny) == 0 and logic.hanukkah_night(noon(2040, 12, 10), ny) == 0 and
      logic.hanukkah_night(noon(2027, 12, 31), ny) == 8, 'Hanukkah adds a night each day, from the table')
expect = {(2, 14): 'valentine', (3, 17): 'stpatrick', (7, 4): 'july4', (10, 31): 'halloween', (3, 28): 'easter',
          (11, 25): 'thanksgiving', (12, 26): 'hanukkah', (1, 1): 'newyear', (6, 1): ''}
check(all(logic.holiday_of(noon(2027, m, d), ny) == want for (m, d), want in expect.items()),
      'each holiday brings its own scene on its own day')
both = set(logic.holiday_of(noon(2027, 12, 24) + k * logic.HOLIDAY_EVERY, ny) for k in range(4))
check(both == {'christmas', 'hanukkah'} and logic.holidays_today(noon(2027, 12, 25), ny) == ['christmas', 'hanukkah'],
      'when Hanukkah and Christmas share a day, their scenes take turns')
check(logic.holiday_info('hanukkah', noon(2026, 12, 6), ny) == 3 and logic.holiday_info('newyear', noon(2027, 1, 1), ny)
      == 2027 and logic.holiday_info('july4', noon(2027, 7, 4), ny) == 0 and
      logic.holiday_info('july4', noon(2027, 7, 4) + 8 * 3600, ny) == 1 and logic.holiday_info('easter', 0, ny) == 0,
      'a scene gets the night, the year, or whether it is dark yet')
born = logic.birthday({})
check(born == {'year': 2001, 'month': 9, 'day': 20, 'name': ''} and logic.birthday({'birthday': []}) is None and
      logic.birthday({'birthday': [2001, 2, 30]}) is None and
      logic.birthday({'birthday': [0, 9, 20], 'birthday_name': 'Kevin'}) == {'year': 0, 'month': 9, 'day': 20,
                                                                          'name': 'Kevin'},
      'the board starts with the son\'s birthday, September 20, 2001; none can be set')
check(logic.birthday_age(born, noon(2027, 9, 20), ny) == 26 and logic.birthday_age(born, noon(2027, 9, 21), ny) == 0
      and logic.birthday_age(born, logic.days_from_civil(2027, 9, 20) * 86400 + 2 * 3600, ny) == 0 and
      logic.birthday_age(None, noon(2027, 9, 20), ny) == 0 and logic.birthday_age(born, None, ny) == 0,
      'the birthday is all day September 20 where the board is, and he turns 26 in 2027')
leap = {'year': 2000, 'month': 2, 'day': 29, 'name': ''}
check(logic.birthday_age(leap, noon(2027, 2, 28), ny) == 27 and logic.birthday_age(leap, noon(2028, 2, 29), ny) == 28
      and logic.birthday_age(leap, noon(2028, 2, 28), ny) == 0, 'a February 29 birthday shows on the 28th in other years')
check(logic.holidays_today(noon(2027, 9, 20), ny, born) == ['birthday'] and logic.holiday_of(noon(2027, 9, 20), ny) == ''
      and logic.holiday_info('birthday', noon(2027, 9, 20), ny, dict(born, name='Kevin')) == (26, 'Kevin') and
      logic.holidays_today(noon(2027, 12, 25), ny, dict(born, month=12, day=25))[:2] == ['birthday', 'christmas'],
      'the birthday scene shows that day, before any holiday that shares it')
bmid = logic.days_from_civil(2027, 9, 20) * 86400 + 4 * 3600          # midnight in New York (EDT)
check(logic.birthday_takeover(born, bmid, ny) == 0 and logic.birthday_takeover(born, bmid + 19, ny) == 19 and
      logic.birthday_takeover(born, bmid + 20, ny) is None and logic.birthday_takeover(born, bmid - 1, ny) is None,
      'just after midnight the birthday takes the screen for twenty seconds')
check(logic.birthday_words(26, '', 0) == ('Happy', 'Birthday!', '26 today!') and
      logic.birthday_words(26, 'Kevin', 0)[2] == '26 today!' and logic.birthday_words(26, 'Kevin', 3000)[2] == 'Kevin'
      and logic.birthday_words(True, 'Kevin', 0)[2] == 'Kevin' and logic.birthday_words(True, '', 0)[2] == '',
      'Happy Birthday, then the age, taking turns with a name')
check(logic.read_birthday('9/20/2001') == ([2001, 9, 20], '') and logic.read_birthday('9/20/01') == ([2001, 9, 20], '')
      and logic.read_birthday('2001-09-20') == ([2001, 9, 20], '') and logic.read_birthday('9/20') == ([0, 9, 20], '')
      and logic.read_birthday('') == ([], '') and logic.read_birthday('13/1/2001')[0] is None and
      logic.read_birthday('2/29/2001')[0] is None and logic.read_birthday('soon')[0] is None and
      logic.birthday_text({}) == '9/20/2001' and logic.birthday_text({'birthday': []}) == '',
      'the birthday is typed like 9/20/2001; a bad date is refused')
bd_old = {'birthday': [2001, 9, 20], 'birthday_name': 'Kevin'}
pg = web.form_page(['Home'], bd_old)
wz = web.wizard_page(['Home'], bd_old, '', TOKEN)
check('name="bday"' in pg and 'value="9/20/2001"' in pg and 'value="Kevin"' in pg and
      'name="bday" value="9/20/2001"' in wz and 'name="bday_name" value="Kevin"' in wz,
      'the Apps tab has the birthday; the simple setup carries it over')
base = {'pick': 'Home', 'password': 'longenough', 'zip': '32801'}
ch, err = web.read_choice(dict(base, bday='5/3/1990', bday_name='  Kris  '), lookup, bd_old)
ch2, _ = web.read_choice(dict(base), lookup, bd_old)
ch3, _ = web.read_choice(dict(base, bday=''), lookup, bd_old)
ch4, err4 = web.read_choice(dict(base, bday='31/31'), lookup, bd_old)
check(ch['birthday'] == [1990, 5, 3] and ch['birthday_name'] == 'Kris' and ch2['birthday'] == [2001, 9, 20] and
      ch2['birthday_name'] == 'Kevin' and ch3['birthday'] == [] and ch4 is None and 'birthday' in err4,
      'a saved birthday changes, stays, or is cleared from the page')
app_src = open(os.path.join(ROOT, 'sky', 'app.py')).read()
check('birthday_moment()' in app_src and 'logic.holiday_of(utc, net.zone, born)' in app_src and
      "holiday_info(scene, utc, net.zone, born)" in app_src, 'the board program celebrates the saved birthday')
s.fonts = {}
scr.BRAND_DIR = os.path.join(ROOT, 'brand') + '/'
for age, name, burst in ((26, '', False), (26, 'Kevin', False), (26, 'Kevin', True)):
    FakeI75.pushed.clear()
    for t in range(0, 6000, 400):
        s.birthday(t, age, name, burst)
    texts = [c[1] for c in s.g.calls if c[0] == 'text']
    check(len(FakeI75.pushed) == 15 and all(frame_amps(f) <= scr.BUDGET_AMPS for f in FakeI75.pushed) and
          len(set(map(str, FakeI75.pushed))) > 3,
          'the birthday scene (%s%s) moves and stays inside the budget' % (name or 'no name', ', midnight' if burst else ''))
FakeI75.pushed.clear()
s.holiday('birthday', 0, (26, ''))
check(len(FakeI75.pushed) == 1, 'the holidays app draws the birthday scene')
for scene, info in (('hanukkah', 8), ('hanukkah', 1), ('valentine', 0), ('stpatrick', 0), ('easter', 0), ('july4', 1),
                    ('july4', 0), ('halloween', 0), ('thanksgiving', 0)):
    FakeI75.pushed.clear()
    for t in range(0, 6000, 400):
        s.holiday(scene, t, info)
    check(len(FakeI75.pushed) == 15 and all(frame_amps(f) <= scr.BUDGET_AMPS for f in FakeI75.pushed) and
          len(set(map(str, FakeI75.pushed))) > 3, 'the %s scene (%d) moves and stays inside the budget' % (scene, info))
scr.BRAND_DIR = real_brand
s.fonts = {}

# ---------- baseball scores (December 8: live scores, minor leagues first, the majors as a switch) ----------
check(logic.read_teams('Hartford Yard Goats, yard goats\nHFD; Portland Sea Dogs') ==
      (['Hartford Yard Goats', 'yard goats', 'HFD', 'Portland Sea Dogs'], '') and
      logic.read_teams('')[0] == [] and logic.read_teams(', '.join('T%d' % i for i in range(7)))[0] is None and
      logic.read_teams('<b>Bad</b>')[0] == ['bBadb'], 'baseball teams are typed with commas, up to six, made plain')
league = [{'id': 538, 'name': 'Hartford Yard Goats', 'teamName': 'Yard Goats', 'locationName': 'Hartford',
           'shortName': 'Hartford', 'abbreviation': 'HFD'},
          {'id': 546, 'name': 'Portland Sea Dogs', 'teamName': 'Sea Dogs', 'locationName': 'Portland',
           'shortName': 'Portland', 'abbreviation': 'POR'},
          {'id': 1, 'name': 'Portland Pickles', 'teamName': 'Pickles', 'locationName': 'Portland', 'abbreviation': 'PKL'}]
check(logic.team_match(league, 'hartford yard goats')[0]['id'] == 538 and logic.team_match(league, 'HFD')[0]['id'] == 538
      and logic.team_match(league, 'Yard Goats')[0]['id'] == 538 and logic.team_match(league, 'Hartford')[0]['id'] == 538
      and logic.team_match(league, 'sea dog')[0]['id'] == 546 and
      logic.team_match(league, 'Portland') == (None, 'more than one team') and
      logic.team_match(league, 'Yankees') == (None, 'not found'), 'a typed team is found by any of its names')
check(logic.team_short(league[0]) == 'HFD' and logic.team_short({'name': 'Portland Sea Dogs'}) == 'Sea Dogs' and
      logic.team_short({'name': 'Somerset Patriots'}) == 'Patriots' and logic.team_short({}) == '?',
      'a team goes by its abbreviation, or the end of its name')
first_pitch = logic.days_from_civil(2027, 4, 10) * 86400 + 23 * 3600 + 5 * 60      # 7:05 PM in Connecticut
check(logic.iso_time('2027-04-10T23:05:00Z') == first_pitch and logic.iso_time('nope') is None and
      logic.local_date(first_pitch + 4 * 3600, 'America/New_York') == '2027-04-10',
      'game times are read from the service, and today is the board\'s own date')


def game(pk, state, detail, away=538, home=546, ar=None, hr=None, inning=None, half=None, when='2027-04-10T23:05:00Z'):
    g = {'gamePk': pk, 'gameDate': when, 'status': {'abstractGameState': state, 'detailedState': detail},
         'teams': {'away': {'team': {'id': away, 'name': 'Hartford Yard Goats'}},
                   'home': {'team': {'id': home, 'name': 'Portland Sea Dogs', 'abbreviation': 'POR'}}}}
    if ar is not None:
        g['teams']['away']['score'], g['teams']['home']['score'] = ar, hr
    if inning:
        g['linescore'] = {'currentInning': inning, 'inningState': half}
    return g


mine = {538: 'HFD'}
ny = 'America/New_York'
check(logic.game_row(game(1, 'Preview', 'Scheduled', ar=0, hr=0), mine, ny) == ('HFD', None, 'POR', None, '7:05PM', False)
      and logic.game_row(game(1, 'Live', 'In Progress', ar=3, hr=5, inning=7, half='Bottom'), mine, ny) ==
      ('HFD', 3, 'POR', 5, 'Bot 7', True) and
      logic.game_row(game(1, 'Live', 'In Progress', ar=3, hr=5, inning=7, half='Middle'), mine, ny)[4] == 'Mid 7' and
      logic.game_row(game(1, 'Final', 'Final', ar=4, hr=2), mine, ny)[4:] == ('Final', False) and
      logic.game_row(game(1, 'Final', 'Postponed'), mine, ny)[4] == 'Ppd' and
      logic.game_row(game(1, 'Live', 'Delayed: Rain', ar=1, hr=0), mine, ny)[4] == 'Delay' and
      logic.game_row({'teams': {}}, mine, ny) is None and logic.game_row(None, mine, ny) is None,
      'a game shows its start time, the inning while it is played, Final, or why it is not being played')
twice = {'dates': [{'games': [game(9, 'Final', 'Final', ar=1, hr=2, when='2027-04-10T17:05:00Z'),
                              game(8, 'Live', 'In Progress', ar=0, hr=0, inning=2, half='Top')]}]}
rows = logic.score_rows([twice, twice, None, {'dates': 'x'}], mine, ny)
check(len(rows) == 2 and rows[0][4] == 'Final' and rows[1][4] == 'Top 2',
      'each game shows once (two of the owner\'s teams can play each other), in the order they start')
cfg = {'teams': ['HFD'], 'mlb': False, 'teams_for': [['HFD'], False],
       'team_ids': [{'id': 538, 'short': 'HFD', 'sport': 12}, {'id': 147, 'short': 'NYY', 'sport': 1}, 'junk']}
check(logic.saved_teams(cfg) == [{'id': 538, 'short': 'HFD', 'sport': 12}] and
      logic.saved_teams(dict(cfg, teams=['POR'])) is None and logic.saved_teams({}) is None and
      logic.score_levels(cfg) == (11, 12, 13, 14) and logic.score_levels({'mlb': True})[-1] == 1,
      'teams found before are kept until the names or the major league switch change')
score_asks = []


def scores_answer(method, url, data=None, headers=None, timeout=None):
    score_asks.append(url)
    if '/teams?' in url:
        level = int(url.split('sportId=')[1].split('&')[0])
        return FakeResponse(200, json.dumps({'teams': league if level == 12 else []}).encode())
    if 'teamId=538' in url:
        return FakeResponse(200, json.dumps({'dates': [{'games': [game(5, 'Live', 'In Progress', ar=2, hr=1, inning=4,
                                                                       half='Top')]}]}).encode())
    return FakeResponse(200, json.dumps({'dates': []}).encode())


netmod.http.request = scores_answer
ns = netmod.Net()
found, missed = ns.find_teams(['Yard Goats', 'Portland', 'Yankees'], (11, 12, 13, 14))
check(found == [{'id': 538, 'short': 'HFD', 'sport': 12}] and missed == ['Portland (more than one team)',
      'Yankees (not found)'] and len(score_asks) == 4 and all(u.startswith(netmod.SCORES + 'teams?sportId=')
      and 'activeStatus=Y' in u for u in score_asks), 'teams are found level by level, and the ones not found say why')
score_asks.clear()
ns.utc_at, ns.mono_at = first_pitch, netmod.seconds()
got = ns.scores(found, ny)
check(got == [('HFD', 2, 'POR', 1, 'Top 4', True)] and len(score_asks) == 1 and
      'sportId=12&teamId=538&startDate=2027-04-10&endDate=2027-04-20' in score_asks[0] and
      'hydrate=linescore,team' in score_asks[0], 'scores are asked for each team, today and ten days on, at its level')
score_asks.clear()
check(ns.scores(found, ny) == got and not score_asks, 'scores are not asked again straight away')
ns.scores_at -= netmod.SCORES_LIVE
ns.scores(found, ny)
check(len(score_asks) == 1, 'while a game is being played its score is asked every minute')
netmod.http.request = lambda *a, **k: FakeResponse(500, b'')
ns.scores_at -= netmod.SCORES_LIVE
check(ns.scores(found, ny) == got, 'when the service does not answer the last scores stay')
check(netmod.Net().find_teams(['HFD'], (12,)) is None, 'no answer while finding teams means try again at the next start')
rz = logic.Rotation(card_seconds=5, screen_seconds=5)
check('scores' in set(rz.frame(t, [], ('weather', 'scores'))[0] for t in range(0, 120)) and
      'scores' not in set(logic.Rotation(5, 5).frame(t, [], ('weather',))[0] for t in range(0, 120)),
      'the scores screen takes its turn when there are games today, and not otherwise')
FakeI75.pushed.clear()
many = [('HFD', 3, 'POR', 5, 'Bot 7', True), ('Sea Dogs', None, 'Patriots', None, '12:05PM', False),
        ('SOM', 1, 'HFD', 0, 'Final', False), ('A', 0, 'B', 0, 'Top 1', True)]
s.scores(many[:1])
s.scores(many, 30)
check(len(FakeI75.pushed) == 2 and all(frame_amps(f) <= scr.BUDGET_AMPS for f in FakeI75.pushed) and
      any(c[0] == 'text' and c[1] == 'Bot 7' for c in FakeI75.every[-2]),
      'the scores screen draws inside the budget, and scrolls when there are more than three games')
pg = web.form_page([], {'zip': '32801', 'ssid': 'Home', 'teams': ['HFD', '<x>'], 'mlb': True, 'teams_for': [['HFD', '<x>'],
                   True], 'team_ids': [{'id': 538, 'short': 'HFD', 'sport': 12}], 'teams_missed': ['<x> (not found)']})
check('name="team1"' in pg and 'value="HFD"' in pg and 'value="&lt;x&gt;"' in pg and 'name="team6"' in pg and
      'name="team7"' not in pg and 'name="mlb" value="on" checked' in pg and 'Found: HFD' in pg and
      'Not found: &lt;x&gt; (not found)' in pg, 'the Apps tab has a box for each of six baseball teams, the major league box, and what was found')
old_cfg = dict(cfg)
kept, e = web.read_choice(dict(form_ok, apps_form='1', teams='HFD'), lookup, old_cfg)
changed, e = web.read_choice(dict(form_ok, apps_form='1', teams='HFD', mlb='on'), lookup, old_cfg)
check(kept['teams'] == ['HFD'] and kept['team_ids'] == old_cfg['team_ids'] and changed['mlb'] is True and
      'team_ids' not in changed and web.read_choice(dict(form_ok, teams=', '.join('T%d' % i for i in range(7))),
                                                    lookup)[0] is None,
      'teams found before are kept on a save; a change means looking again; more than six are refused')

class FakeQR:
    def __init__(self):
        self.text = ''

    def set_text(self, t):
        self.text = t

    def get_size(self):
        # the smallest version at the lowest error correction, as Pimoroni's module picks: capitals, digits and a
        # few marks make the smaller alphanumeric kind, anything else bytes
        alnum = all(c in '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:' for c in self.text)
        caps = (25, 47, 77) if alnum else (17, 32, 53)
        n = next(21 + 4 * i for i, c in enumerate(caps) if len(self.text) <= c)
        return n, n

    def get_module(self, x, y):
        return (x * 7 + y * 3) % 5 == 0


scr.qrcode = types.SimpleNamespace(QRCode=FakeQR)
s.code_page(setup.JOIN_CODE, ['Scan to join', 'skypuppy3d', '-setup', 'then open', '192.168.4.1'], 'Set me up')
rects = [c for c in s.g.calls if c[0] == 'rect']
words = [c for c in s.g.calls if c[0] == 'text']
check(rects and rects[0][1:5] == (0, 0, 62, 62) and all(c[1] + c[3] <= 62 and c[2] + c[4] <= 62 for c in rects) and
      all(c[2] >= 64 for c in words) and not s.g.off,
      'the setup code (25 squares) fills the left half, squares two lights wide with a three-square border; words right')
check(all((c[1] - 6) % 2 == 0 and (c[2] - 6) % 2 == 0 and c[4] == 2 and c[3] % 2 == 0 for c in rects[1:]),
      'every dark square of the code is two by two lights, on the grid')
lit = s.g.calls[s.g.calls.index(rects[0]) - 1]
check(lit[0] == 'pen' and 0 < (lit[1] >> 16) <= 0x80, 'the code is lit a steady mid grey, not full white, so it does not bleed')
check(frame_amps(FakeI75.pushed[-1]) <= scr.BUDGET_AMPS,
      'the code\'s lit square stays inside the power budget (%.2f amps)' % frame_amps(FakeI75.pushed[-1]))
s.code_page('HTTP://192.168.1.23', ['Settings:', 'scan, or', 'type', '192.168.1.23', 'in a browser'], 'Settings')
check([c for c in s.g.calls if c[0] == 'rect'][0][1:5] == (0, 0, 58, 58) and
      '192.168.1.23' in [c[1] for c in s.g.calls if c[0] == 'text'],
      'the settings address in capitals is the smallest code: two-light squares with the full four-square border, '
      'and the address in words beside it')
s.code_page('http://192.168.100.200/some/longer/path', ['a'], 'x')
r0 = [c for c in s.g.calls if c[0] == 'rect'][0]
check(r0[1:3] == (0, 0) and r0[3] <= 64, 'a longer code still fits, with smaller squares or border')
scr.qrcode = None
s.code_page(setup.JOIN_CODE, ['a', 'b'], 'Set me up')
check([c[1] for c in s.g.calls if c[0] == 'text'][:1] == ['Set me up'] and not
      [c for c in s.g.calls if c[0] == 'rect'], 'without the QR code module the page shows words')

# ---------- the internet code: range, weather screens, cities, the board's name ----------
names_set = []
sys.modules['network'].hostname = lambda n: names_set.append(n)
wx_asked = []
overhead_now = []
station_obs = {'properties': {'temperature': {'value': 22.2}, 'textDescription': 'Partly Cloudy'}}


def wx_answer(method, url, data=None, headers=None, timeout=None):
    wx_asked.append(url)
    if url.startswith('https://api.adsb.lol/v2/point/'):
        return FakeResponse(200, json.dumps({'ac': overhead_now}).encode())
    if url.endswith('/points/28.5400,-81.3800'):
        return FakeResponse(200, json.dumps({'properties': {
            'forecast': 'https://api.weather.gov/gridpoints/MLB/26,68/forecast',
            'observationStations': 'https://api.weather.gov/gridpoints/MLB/26,68/stations',
            'timeZone': 'America/New_York',
            'relativeLocation': {'properties': {'city': 'Orlando', 'state': 'FL'}}}}).encode())
    if url.endswith('/stations'):
        return FakeResponse(200, json.dumps({'features': [{'properties': {'stationIdentifier': 'KORL'}}]}).encode())
    if '/observations/latest' in url:
        return FakeResponse(200, json.dumps(station_obs).encode())
    if url.endswith('/forecast'):
        return FakeResponse(200, json.dumps({'properties': {'periods': week}}).encode())
    return FakeResponse(500, b'')


netmod.http.request = wx_answer
nt = netmod.Net()
check(names_set == ['skypuppy3d'], 'the board takes the name skypuppy3d, for http://skypuppy3d.local')
nt.planes(28.54, -81.38, '', 25)
check(wx_asked[-1] == 'https://api.adsb.lol/v2/point/28.5400/-81.3800/22', 'the flight networks are asked for the range')
nt.planes(28.54, -81.38)
check(wx_asked[-1].endswith('/9'), 'and for 10 miles unless set otherwise')
w = nt.weather(28.54, -81.38)
check(w and w['temp'] == 72 and w['high'] == 81 and w['days'][0][0] == 'Sat' and w['town'] == 'Orlando, FL',
      'the weather screens\' readings, with the town the Weather Service names')
check(logic.town_name({'properties': {'city': 'Redding', 'state': 'CT'}}) == 'Redding, CT' and
      logic.town_name({'properties': {'city': 'Redding'}}) == 'Redding' and logic.town_name(None) == '' and
      logic.town_name({'properties': {'city': 'A' * 40, 'state': 'Connecticut'}}) == 'A' * 16 + ', Co',
      'the town name is kept short: Redding, CT')
app_src = open(os.path.join(ROOT, 'sky', 'app.py')).read()
check('weather_at = now - WEATHER_EVERY + WEATHER_RETRY' in app_src and 'WEATHER_RETRY = 60' in app_src,
      'when the local weather does not answer, the board asks again in a minute')
wx_asked.clear()
default_places = logic.city_places(logic.city_list({}), lambda z: None)
got = nt.city_weather(default_places)
again = nt.city_weather(default_places)
check(wx_asked == ['https://api.weather.gov/stations/KLGA/observations/latest'] and got == {'New York': (72, 'partly', 'Partly Cloudy')}
      and again == got, 'one city at a time, in turn, starting with New York')
nt.city_asked -= netmod.CITY_FIRST
check('Chicago' in nt.city_weather(default_places) and wx_asked[-1].endswith('/KORD/observations/latest'),
      'then the next city, a few seconds later while some have not answered yet')
nt.cities.clear()
wx_asked.clear()
mine = logic.city_places(['32801', 'Denver'], lambda z: (28.54, -81.38) if z == '32801' else None)
nt.city_turn, nt.city_asked = 0, -999
got = nt.city_weather(mine)
check(wx_asked[:3] == ['https://api.weather.gov/points/28.5400,-81.3800',
                       'https://api.weather.gov/gridpoints/MLB/26,68/stations',
                       'https://api.weather.gov/stations/KORL/observations/latest'] and '32801' in got
      and mine[0]['station'] == 'KORL', 'a city typed as a ZIP code has its station looked up once, then its weather')
check(logic.city_rows(got, mine) == [('Orlando', 72, 'partly', 'Partly Cloudy')], 'its screen uses the name it found, or the ZIP')
# a gridpoint's stations list is long: only the first few ids are read, a piece at a time
big = json.dumps({'features': [{'id': 'x' * 300, 'properties': {'stationIdentifier': sid, 'name': 'y' * 500}}
                               for sid in ('KDXR', 'KBDR', 'KHPN', 'KOXC', 'KHVN')]}).encode()
for size in (1, 7, 64, 1024):
    rd = logic.StationIds(3)
    for i in range(0, len(big), size):
        rd.feed(big[i:i + size])
    check(rd.ids == ['KDXR', 'KBDR', 'KHPN'], 'the station reader finds the nearest three, in pieces of %d' % size)
real_answer = netmod.http.request
null_obs = {'properties': {'temperature': {'value': None}, 'textDescription': ''}}


def ct_answer(method, url, data=None, headers=None, timeout=None):
    wx_asked.append(url)
    if url.endswith('/points/41.3000,-73.4000'):
        return FakeResponse(200, json.dumps({'properties': {
            'observationStations': 'https://api.weather.gov/gridpoints/OKX/20,70/stations',
            'timeZone': 'America/New_York', 'relativeLocation': {'properties': {'city': 'Redding', 'state': 'CT'}}}}).encode())
    if url.endswith('/OKX/20,70/stations'):
        return FakeResponse(200, big)
    if url.endswith('/KDXR/observations/latest'):
        return FakeResponse(200, json.dumps(null_obs).encode())
    if url.endswith('/KBDR/observations/latest'):
        return FakeResponse(200, json.dumps(station_obs).encode())
    return FakeResponse(500, b'')


netmod.http.request = ct_answer
nt.cities.clear()
nt.city_notes.clear()
wx_asked.clear()
ct = logic.city_places(['06896'], lambda z: (41.3, -73.4))
nt.city_turn, nt.city_asked = 0, -999
got = nt.city_weather(ct)
check('06896' not in got and ct[0]['stations'] == ['KDXR', 'KBDR', 'KHPN'] and ct[0]['station'] == 'KBDR' and
      ct[0]['name'] == 'Redding' and 'KDXR gave no temperature' in nt.city_notes['06896'],
      'a ZIP city whose nearest station sends no temperature moves on to the next nearest')
words = logic.city_words(ct, got, nt.city_notes)
check(words.startswith('Weather cities with no reading yet: Redding (06896): station KDXR'),
      'the settings page says which city has no reading yet and why')
nt.city_asked -= netmod.CITY_FIRST
got = nt.city_weather(ct)
check(got.get('06896') == (72, 'partly', 'Partly Cloudy') and '06896' not in nt.city_notes and
      logic.city_words(ct, got, nt.city_notes) == '' and
      logic.city_rows(got, ct) == [('Redding', 72, 'partly', 'Partly Cloudy')],
      'then Redding shows with the next station\'s reading, and the note goes')
netmod.http.request = real_answer
web.city_status = 'Weather cities with no reading yet: Redding (06896): station KDXR gave no temperature.'
check('Redding (06896): station KDXR gave no temperature.' in web.form_page([], {}),
      'the Apps tab shows that line under the weather city boxes')
web.city_status = ''
check('no reading yet' not in web.form_page([], {}), 'and nothing when every city has a reading')
check(nt.city_weather([]) == {}, 'no weather cities: nothing to ask')
check(nt.address() == '' or isinstance(nt.address(), str), 'the board says its address when it has one')

# ---------- the board program, run on a pretend board ----------


class StopApp(BaseException):
    pass


class PhoneSock:
    def __init__(self, raw):
        self.raw, self.out = raw, b''

    def settimeout(self, t):
        pass

    def recv(self, n):
        part, self.raw = self.raw[:n], self.raw[n:]
        return part

    def send(self, b):
        self.out += bytes(b)
        return len(b)

    def close(self):
        pass


class PretendServer:
    waiting = []

    def setsockopt(self, *a):
        pass

    def bind(self, a):
        pass

    def listen(self, n):
        pass

    def settimeout(self, t):
        assert t == 0, 'the settings server must never wait'

    def accept(self):
        if PretendServer.waiting:
            return PretendServer.waiting.pop(0), ('192.168.1.50', 5000)
        raise OSError(11)


class PretendRadio(Radio):
    def ifconfig(self):
        return ('192.168.1.23', '255.255.255.0', '192.168.1.1', '192.168.1.1')


def run_app(steps, config, presses=(), phones=(), lookup=None):
    """Run sky/app.py for a number of loop steps of a second each on a pretend board; returns (texts drawn, saved
    settings, how it ended)."""
    clock = [1_000_000.0]
    sleeps = [0]
    saved = []
    real_sleep, real_time = time.sleep, time.time

    def fake_sleep(t):
        clock[0] += max(t, 1)
        sleeps[0] += 1
        if sleeps[0] in presses:
            s_app = sys.modules['sky.app'].screen
            s_app.i75.held.add(0)
        elif sleeps[0] - 1 in presses:
            sys.modules['sky.app'].screen.i75.held.discard(0)
        if sleeps[0] in phones:
            PretendServer.waiting.append(phones[sleeps[0]])
        if sleeps[0] >= steps:
            raise StopApp('steps done')

    def reset():
        raise StopApp('reset')

    fake_socket = types.SimpleNamespace(socket=lambda *a: PretendServer(), AF_INET=2, SOCK_STREAM=1, SOL_SOCKET=1,
                                        SO_REUSEADDR=2, getaddrinfo=lambda h, p: [(0, 0, 0, '', (h, p))])
    real = {m: sys.modules.get(m) for m in ('socket', 'machine')}
    sys.modules['socket'] = fake_socket
    sys.modules['machine'] = types.SimpleNamespace(reset=reset)
    sys.modules['network'].WLAN = PretendRadio
    real_load, real_save, real_zip = store.load_config, store.save_config, store.zip_place
    store.zip_place = lookup or globals()["lookup"]
    real_trial, real_check, real_worked = updater.update_on_trial, updater.check, updater.update_worked
    store.load_config, store.save_config = (lambda: dict(config)), saved.append
    updater.update_on_trial, updater.check, updater.update_worked = (lambda: False), (lambda: False), (lambda: None)
    time.sleep, time.time = fake_sleep, (lambda: clock[0])
    FakeI75.pushed.clear()
    how = ''
    try:
        sys.modules.pop('sky.app', None)
        importlib.import_module('sky.app')
    except StopApp as e:
        how = str(e)
    finally:
        time.sleep, time.time = real_sleep, real_time
        store.load_config, store.save_config, store.zip_place = real_load, real_save, real_zip
        updater.update_on_trial, updater.check, updater.update_worked = real_trial, real_check, real_worked
        for m, mod in real.items():
            if mod is None:
                sys.modules.pop(m, None)
            else:
                sys.modules[m] = mod
    texts = [[c[1] for c in frame if c[0] == 'text'] for frame in FakeI75.pushed]
    return texts, saved, how


class NtpSock:
    """A pretend time server: answers when NtpSock.answer holds bytes, else times out."""
    answer = b''
    asked = 0

    def __init__(self, *a):
        pass

    def settimeout(self, t):
        pass

    def sendto(self, data, addr):
        NtpSock.asked += 1

    def recv(self, n):
        if not NtpSock.answer:
            raise OSError(110)
        return NtpSock.answer

    def close(self):
        pass


netmod.socket = types.SimpleNamespace(getaddrinfo=lambda h, p: [(0, 0, 0, '', (h, p))], socket=NtpSock, AF_INET=2,
                                      SOCK_DGRAM=2)


def dated(answer):
    """The same answers, each with the Date a web server sends, so the board knows the time."""
    def ask(method, url, data=None, headers=None, timeout=None):
        r = answer(method, url, data, headers, timeout)
        r.headers = dict(r.headers, Date='Sun, 22 Nov 2026 15:04:05 GMT')
        return r
    return ask


netmod.http.request = wx_answer
from sky import store   # noqa: E402
cfg = {'ssid': 'Home', 'password': 'savedpass1', 'zip': '32801', 'lat': 28.54, 'lon': -81.38, 'antenna': '',
       'follow': [], 'screen_seconds': 5}
texts, saved, how = run_app(400, cfg, presses=(200,))
flat = [t for frame in texts for t in frame]
check(how == 'steps done' and not any('Oops' in t for t in flat), 'the board program runs on a pretend board, no errors')
_first_code = [i for i, frame in enumerate(texts) if 'Settings:' in frame]
check(texts[0][0] == 'Starting' and texts[1] == ['Joining Wi-Fi', 'Home'] and _first_code and
      '192.168.1.23' in texts[_first_code[0]] and any('72F' in f for f in texts[:_first_code[0]]),
      'after joining the Wi-Fi it shows how to reach settings, once the board has looked at the weather')
check('72F' in flat and 'High 81  Low 62' in flat and 'Sat' in flat and 'New York' in flat and
      any(t.endswith(', November 22') or ',' in t for t in flat), 'with no flights it shows weather, days, cities, clock')
at_press = [i for i, frame in enumerate(texts) if 'Settings:' in frame]
check(len(at_press) >= 2 and at_press[-1] > 5, 'pressing button A shows the settings address again')
form = b'ssid=Home&password=&zip=32801&range=12&overhead=30&card=9&screens=8&t='
phone_get = PhoneSock(b'GET / HTTP/1.1\r\nHost: skypuppy3d.local\r\n\r\n')
texts, saved, how = run_app(60, cfg, phones={30: phone_get})
check(b'SkyPuppy3D settings' in phone_get.out and b'id="t1" checked' in phone_get.out and not saved,
      'on the home Wi-Fi the board serves the settings page while it shows flights')
token_now = phone_get.out.split(b'name="t" value="')[1].split(b'"')[0]
check(len(token_now) == 16, 'the page carries this start\'s token')


class SavePhone(PhoneSock):
    """A phone that reads the page first, then sends the form back with the page's token."""

    def __init__(self, page_phone):
        PhoneSock.__init__(self, None)
        self.page_phone = page_phone

    def recv(self, n):
        if self.raw is None:
            t = self.page_phone.out.split(b'name="t" value="')[1].split(b'"')[0]
            body = form + t
            self.raw = (b'POST /save HTTP/1.1\r\nHost: 192.168.1.23\r\nContent-Length: %d\r\n\r\n' % len(body) +
                        body)
        return PhoneSock.recv(self, n)


overhead_now.append({'hex': 'a1b2c3', 'flight': 'DAL1234 ', 'alt_baro': 3000, 'baro_rate': 900, 'gs': 180,
                     'track': 90, 'lat': 28.55, 'lon': -81.38, 't': 'B738'})
texts, saved, how = run_app(100, cfg)
flat = [t for frame in texts for t in frame]
check(how == 'steps done' and 'DL1234' in flat and 'Delta' in flat and '3,000 ft' in flat and
      any(t.startswith('Flying E at 180 kt') for t in flat) and any(' mi ' in t and 'of you' in t for t in flat) and
      not any('Oops' in t for t in flat), 'a flight overhead takes the screen, its bottom line taking turns')
overhead_now.clear()
phone_get = PhoneSock(b'GET / HTTP/1.1\r\nHost: skypuppy3d.local\r\n\r\n')
phone_save = SavePhone(phone_get)
texts, saved, how = run_app(60, cfg, phones={20: phone_get, 25: phone_save})
check(how == 'reset' and saved and saved[0]['range_miles'] == 12 and saved[0]['password'] == 'savedpass1' and
      b'Saved' in phone_save.out, 'a save from the phone is kept and the board restarts with it')

netmod.http.request = dated(wx_answer)
texts, saved, how = run_app(100, cfg)
_app = open(os.path.join(ROOT, 'sky', 'app.py')).read()
_code = int(re.search(r'^STARTUP_CODE = (\d+)', _app, re.M).group(1))
_words = [i for i, frame in enumerate(texts) if 'same Wi-Fi, open' in frame]
_setup = open(os.path.join(ROOT, 'sky', 'setup.py')).read()
check(_code >= 30 and _words and 'Settings:' in texts[_words[0] - 1] and
      "'code': 30" in _setup and 'Settings:' not in ' '.join(texts[-1]),
      'after joining the Wi-Fi the settings code stays up %d seconds, then the words, then the board; setup mode '
      'shows its code 30 seconds at a time' % _code)
_known = [i for i, frame in enumerate(texts) if 'Settings:' in frame]
check(_known and _known[0] < 8 and not any(f == ['Waiting for', 'the time'] for f in texts),
      'once the time and the first weather are in, the settings code comes up straight away')
phone_open = PhoneSock(b'GET / HTTP/1.1\r\nHost: 192.168.1.23\r\n\r\n')
texts, saved, how = run_app(100, cfg, phones={8: phone_open})
_after = [i for i, frame in enumerate(texts) if 'Settings:' in frame or 'same Wi-Fi, open' in frame]
check(b'SkyPuppy3D settings' in phone_open.out and _after and
      not any('same Wi-Fi, open' in f for f in texts), 'when a phone opens the settings page, the code leaves the board')
netmod.http.request = wx_answer
NtpSock.answer = bytes(40) + (1795359845 + 2208988800).to_bytes(4, 'big') + bytes(4)
texts, saved, how = run_app(100, cfg)
check(NtpSock.asked and not any(f == ['Waiting for', 'the time'] for f in texts) and
      [f for f in texts if 'Settings:' in f], 'with no Date from the web, the time comes from a time server')
NtpSock.answer, NtpSock.asked = b'', 0
check("'in a browser'" in _app and 'Safari' not in web.form_page([], cfg) and 'Android' in web.HOME_TIP and
      'iPhone' in web.HOME_TIP, 'the board and the settings page speak to any phone, not only an iPhone')
netmod.http.request = lambda *a, **k: (_ for _ in ()).throw(OSError(-2))
texts, saved, how = run_app(40, cfg)
check(['Waiting for', "Can't find server"] in texts and 1 <= NtpSock.asked <= 2,
      'with no internet the waiting screen says why, and the time server is asked at most each half minute')
NtpSock.answer = bytes(40) + (1795359845 + 2208988800).to_bytes(4, 'big') + bytes(4)
texts, saved, how = run_app(200, cfg)
check(how == 'steps done' and any("Can't find server" in f and any(':' in t for t in f) for f in texts),
      'when nothing has answered for two minutes, the clock says why in small letters')
netmod.http.request = lambda *a, **k: (_ for _ in ()).throw(MemoryError())
texts, saved, how = run_app(400, cfg)
check(how == 'reset' and ['Restarting', 'Out of memory'] in texts,
      'five minutes of memory failures restart the board, which clears them')
texts, saved, how = run_app(120, dict(cfg, flip=True))
check(how == 'steps done' and any('FRI' in f or 'SUN' in f for f in texts),
      'with the flip clock picked, the clock shows on cards')
NtpSock.answer = b''
netmod.http.request = wx_answer
real_wx = netmod.http.request
census_asked = []


def census_answer(method, url, data=None, headers=None, timeout=None):
    if url.startswith(logic.GEOCODER):
        census_asked.append(url)
        return FakeResponse(200, json.dumps(census).encode())
    return real_wx(method, url, data, headers, timeout)


netmod.http.request = census_answer
texts, saved, how = run_app(10, dict(cfg, spot='12 Main St, Orlando FL', look_up='12 Main St, Orlando FL'))
check(census_asked and saved and saved[0]['lat'] == 28.5501 and saved[0]['exact'] and 'look_up' not in saved[0],
      'an address is looked up once the board is on the Wi-Fi, and its spot is kept')
census = {'result': {'addressMatches': []}}
texts, saved, how = run_app(10, dict(cfg, spot='12 Nowhere Rd', look_up='12 Nowhere Rd'))
check(saved and saved[0]['lat'] == 28.54 and saved[0]['spot_missed'] and 'look_up' not in saved[0],
      'an address the Census Bureau cannot find keeps the ZIP\'s middle, and the page says so')
check('could not find that address' in web.form_page([], saved[0]) and '28.5400, -81.3800 (the middle of ZIP code 32801)'
      in web.form_page([], saved[0]), 'the settings page says the address was not found, and where the board is')
# Dec 18: a Florida address typed with the Connecticut ZIP code still in its box: the board stayed in Connecticut
census = {'result': {'addressMatches': [{'coordinates': {'x': -80.1373, 'y': 26.1224},
                                          'matchedAddress': '1 E LAS OLAS BLVD, FORT LAUDERDALE, FL, 33301',
                                          'addressComponents': {'zip': '33301'}}]}}
_zips = {'06896': (41.30, -73.38), '33301': (26.12, -80.14), '32801': (28.54, -81.38)}
texts, saved, how = run_app(10, dict(cfg, zip='06896', lat=41.30, lon=-73.38, spot='1 E Las Olas Blvd, Fort Lauderdale FL',
                                     look_up='1 E Las Olas Blvd, Fort Lauderdale FL'), lookup=_zips.get)
check(saved and saved[0]['zip'] == '33301' and saved[0]['lat'] == 26.1224 and saved[0]['exact'] and
      saved[0]['zip_was'] == '06896' and not saved[0].get('spot_missed'),
      'an address in another ZIP code moves the board there, ZIP code and all')
_page = web.form_page([], saved[0]) if saved else ''
check('26.1224, -80.1373 (1 E LAS OLAS BLVD, FORT LAUDERDALE, FL, 33301)' in _page and
      'Moved to Fort Lauderdale, FL 33301 to match the address.' in _page and 'value="33301"' in _page,
      'the settings page shows the spot that took, the address it matched and the new ZIP code')
_keep, _ = web.read_choice({'ssid': 'Home', 'password': 'savedpass1', 'zip': '33301',
                           'spot': '1 E Las Olas Blvd, Fort Lauderdale FL'}, _zips.get, saved[0] if saved else {})
check(_keep and _keep['exact'] and _keep['lat'] == 26.1224 and 'look_up' not in _keep and
      _keep.get('spot_found', '').startswith('1 E LAS OLAS'), 'saving again keeps the spot without looking it up again')
_c = {'zip': '06896', 'lat': 41.3, 'lon': -73.38}
logic.take_address(_c, (26.1224, -80.1373, '', 'SOMEWHERE'), _zips.get)
check(_c.get('spot_missed') and _c['lat'] == 41.3 and _c['zip'] == '06896',
      'a far address with no ZIP code of its own is not taken: the page asks to check it')
_c = {'zip': '06896', 'lat': 41.3, 'lon': -73.38}
logic.take_address(_c, (41.2900, -73.3700, '06896', '12 MAIN ST, REDDING, CT, 06896'), _zips.get)
check(_c['exact'] and _c['zip'] == '06896' and 'zip_was' not in _c and logic.place_words(_c) ==
      '41.2900, -73.3700 (12 MAIN ST, REDDING, CT, 06896)', 'an address near its ZIP code is taken as before')
# Dec 18: "Changed weather list to include oldsmar, fl and it won't save and restart"
_ok, _e = web.read_choice({'ssid': 'Home', 'password': 'password1', 'zip': '32801', 'cities': 'Miami, FL\nAtlanta'},
                          lookup, {})
check(_ok and _ok['cities'] == ['Miami', 'Atlanta'], 'a known city typed with its state, like Miami, FL, is taken')
_f = {'t': 'tok', 'ssid': 'Home', 'password': 'password1', 'zip': '32801', 'apps_form': '1', 'city1': 'Oldsmar, FL'}
web.join_lines(_f, 'city', logic.MOST_CITIES, 'cities')
_ok, _e = web.read_choice(_f, lookup, {})
check(_ok is None and "doesn't know Oldsmar by name" in _e and 'ZIP code' in _e and web.error_tab == 't4',
      'a town the board does not know is refused with a reason naming it and asking for its ZIP code')
_p = web.form_page([], {}, _e, True, 'tok', _f, web.error_tab)
check('id="t4" checked' in _p and _p.count('Oldsmar by name') == 2 and 'value="Oldsmar, FL"' in _p,
      'the page opens on the Apps tab, with the reason at the top and again over the weather cities')
_real_form = web.form_page
web.form_page = lambda *a, **k: (_ for _ in ()).throw(MemoryError())
_body = 't=%s&ssid=Home&password=password1&zip=32801&apps_form=1&city1=zip&cityzip1=Oldsmar%%2C+FL' % TOKEN
_sent, _ch = ask(('POST /save HTTP/1.1\r\nHost: skypuppy3d.local\r\nContent-Length: %d\r\n\r\n%s'
                  % (len(_body), _body)).encode(), home=True, hosts=web.home_hosts('192.168.1.5'))
check(_ch is None and 'Not saved' in _sent and 'Oldsmar' in _sent,
      'short of memory for the whole page, the phone still hears why nothing was saved')
web.form_page = _real_form
# the save itself: a typed spot wins over the ZIP code in the box (Dec 18: "the app doesn't care about the address")
_form = {'ssid': 'Home', 'password': 'savedpass1', 'zip': '06896'}
web.zip_nearest = lambda la, lo: '34684' if abs(la - 28.07) < 0.2 else ''
_z2 = dict(_zips, **{'34684': (28.08, -82.72)})
_c, _e = web.read_choice(dict(_form, spot='28.069372,-82.701016'), _z2.get, {})
check(not _e and _c['zip'] == '34684' and _c['lat'] == 28.069372 and _c['exact'] and _c['zip_was'] == '06896' and
      'Moved to ZIP 34684 to match the latitude and longitude.' in web.spot_note(_c),
      'latitude and longitude far from the ZIP code move the board to the nearest ZIP code, and the page says so')
_c, _e = web.read_choice(dict(_form, spot='48.1, -122.1'), _z2.get, {})
check(_c is None and 'no ZIP code is near it' in _e, 'numbers near no ZIP code the board knows are refused, in red')
web.zip_nearest = None
_c, _e = web.read_choice(dict(_form, spot='28.069372,-82.701016'), _z2.get, {})
check(_c is None and 'more than 50 miles' in _e, 'without the ZIP table the old check stands')
_asked = []
web.find_address = lambda t: (_asked.append(t), (28.0701, -82.7002, '34683', '123 MAIN ST, PALM HARBOR, FL, 34683'))[1]
_z3 = dict(_z2, **{'34683': (28.07, -82.73)})
_c, _e = web.read_choice(dict(_form, spot='123 Main St, Palm Harbor FL'), _z3.get, {})
check(_asked and not _e and _c['zip'] == '34683' and _c['lat'] == 28.0701 and 'look_up' not in _c and
      web.spot_note(_c).startswith('Moved to Palm Harbor, FL 34683 to match the address. The board is at 28.0701'),
      'on the home network an address is looked up as it is saved, and the board moves to its ZIP code')
check('Moved to Palm Harbor, FL 34683' in web.done_page('Home', True, False, web.spot_note(_c)),
      'the Saved page says where the board is now')
web.find_address = lambda t: False
_c, _e = web.read_choice(dict(_form, spot='1 Nowhere Rd, Nothing FL'), _z3.get, {})
check(_c is None and "couldn't find that address" in _e, 'an address it cannot find is shown in red and nothing is saved')
web.find_address = lambda t: (26.1, -80.1, '', 'SOMEWHERE')
_c, _e = web.read_choice(dict(_form, spot='1 Somewhere Rd, FL'), _z3.get, {})
check(_c is None and 'Type the ZIP code where the address is' in _e, 'a far address with no ZIP code asks for the ZIP')
web.find_address = lambda t: None
_c, _e = web.read_choice(dict(_form, spot='1 Somewhere Rd, FL'), _z3.get, {})
check(not _e and _c['look_up'] == '1 Somewhere Rd, FL', 'with no answer the address is looked up at the next start')
web.find_address = None
import sky.store as _store
check(_store.zip_nearest(28.069372, -82.701016) in ('34683', '34684') or not os.path.exists(_store.ZIPS),
      'the ZIP table finds Palm Harbor for its numbers')
check(logic.address_found({'result': {'addressMatches': [{'coordinates': {'x': -81.37, 'y': 28.55},
                                                           'matchedAddress': '12 MAIN ST, ORLANDO, FL, 32801'}]}})
      == (28.55, -81.37, '32801', '12 MAIN ST, ORLANDO, FL, 32801') and logic.address_found({}) is None,
      'the Census answer also gives the ZIP code and the address it matched')
netmod.http.request = lambda *a, **k: (_ for _ in ()).throw(OSError('offline'))
texts, saved, how = run_app(5, dict(cfg, look_up='12 Main St, Orlando FL'))
check(not saved and how == 'steps done', 'with no answer the board carries on and tries again at the next start')
netmod.http.request = real_wx

for m in ('requests', 'network', 'machine', 'interstate75'):
    sys.modules.pop(m, None)

# ---------- the other sports (ESPN scoreboards) and scoreboard mode ----------


def espn_team(abbr, short, full, loc, name, home, score, extra=True):
    t = {'id': '1', 'homeAway': home, 'winner': False, 'score': score,
         'team': {'id': '15', 'abbreviation': abbr, 'displayName': full, 'shortDisplayName': short, 'name': name,
                  'location': loc, 'color': '008e97', 'logo': 'https://a.espncdn.com/x.png',
                  'links': [{'rel': ['clubhouse'], 'href': 'https://www.espn.com/x', 'text': 'Clubhouse'}]}}
    if extra:
        t['statistics'] = [{'name': 'passingYards', 'abbreviation': 'PYDS', 'displayValue': '201'}]
        t['records'] = [{'name': 'overall', 'abbreviation': 'Any', 'summary': '9-5'}]
        t['leaders'] = [{'name': 'passingYards', 'leaders': [{'displayValue': '12/20, 201 YDS',
                                                               'athlete': {'displayName': 'A "Q" B\\back'}}]}]
    return t


def espn_game(gid, date, state, name, away, home, period=0, clock='0:00', down=None):
    comp = {'id': gid, 'date': date, 'attendance': 0,
            'venue': {'fullName': 'Hard Rock Stadium', 'address': {'city': 'Miami Gardens', 'state': 'FL'}},
            'competitors': [home, away], 'notes': [],
            'status': {'clock': 0.0, 'displayClock': clock, 'period': period,
                       'type': {'id': '2', 'name': name, 'state': state, 'completed': state == 'post',
                                'shortDetail': 'whatever'}},
            'broadcasts': [{'market': 'national', 'names': ['CBS']}],
            'odds': [{'details': 'MIA -3.5', 'overUnder': 44.5}]}
    if down:
        comp['situation'] = {'downDistanceText': down + ' at NYJ 30', 'shortDownDistanceText': down,
                             'possession': '15'}
    return {'id': gid, 'uid': 's:20~l:28~e:' + gid, 'date': date, 'name': 'x at y', 'shortName': 'X @ Y',
            'season': {'year': 2026, 'type': 2}, 'week': {'number': 16},
            'competitions': [comp], 'links': [{'href': 'https://www.espn.com/nfl/game'}],
            'status': {'clock': 0.0, 'displayClock': clock, 'period': period,
                       'type': {'id': '2', 'name': name, 'state': state, 'completed': state == 'post',
                                'description': 'In Progress', 'detail': 'long words', 'shortDetail': 'x'}}}


nfl_day = {'leagues': [{'id': '28', 'name': 'National Football League', 'abbreviation': 'NFL',
                        'calendar': [{'label': 'Regular Season', 'entries': [{'label': 'Week 1'}]}]}],
           'season': {'type': 2, 'year': 2026}, 'week': {'number': 16},
           'events': [
               espn_game('1', '2027-04-10T17:00Z', 'in', 'STATUS_IN_PROGRESS',
                         espn_team('NYJ', 'Jets', 'New York Jets', 'New York', 'Jets', 'away', '10'),
                         espn_team('MIA', 'Dolphins', 'Miami Dolphins', 'Miami', 'Dolphins', 'home', '17'),
                         3, '5:12', '3rd & 7'),
               espn_game('2', '2027-04-10T17:00Z', 'post', 'STATUS_FINAL',
                         espn_team('BUF', 'Bills', 'Buffalo Bills', 'Buffalo', 'Bills', 'away', '27'),
                         espn_team('NE', 'Patriots', 'New England Patriots', 'New England', 'Patriots', 'home', '24'),
                         5),
               espn_game('3', '2027-04-11T00:20Z', 'pre', 'STATUS_SCHEDULED',
                         espn_team('CAR', 'Panthers', 'Carolina Panthers', 'Carolina', 'Panthers', 'away', '0'),
                         espn_team('TB', 'Buccaneers', 'Tampa Bay Buccaneers', 'Tampa Bay', 'Buccaneers', 'home', '0')),
               espn_game('4', '2027-04-10T20:25Z', 'in', 'STATUS_HALFTIME',
                         espn_team('KC', 'Chiefs', 'Kansas City Chiefs', 'Kansas City', 'Chiefs', 'away', '14'),
                         espn_team('LV', 'Raiders', 'Las Vegas Raiders', 'Las Vegas', 'Raiders', 'home', '3'), 2),
               espn_game('5', '2027-04-13T00:15Z', 'pre', 'STATUS_SCHEDULED',
                         espn_team('MIA', 'Dolphins', 'Miami Dolphins', 'Miami', 'Dolphins', 'away', '0'),
                         espn_team('GB', 'Packers', 'Green Bay Packers', 'Green Bay', 'Packers', 'home', '0')),
               espn_game('6', '2027-04-12T17:00Z', 'pre', 'STATUS_SCHEDULED',
                         espn_team('JAX', 'Jaguars', 'Jacksonville Jaguars', 'Jacksonville', 'Jaguars', 'away', '0'),
                         espn_team('HOU', 'Texans', 'Houston Texans', 'Houston', 'Texans', 'home', '0'))]}
nfl_raw = json.dumps(nfl_day, indent=1).encode()
for size in (1, 5, 64, 1024, len(nfl_raw)):
    rd = logic.GameReader()
    for k in range(0, len(nfl_raw), size):
        rd.feed(nfl_raw[k:k + size])
    first = rd.games[0] if rd.games else {}
    check(rd.seen == 6 and len(rd.games) == 6 and first.get('state') == 'in' and first.get('period') == '3' and
          first.get('displayClock') == '5:12' and first.get('down') == '3rd & 7' and
          first.get('date') == '2027-04-10T17:00Z' and
          sorted(t.get('abbreviation') for t in first['teams']) == ['MIA', 'NYJ'] and
          [t.get('score') for t in first['teams']] == ['17', '10'] and
          all(set(t) >= {'homeAway', 'score', 'abbreviation', 'shortDisplayName', 'displayName'} for t in first['teams'])
          and rd.games[1].get('name') == 'STATUS_FINAL',
          'the ESPN reader picks out each game\'s state, clock, teams and scores, in pieces of %d' % size)
rd = logic.GameReader(lambda g: any(logic.team_wanted(['Dolphins'], t) for t in g['teams']))
rd.feed(nfl_raw)
check(rd.seen == 6 and len(rd.games) == 2, 'reading only the owner\'s teams keeps just their games in memory')
check(logic.team_wanted(['Dolphins'], {'displayName': 'Miami Dolphins', 'name': 'Dolphins'}) and
      logic.team_wanted(['MIA'], {'displayName': 'Miami Dolphins', 'abbreviation': 'MIA'}) and
      logic.team_wanted(['Florida Panthers'], {'displayName': 'Florida Panthers'}) and
      not logic.team_wanted(['Florida Panthers'], {'displayName': 'Carolina Panthers', 'name': 'Panthers'}) and
      logic.team_wanted(['panthers'], {'displayName': 'Carolina Panthers', 'name': 'Panthers'}) and
      not logic.team_wanted(['Miami'], {'displayName': 'Miami (OH) RedHawks', 'location': 'Miami (OH)'}) and
      logic.team_wanted(['Florida State'], {'displayName': 'Florida State Seminoles', 'location': 'Florida State'}),
      'a typed team matches by any name it goes by, or by every word typed')
ny = 'America/New_York'
today = logic.local_day(first_pitch, ny)
games = rd.games
rd = logic.GameReader()
rd.feed(nfl_raw)
now_rows, ahead = logic.sport_rows(rd.games, 'nfl', ny, ['Dolphins', 'Jaguars'], 'all', today)
check([r[:6] for r in now_rows] == [('Jets', 10, 'Dolphins', 17, 'Q3 5:12', True),
                                     ('Bills', 27, 'Patriots', 24, 'F/OT', False),
                                     ('Chiefs', 14, 'Raiders', 3, 'Half', True),
                                     ('Panthers', None, 'Buccaneers', None, '8:20PM', False)] and
      now_rows[0][6:] == ('NFL', True, '3rd & 7') and now_rows[1][7] is False,
      'a sport\'s games today: the quarter and clock, halftime, final in overtime, and the start time')
check([r[:5] for r in ahead] == [('Jaguars', None, 'Texans', None, 'Mon 1:00PM')],
      'a typed team with no game today shows its next one, with the day; one playing today does not')
mine_rows, _ = logic.sport_rows(rd.games, 'nfl', ny, ['Dolphins'], 'mine', today)
check([r[0] for r in mine_rows] == ['Jets'], 'my teams only lists just their games')
hockey = dict(nfl_day['events'][0])
check(logic.sport_row(dict(state='in', name='STATUS_IN_PROGRESS', period='2', displayClock='11:04',
                           teams=rd.games[0]['teams']), 'nhl', ny)[4] == 'P2 11:04' and
      logic.sport_row(dict(state='in', name='STATUS_IN_PROGRESS', period='4', displayClock='2:00',
                           teams=rd.games[0]['teams']), 'nhl', ny)[4] == 'OT 2:00' and
      logic.sport_row(dict(state='post', name='STATUS_FINAL', period='5', teams=rd.games[0]['teams']),
                      'nhl', ny)[4] == 'F/OT' and
      logic.sport_row(dict(state='in', name='STATUS_END_PERIOD', period='1', teams=rd.games[0]['teams']),
                      'nhl', ny)[4] == 'End P1' and
      logic.sport_row(dict(state='in', name='STATUS_IN_PROGRESS', period='2', displayClock='8:41',
                           teams=rd.games[0]['teams']), 'cbb', ny)[4] == 'H2 8:41' and
      logic.sport_row(dict(state='pre', name='STATUS_POSTPONED', teams=rd.games[0]['teams']), 'nfl', ny)[4] == 'Ppd'
      and logic.sport_row(dict(teams=[]), 'nfl', ny) is None,
      'hockey periods, overtime, the end of a period, college halves, and a postponed game read right')
check(logic.espn_url('nfl', '2027-04-10', False) ==
      'https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates=20270410' and
      logic.espn_url('cfb', '2027-04-10', True, '2027-04-13').endswith('dates=20270410-20270413&groups=80&limit=300'),
      'each sport\'s scoreboard address, a few days ahead when looking for next games')
# the internet side: one sport asked each time, every ten minutes, faster while a game is on
espn_asks = []


def espn_answer(method, url, data=None, headers=None, timeout=None):
    espn_asks.append(url)
    if 'football/nfl' in url:
        return FakeResponse(200, nfl_raw)
    if 'hockey/nhl' in url:
        return FakeResponse(200, json.dumps({'events': []}).encode())
    return FakeResponse(500, b'')


netmod.http.request = espn_answer
ne = netmod.Net()
ne.utc_at, ne.mono_at = first_pitch - 6 * 3600, netmod.seconds()
picks = {'nfl': 'all', 'nhl': 'mine'}
got = ne.sports(picks, ['Dolphins'], ny)
check(len(espn_asks) == 1 and 'football/nfl' in espn_asks[0] and 'dates=20270410-20270418' in espn_asks[0] and
      got[0][:2] == ('Jets', 10) and 'NFL: 6 games (21 KB in ' in ne.sport_note,
      'the first ask is the first sport turned on, looking ahead for the owner\'s teams\' next games')
got = ne.sports(picks, ['Dolphins'], ny)
check(len(espn_asks) == 2 and 'hockey/nhl' in espn_asks[1], 'the next ask is the next sport')
espn_asks.clear()
ne.sports(picks, ['Dolphins'], ny)
check(not espn_asks, 'and not again straight away')
ne.sport_at['nfl'] -= netmod.SCORES_LIVE
ne.sports(picks, ['Dolphins'], ny)
check(len(espn_asks) == 1 and espn_asks[0].endswith('dates=20270410'),
      'with a game on, its sport is asked every minute, for today only')
check(logic.live_mine(got) == [got[0]] and logic.live_mine([('HFD', 1, 'POR', 0, 'Top 3', True)]) and
      not logic.live_mine([('A', 1, 'B', 0, 'Final', False)]),
      'scoreboard mode holds only a live game of the owner\'s teams (any baseball team counts)')
netmod.http.request = lambda *a, **k: FakeResponse(500, b'')
ne.sport_at['nfl'] -= netmod.SCORES_LIVE
check(ne.sports(picks, ['Dolphins'], ny)[:1] == got[:1] and 'no answer' in ne.sport_note or 'said no' in ne.sport_note,
      'when ESPN does not answer the last scores stay, and the settings page says so')
check(ne.sports({}, [], ny) == [] and not ne.sport_games, 'a sport turned off is dropped')
# baseball: the next game for a team with none today, and the whole league
nxt = {'dates': [{'games': [game(21, 'Preview', 'Scheduled', when='2027-04-12T17:10:00Z')]}]}
rows = logic.score_rows([nxt], {538: 'HFD'}, ny, today)
check(rows == [('HFD', None, 'POR', None, 'Mon 1:10PM', False)],
      'a baseball team with no game today shows its next one, with the day')
rows = logic.score_rows([twice, nxt], {538: 'HFD'}, ny, today)
check([r[4] for r in rows] == ['Final', 'Top 2'], 'and not when it plays today')
check(logic.game_row(dict(game(1, 'Live', 'In Progress', ar=3, hr=5, inning=7, half='Bottom'),
                          linescore={'currentInning': 7, 'inningState': 'Bottom', 'outs': 2}), {538: 'HFD'}, ny)
      == ('HFD', 3, 'POR', 5, 'Bot 7', True, '', True, '2 out'), 'a live baseball game carries its outs for the scoreboard')
# settings page and saving
pg = web.form_page([], {'zip': '32801', 'ssid': 'Home', 'sports': {'nfl': 'mine', 'cfb': 'all'},
                        'sport_teams': ['Dolphins', '<b>'], 'mlb_league': True, 'scoreboard': True})
check('name="mlb_league" value="on" checked' in pg and '<option value="mine" selected>My teams only' in pg and
      '<option value="all" selected>Top games' in pg and 'name="sport_nhl"' in pg and 'name="steam6"' in pg and
      'value="Dolphins"' in pg and 'value="&lt;b&gt;"' in pg and 'name="scoreboard" value="on" checked' in pg and
      'ESPN' in pg, 'the Apps tab has each sport\'s choice, the teams, the whole major league and scoreboard mode')
fields = web.join_lines({'apps_form': '1', 'sport_nfl': 'all', 'sport_nhl': 'mine', 'sport_nba': 'bogus',
                         'steam1': 'Panthers', 'steam2': '', 'steam3': 'Florida State', 'mlb_league': 'on',
                         'scoreboard': 'on'}, 'steam', logic.MOST_SPORT_TEAMS, 'sport_teams')
got_sports = logic.read_sports(fields)
check(got_sports == ({'nfl': 'all', 'nhl': 'mine'}, ['Panthers', 'Florida State'], ''),
      'the sports part of the page reads back, and a made-up choice is ignored')
choice, err = web.read_choice(dict(fields, ssid='Home', password='password1', zip='32801'), lambda z: (28.5, -81.4), {})
check(not err and choice['sports'] == {'nfl': 'all', 'nhl': 'mine'} and choice['sport_teams'] ==
      ['Panthers', 'Florida State'] and choice['mlb_league'] is True and choice['scoreboard'] is True and
      logic.sport_picks(choice) == {'nfl': 'all', 'nhl': 'mine'} and logic.scoreboard_on(choice) and
      logic.mlb_league(choice), 'a save keeps the sports, the teams, the whole league and scoreboard mode')
choice, err = web.read_choice({'ssid': 'Home', 'password': 'password1', 'zip': '32801'}, lambda z: (28.5, -81.4),
                              {'sports': {'nfl': 'all'}, 'scoreboard': True})
check(choice['sports'] == {'nfl': 'all'} and choice['scoreboard'] is True, 'a page with no sports part keeps them')
check(logic.sport_picks({}) == {} and not logic.scoreboard_on({}) and not logic.mlb_league({}),
      'all of it is off until the owner turns it on')
# the screens
FakeI75.pushed.clear()
s.scores(now_rows + ahead)
s.scoreboard(now_rows[0])
s.scoreboard(('HFD', 3, 'Jupiter Hammerheads', 12, 'Bot 7', True, '', True, '2 out'))
check(len(FakeI75.pushed) == 3 and all(frame_amps(f) <= scr.BUDGET_AMPS for f in FakeI75.pushed) and
      not s.g.off, 'the scores screen with other sports and the scoreboard draw inside the budget and the panels')
sb = [c for c in FakeI75.every[-2] if c[0] == 'text']
check(any(c[1] == 'Q3 5:12' for c in sb) and any(c[1] == '17' for c in sb) and any(c[1] == '3rd & 7' for c in sb)
      and any(c[1] == 'NFL' for c in sb), 'the scoreboard shows the score, the quarter and clock, the down and the sport')
check(logic.APPS[[a[0] for a in logic.APPS].index('scores')][1] == 'Game scores', 'the app is called Game scores')
app_src = open(os.path.join(ROOT, 'sky', 'app.py')).read()
check('logic.live_mine(scores) if board_mode' in app_src and 'net.sports(picks, sport_names, net.zone)' in app_src
      and 'screen.scoreboard(game)' in app_src, 'the board asks for the other sports and holds a live game in scoreboard mode')
# the clock's lettering for the temperature and the scores (Dec 18: "the number font looks too jagged, let's use the
# clock font and the F is way too big"; "Same number fonts for sports names and scores")
scr.BRAND_DIR = os.path.join(ROOT, 'brand') + '/'
s.fonts, s.shown = {}, None
_mid = s._font(scr.CLOCK_MID, keep=False)
check(_mid and scr.CLOCK_MID not in s.fonts and all(ch in _mid[1] for ch in 'ABCXYZ0123456789&') and
      all(_mid[2][st + k] in (0, 15) for ch, (w, adv, st) in _mid[1].items() for k in range(w * _mid[0])),
      'the scoreboard lettering has capitals and digits, crisp, and is read without being kept in memory')
check(s.soft_width(_mid, '10') == s.soft_width(_mid, '88'), 'its digits are all one width, so a score does not jiggle')
s.g.off = []
FakeI75.pushed.clear()
s.weather_now({'kind': 'sun', 'temp': 41, 'words': 'Clear', 'high': 44, 'low': 25, 'town': 'Redding Center, CT'})
_calls = FakeI75.every[-1]
_texts = [c[1] for c in _calls if c[0] == 'text']
_big = s._font(scr.CLOCK_BIG)
check('41F' not in _texts and '41' not in _texts and len([c for c in _calls if c[0] == 'rect']) > 100 and
      'Redding Center, CT' in _texts and not s.g.off and frame_amps(FakeI75.pushed[-1]) <= scr.BUDGET_AMPS,
      'the temperature is drawn in the clock\'s big digits, on the panels and inside the budget')
_rects = [c for c in _calls if c[0] == 'rect']
_digits_top = min(c[2] for c in _rects if c[1] >= 36)
_mf = s._font(scr.CLOCK_MID, keep=False)
_x0 = 36 + (scr.WIDTH - 38 - (s.soft_width(_big, '41') + 3 + s.soft_width(_mf, 'F'))) // 2
_f = [c for c in _rects if c[1] >= _x0 + s.soft_width(_big, '41') + 3]
check(_f and max(c[2] + c[4] for c in _f) - min(c[2] for c in _f) <= _big[0] // 2 + 1 and
      min(c[2] for c in _f) <= _digits_top + 2, 'the F is about half as tall as the digits and sits up by their tops')
s.shown = None
s.weather_now({'kind': 'snow', 'temp': -7, 'words': 'Light Snow', 'high': 2, 'low': -11, 'town': 'Redding Center, CT'})
check(any(c[0] == 'rect' and c[3:5] == (7, 3) for c in FakeI75.every[-1]) and not s.g.off,
      'below zero a minus bar goes in front of the digits')
s.shown = None
s.scores(now_rows + ahead)
_texts = [c for c in FakeI75.every[-1] if c[0] == 'text']
check(not _texts and not s.g.off and frame_amps(FakeI75.pushed[-1]) <= scr.BUDGET_AMPS,
      'the game scores list is all in the clock\'s lettering, on the panels, inside the budget')
s.shown = None
s.scoreboard(now_rows[0])
check(not [c for c in FakeI75.every[-1] if c[0] == 'text'] and scr.CLOCK_MID not in s.fonts and not s.g.off and
      frame_amps(FakeI75.pushed[-1]) <= scr.BUDGET_AMPS,
      'scoreboard mode draws names and scores in the clock\'s lettering and lets the big letters go afterwards')
s.shown = None
s.scoreboard(('Buccaneers', 21, 'Falcons', 14, 'Final', False, 'NFL', True, ''))
check(not [c for c in FakeI75.every[-1] if c[0] == 'text'] and not s.g.off,
      'a name too long for the big capitals uses the smaller letters, still on the panels')
s.shown = None
s.scoreboard(('Montréal', 2, 'Senators', 1, 'P3 4:00', True, 'NHL', True, ''))
check(any(c[0] == 'text' and c[1] == 'Montréal' for c in FakeI75.every[-1]) and not s.g.off,
      'a name with a letter the lettering lacks falls back to the panel\'s own font')
scr.BRAND_DIR = real_brand
s.fonts, s.shown = {}, None
check('brand/clock_mid.bin' in json.load(open(os.path.join(ROOT, 'manifest.json')))['files'] or
      'brand/clock_mid.bin' in open(os.path.join(ROOT, 'manifest.json')).read(),
      'the Wi-Fi update list carries the scoreboard lettering')
# speed: a college Saturday, a megabyte of answer, read in 1 KB pieces
import time as _t
big_day = {'events': [espn_game(str(n), '2027-04-10T17:00Z', 'pre', 'STATUS_SCHEDULED',
                                espn_team('AAA', 'Alpha', 'Alpha Aardvarks', 'Alpha', 'Aardvarks', 'away', '0'),
                                espn_team('BBB', 'Beta', 'Beta Bears', 'Beta', 'Bears', 'home', '0'))
                      for n in range(800)]}
big_raw = json.dumps(big_day).encode()
t0 = _t.time()
rd = logic.GameReader(lambda g: False)
for k in range(0, len(big_raw), 1024):
    rd.feed(big_raw[k:k + 1024])
spent = _t.time() - t0
check(rd.seen == 800 and not rd.games and len(rd._carry) < 2048,
      'a %d KB answer is read with at most a piece held at once (%.2f s here)' % (len(big_raw) // 1024, spent))
netmod.http.request = real_answer
# the version people read
parts = logic.RELEASE.split('.')
man = json.load(open(os.path.join(ROOT, 'manifest.json')))
check(len(parts) == 3 and all(p.isdigit() for p in parts) and man.get('release') == logic.RELEASE and
      "screen.waiting('Starting', 'v' + logic.RELEASE)" in app_src and "' Board version: v' + logic.RELEASE" in app_src,
      'the board\'s version reads like 1.2.0, at start, on the settings page and in the update list')

over = [i for i, f in enumerate(FakeI75.every) if frame_amps(f) > scr.BUDGET_AMPS]
check(len(FakeI75.every) > 50 and not over,
      'every one of the %d screens these checks showed stayed inside the power budget (over: %s)'
      % (len(FakeI75.every), over[:5]))
print('errors: %d' % len(errors))
sys.exit(1 if errors else 0)
