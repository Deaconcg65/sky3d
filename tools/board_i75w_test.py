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
r = logic.Rotation(card_seconds=6, weather_seconds=10, clock_seconds=8)
two = [plane('d1'), plane('d2')]
seen = []
t = 0
while t < 60:
    f = r.frame(t, two, True)
    if not seen or seen[-1] != f:
        seen.append(f)
    t += 1
check(seen[:5] == [('flight', 0), ('flight', 1), ('weather', 0), ('clock', 0), ('flight', 0)],
      'turns: each nearby flight, then weather, then the clock')
r2 = logic.Rotation()
check(r2.frame(0, [], False) == ('clock', 0), 'with no flights and no weather the clock shows')
r3 = logic.Rotation(card_seconds=6)
r3.frame(0, two, True)
r3.frame(6, two, True)
check(r3.frame(7, two[:1], True) != ('flight', 1), 'a flight that has gone is skipped at once')
r4 = logic.Rotation(card_seconds=1, weather_seconds=1, clock_seconds=1, credit_seconds=1)
kinds = [r4.frame(t, [], True)[0] for t in range(60)]
check('credit' in kinds, 'the flight data credit shows every tenth round')

# ---------- time ----------
check(logic.http_date('Sun, 22 Nov 2026 15:04:05 GMT') == 1795359845, 'reads the Date a web server sends')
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
check(logic.clock_lines(1795359845, ny) == ('10:04 AM', 'Sun Nov 22'), 'clock: 10:04 AM, Sun Nov 22')
check(logic.local_hour(1795359845, 'America/Chicago') == 9, 'local hour for night dimming')

# ---------- weather ----------
obs = {'properties': {'temperature': {'value': 22.2, 'unitCode': 'wmoUnit:degC'}, 'textDescription': 'Partly Cloudy'}}
period = {'name': 'This Afternoon', 'temperature': 81, 'shortForecast': 'Sunny'}
check(logic.weather_lines(obs, period) == ('Now 72F Partly Cloudy', 'Today 81F Sunny'), 'weather lines')
check(logic.weather_lines({'properties': {'temperature': {'value': None}}}, None) == ('', ''),
      'weather with no reading shows nothing')
check(logic.weather_lines(None, {'name': 'Tuesday Night', 'temperature': 60, 'shortForecast': 'Rain\x07'})[1] ==
      'Tuesday 60F Rain', 'odd characters are dropped from the forecast')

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
pg = web.form_page(['<script>alert(1)</script>', 'Home'], '32801', '', 'Oops & more')
check('<script>alert' not in pg and '&lt;script&gt;' in pg and 'Oops &amp; more' in pg,
      'network names and errors cannot add to the page')


def ask(raw, networks=('Home',), old=None):
    a, b = socket.socketpair()
    out = {}

    def serve():
        out['choice'] = web.handle(b, list(networks), old or {}, lookup)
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
check(html.startswith('HTTP/1.1 200') and 'Set up your flight board' in html and choice is None,
      'any address shows the setup form')
body = b'pick=Home&ssid=&password=longenough&zip=32801&antenna='
html, choice = ask(b'POST /save HTTP/1.1\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: %d\r\n\r\n'
                   % len(body) + body)
check('Saved' in html and choice and choice['zip'] == '32801', 'posting the form saves the settings')
body = b'pick=Home&password=longenough&zip=12345'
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
check(web.read_request(Feed(b'GET /a HTTP/1.1\r\n\r\n')) == ('GET', '/a', b''), 'a short request is read')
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
dal = dict(plane(flight='DAL1234', t='B738'), alt=12500, speed=251, miles=2.34, climb=1200)
lines, bottom, climb = logic.card(dal, 'MCO>ATL', 0)
check(lines == ['DL1234', 'Delta', '737-800'] and bottom == 'MCO > ATL' and climb == 0,
      'the airline page: flight number, airline, aircraft, and the route along the bottom')
lines, bottom, climb = logic.card(dal, '', 1)
check(lines == ['12,500 ft', '251 kt', '2.3 mi away'] and bottom == 'Route not known' and climb == 1,
      'the flight page: height with a climbing mark, speed, distance; no route is said plainly, never guessed')
down = dict(dal, climb=-800)
check(logic.card(down, '', 1)[2] == -1 and logic.card(dict(dal, climb=100), '', 1)[2] == 0 and
      logic.card(dict(dal, climb=None), '', 1)[2] == 0, 'descending, level and unknown climbs')
gen = dict(plane(flight='N172SP', t='C172'), reg='N172SP')
check(logic.card(gen, '', 0)[0] == ['N172SP', 'Private', 'Cessna 172'], 'a private plane says Private')
check(logic.card(dict(gen, type=''), '', 0)[0] == ['N172SP', 'Private'], 'an unknown type leaves its line out')
check(logic.card(dict(dal, alt=None), '', 1)[0][0] == 'Height not known', 'no height is said plainly')
check(logic.badge_of(dal) == ('DL', 0xc8102e, 'logos/dal.bin'), 'an airline badge: its code, colour and logo file')
check(logic.badge_of(gen) == ('C172', logic.PLAIN, ''), 'anything else shows its type and no logo')
check(logic.type_name('B77W') == '777-300ER' and logic.type_name('ZZZZ') == 'ZZZZ', 'aircraft type names')
check(logic.miles_text(dict(dal, miles=12.6)) == '13 mi away', 'far flights in whole miles')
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

    def get_bounds(self):
        return 128, 64


class FakeI75:
    PANEL_GENERIC, PANEL_FM6126A = 0, 1
    DISPLAY_INTERSTATE75_128X64 = 'd128x64'
    pushed = []

    COLOR_ORDER_RGB, COLOR_ORDER_RBG, COLOR_ORDER_GRB, COLOR_ORDER_GBR, COLOR_ORDER_BRG, COLOR_ORDER_BGR = range(6)
    made = []

    def __init__(self, display, panel_type=0, stb_invert=False, color_order=0):
        self.display = FakeGraphics()
        self.held = set()
        FakeI75.made.append((panel_type, color_order))

    def update(self, g=None):
        FakeI75.pushed.append(list(self.display.calls))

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
check(not updater.safe_path('panel.txt') or 'panel.txt' not in json.load(open(os.path.join(ROOT, 'manifest.json')))['files'],
      'panel.txt is never in the update list')
s = scr.Screen()
s.flight(logic.badge_of(dal), *logic.card(dal, 'MCO>ATL', 0)[:2], 0, logic.colour_of(dal))
texts = [c[1] for c in s.g.calls if c[0] == 'text']
check('DL' in texts and 'DL1234' in texts and 'MCO > ATL' in texts, 'a flight card draws the badge, lines and route')
check(not s.g.off, 'nothing on the flight card runs off the panels')
check(any(c[0] == 'text' and c[1] == 'DL1234' and c[2] >= scr.LEFT for c in s.g.calls) and
      all(c[2] < scr.LEFT for c in s.g.calls if c[0] == 'text' and c[1] == 'DL'),
      'the badge sits in the left third and the flight in the right two thirds')
n = len(FakeI75.pushed)
s.flight(logic.badge_of(dal), *logic.card(dal, 'MCO>ATL', 0)[:2], 0, logic.colour_of(dal))
check(len(FakeI75.pushed) == n, 'the same card is not drawn again')
s.flight(logic.badge_of(dal), *logic.card(dal, '', 1)[:2], 1, logic.colour_of(dal), True)
check(any(c[0] == 'tri' for c in s.g.calls) and not s.g.off, 'the flight page draws the climb mark and the flash')
s.flight(('C172', logic.PLAIN, ''), ['A very long callsign line', 'Something long as well', 'And a third one'],
         'KORL > KMCO > KTPA > KJAX > KATL', 0)
check(not s.g.off, 'long lines are made smaller or cut so they stay on the panels')
pens = [c[1] for c in s.g.calls if c[0] == 'pen']
check(max(max((p >> 16) & 255, (p >> 8) & 255, p & 255) for p in pens) <= int(255 * scr.BRIGHT),
      'no light is brighter than the cap')
s.night(True)
s.page('Now 72F Partly Cloudy', ['Today 81F Sunny and', 'warm'])
pens = [c[1] for c in s.g.calls if c[0] == 'pen']
check(max(max((p >> 16) & 255, (p >> 8) & 255, p & 255) for p in pens) <= int(255 * scr.NIGHT) and not s.g.off,
      'late at night everything is dimmer')
s.clock('10:04 AM', 'Sun Nov 22')
check(not s.g.off, 'the clock fits the panels')
# power: one 5 volt 4 amp supply runs the controller and both panels, so no screen may ask more than it gives
check(scr.worst_amps(1.0) <= scr.SUPPLY_AMPS - 0.25,
      'every light white at the cap stays a quarter amp inside the supply (%.2f of %.1f amps)'
      % (scr.worst_amps(1.0), scr.SUPPLY_AMPS))
check(scr.BRIGHT <= scr.MAX_LEVEL and scr.NIGHT <= scr.MAX_LEVEL, 'day and night brightness are under the power cap')
s.level = 1.0    # even if something set full brightness, the cap holds
s.page('WHITE', ['WHITE'])
s.flight(('ZZ', 0xffffff, ''), ['WHITE'], 'WHITE', 0, 0xffffff)
pens = [c[1] for c in s.g.calls if c[0] == 'pen']
check(max(max((p >> 16) & 255, (p >> 8) & 255, p & 255) for p in pens) <= int(255 * scr.MAX_LEVEL),
      'no light goes past the power cap even at full brightness')
s.level = scr.BRIGHT
s.shown = None
_pt = open(os.path.join(ROOT, '..', 'i75w_tests', 'sky_panel_test.py')).read()
_pt_bright = float(re.search(r'^BRIGHT = ([0-9.]+)', _pt, re.M).group(1))
check(_pt_bright == scr.MAX_LEVEL and re.search(r'^ALL_WHITE = BRIGHT\b', _pt, re.M) is not None
      and 'level = min(level, BRIGHT)' in _pt,
      "the panel test uses the board's power cap, all-white screen included")
with tempfile.TemporaryDirectory() as drive:
    os.makedirs(os.path.join(drive, 'logos'))
    with open(os.path.join(drive, 'logos', 'dal.bin'), 'wb') as f:
        f.write(bytes([200, 0, 0]) * (40 * 40))
    real_open = open
    scr.open = lambda p, *a, **k: real_open(os.path.join(drive, p.lstrip('/')), *a, **k)
    s.night(False)
    s.flight(logic.badge_of(dal), ['DL1234'], 'MCO > ATL', 0, logic.colour_of(dal))
    px = [c for c in s.g.calls if c[0] == 'px']
    check(len(px) == 1600 and all(0 < x <= 40 and 1 < y <= 42 for _, x, y in px),
          'a logo file is drawn 40 by 40 in the left third')
    with open(os.path.join(drive, 'logos', 'dal.bin'), 'wb') as f:
        f.write(b'short')
    s.logo_name = None
    s.flight(logic.badge_of(dal), ['DL1234 '], 'MCO > ATL', 0, logic.colour_of(dal))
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
choice = web.handle(setup.Conn(b), ['Home'], {}, lookup)
b.close()
got = b''
while True:
    chunk = a.recv(4096)
    if not chunk:
        break
    got += chunk
a.close()
check(got.startswith(b'HTTP/1.1 200') and b'Set up your flight board' in got and choice is None,
      'setup mode serves the form through MicroPython-style sockets')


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
check(nt.utc() is not None and logic.clock_lines(nt.utc(), 'America/New_York')[1] == 'Sun Nov 22',
      'the time of day comes from the answer\'s Date')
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
ans = {'_airports': [{'iata': 'MCO', 'location': 'Orlando', 'name': 'Orlando International Airport'},
                     {'iata': 'ATL', 'location': 'Atlanta', 'name': 'Hartsfield-Jackson'}]}
check(logic.route_names(ans) == 'Orlando>Atlanta' and logic.route_text(ans) == 'MCO>ATL',
      'a route gives the towns as well as the airport codes')
check(logic.route_names({'_airports': [{'name': 'Vancouver Intl'}, {'location': 'Seattle'}]}) ==
      'Vancouver Intl>Seattle', 'an airport with no town uses its name')
check(logic.route_names({'_airports': [{'location': 'Orlando'}, {}]}) == '' and
      logic.route_names({'_airports': [{'location': 'A'}, {'location': 'A'}]}) == '' and
      logic.route_names({'plausible': False, '_airports': ans['_airports']}) == '' and
      logic.route_names(None) == '', 'no towns for a route with a gap, a loop, or one the service doubts')
check(logic.route_names({'_airports': [{'location': 'A>B'}, {'location': 'C'}]}) == 'A B>C',
      'a town name cannot add a stop')
check(logic.bottom_text('MCO>ATL', 'Orlando>Atlanta') == 'Orlando > Atlanta', 'the bottom line spells the towns')
check(logic.bottom_text('FLL>ATL', 'Fort Lauderdale>Atlanta') == 'FLL > ATL', 'towns too long for it give codes')
check(logic.bottom_text('', '') == 'Route not known', 'no route is said plainly')
close = dict(plane(miles=2.0), track=45, climb=1800)
check(logic.live_text(close) == 'Flying NE +1,800 fpm', 'the live line: which way it flies and its climb rate')
check(all(logic.live_text(dict(close, track=t, climb=c)).startswith('Flying ' + logic.compass(t) + ' ') and
          len(logic.live_text(dict(close, track=t, climb=c))) <= logic.BOTTOM_WIDTH
          for t in range(0, 360, 15) for c in (-12000, -950, 0, 400, 9999, 15000)),
      'the live line never cuts the direction and always fits')
check(logic.climb_rate_text(dict(close, climb=100)) == 'level' and logic.climb_rate_text(dict(close, climb=-950)) ==
      '-1,000 fpm' and logic.climb_rate_text(dict(close, climb=None)) == '', 'climb rates read plainly')
check(logic.live_text(dict(close, track=None)) == '', 'no live line without a heading')
check(logic.card(close, 'MCO>ATL', 1, 'Orlando>Atlanta')[1].startswith('Flying NE') and
      logic.card(close, 'MCO>ATL', 0, 'Orlando>Atlanta')[1] == 'Orlando > Atlanta',
      'a close flight shows its live line on the flight page and its towns on the airline page')
check(logic.card(dict(close, miles=8.0), 'MCO>ATL', 1, 'Orlando>Atlanta')[1] == 'Orlando > Atlanta',
      'a flight farther out keeps its route on both pages')
check(logic.card(dict(close, track=None), 'MCO>ATL', 1)[1] == 'MCO > ATL', 'no heading: the route stays')
check(logic.compass(logic.bearing(0, 0, 1, 0)) == 'N' and logic.compass(logic.bearing(0, 0, 0, 1)) == 'E' and
      logic.compass(logic.bearing(0, 0, -1, -1)) == 'SW' and logic.compass(None) == '', 'compass directions')
far = dict(plane(miles=412.4), dir='NW')
check(logic.card(far, '', 1)[0][2] == '412 mi NW' and logic.miles_text(dict(far, miles=1234.0)) == '1,234 mi NW',
      'a followed flight far away says how far and which way')
check(logic.miles_text(plane(miles=3.24)) == '3.2 mi away', 'a nearby flight still says how far away')
got = logic.planes_from({'ac': [{'hex': 'a1', 'flight': 'DAL1 ', 'lat': 29.55, 'lon': -81.38, 'track': 270,
                                 'alt_baro': 30000}]}, 28.54, -81.38)
check(got[0]['track'] == 270 and got[0]['dir'] == 'N' and 69 < got[0]['miles'] < 71,
      'each aircraft carries its heading and its direction from the board')
rf = logic.Rotation(card_seconds=1, weather_seconds=1, clock_seconds=1, credit_seconds=1)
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
check(nt.route({'flight': 'DAL1234'}) == 'MCO>ATL' and nt.route_names({'flight': 'DAL1234'}) == 'Orlando>Atlanta',
      'routes are kept with their towns')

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
pg = web.form_page(['Home'], '32801', '', '', '"><script>', True)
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

for m in ('requests', 'network', 'machine', 'interstate75'):
    sys.modules.pop(m, None)

print('errors: %d' % len(errors))
sys.exit(1 if errors else 0)
