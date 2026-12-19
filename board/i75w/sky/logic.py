# The LED board's decisions, kept apart from the hardware so they can be tested on a computer
# (tools/board_i75w_test.py). Everything here runs on MicroPython too: no os.path, no bisect, no dataclasses.
# The rules for updates live in sky/updater.py, which updates never change.
import json
import math

# The board's version as people read it, shown at start and on the settings page (Chris, December 18: "let's go to a
# better versioning system"): major.minor.patch. A new app raises the middle number, a fix the last. 1.0.0 is what
# first went to Florida (shown then as "v4"), 1.1.0 the December 18 fixes. 1.2.0 to 1.3.1 (more sports' scores, new
# lettering for scores, scoreboard mode) needed more memory than the board has and were set aside; 1.4.0 is the lean
# build: 1.1.0 with the weather city drop-downs, a typed spot that moves the ZIP code, the airline's name beside its
# logo, town names for From and To, flight cards that hold their full time and clearer save errors.
# 1.4.1 reads the sky from a station's own report text when the Weather Service leaves its reading empty.
# 1.5.0 turns the birthday into Messages (up to three, with their own days and fireworks) and draws the home
# weather in the clock's smooth lettering.
# 1.5.1 tells the owner's phone (ntfy.sh) when an update is taken back or the board restarts itself.
# 1.5.2 has the fixes from Codex's review: the upward wipe, the overhead flight, the memory restart.
# 1.5.3 keeps an update on trial for its first day: three restarts for memory in that day take it back.
# 1.5.4 finishes a first day that ended while the board was off, and works with an older updater.
# 1.5.5 keeps the flight on the overhead screen in every list, and works with the 1.5.3 updater too.
# 1.5.6 scrolls the weather cities twice as fast, up to three seconds at a time, asking only for flights meanwhile.
# 1.5.7 sends the settings page in pieces, frees the transitions' memory when the page needs it, and says why
# on the phone and in Thonny's Shell when it still cannot be built.
# 1.5.8 turns the slides and wipes off for good, which gives back 64 KB.
# tools/board_manifest.py copies it into manifest.json as "release". (The update list's own "version" is a separate,
# ever-rising signing number that people never see.)
RELEASE = '1.5.8'

OVERHEAD_MILES = 3.0      # a flight this close counts as overhead
OVERHEAD_FEET = 12000     # and only when it is lower than this
OVERHEAD_SECONDS = 20     # an overhead flight stays on the screen at least this long (a setting: 5 to 120)
NEARBY_MILES = 10.0       # the circle of flights the board shows (a setting: 2 to 25 miles)
NEARBY_SHOWN = 5          # how many nearby flights the board keeps and shows, closest first (a setting: 1 to 10)
PLANES_LIMITS = (1, 10)   # the settings page's limits for that number
OBJECT_MOST = 4096        # one aircraft's text in a flight list longer than this is skipped
FOLLOW_MOST = 3           # flights the owner can follow wherever they are, set on the settings page
RANGE_MILES = (2, 25)     # the settings page's limits for the range
OVERHEAD_LIMITS = (5, 120)   # and for how long a flight overhead stays on the screen

# Airline callsign prefixes: (two-letter code, short name, colour). Taken from src/airlines.js, U.S. and nearby
# carriers only, to keep the board small.
AIRLINES = {
    'AAL': ('AA', 'American', 0x2a6ebb), 'DAL': ('DL', 'Delta', 0xc8102e), 'UAL': ('UA', 'United', 0x1b4f9c),
    'JBU': ('B6', 'JetBlue', 0x0a3fa8), 'SWA': ('WN', 'Southwest', 0xf2a900), 'NKS': ('NK', 'Spirit', 0xffe600),
    'FFT': ('F9', 'Frontier', 0x1f8a4c), 'ASA': ('AS', 'Alaska', 0x0b3d5b), 'HAL': ('HA', 'Hawaiian', 0x6a2c91),
    'AAY': ('G4', 'Allegiant', 0xf58220), 'SCX': ('SY', 'Sun Country', 0xf58220), 'MXY': ('MX', 'Breeze', 0x2d6cdf),
    'VXP': ('XP', 'Avelo', 0x5b2d8e), 'RPA': ('YX', 'Republic', 0x8a94a0), 'EDV': ('9E', 'Endeavor', 0xc8102e),
    'ENY': ('MQ', 'Envoy', 0x2a6ebb), 'JIA': ('OH', 'PSA', 0x2a6ebb), 'PDT': ('PT', 'Piedmont', 0x2a6ebb),
    'SKW': ('OO', 'SkyWest', 0x7a8793), 'ASH': ('YV', 'Mesa', 0x7a8793), 'GJS': ('G7', 'GoJet', 0x1b4f9c),
    'UCA': ('C5', 'CommuteAir', 0x1b4f9c), 'QXE': ('QX', 'Horizon', 0x0b3d5b), 'KAP': ('9K', 'Cape Air', 0x1c75bc),
    'FDX': ('FX', 'FedEx', 0x4d148c), 'UPS': ('5X', 'UPS', 0x5a3a1e), 'GTI': ('5Y', 'Atlas', 0x1b3a6b),
    'ABX': ('GB', 'ABX Air', 0x8a94a0), 'ACA': ('AC', 'Air Canada', 0xd22630), 'WJA': ('WS', 'WestJet', 0x00a9a5),
    'POE': ('PD', 'Porter', 0x1d3557), 'TSC': ('TS', 'Air Transat', 0x1a8fd6), 'AMX': ('AM', 'Aeromexico', 0x0b2a5b),
    'VOI': ('Y4', 'Volaris', 0x6a2c91), 'AVA': ('AV', 'Avianca', 0xd22630), 'CMP': ('CM', 'Copa', 0x1b4f9c),
    'BWA': ('BW', 'Caribbean', 0x00a1de), 'BAW': ('BA', 'British', 0x1d3f7a), 'VIR': ('VS', 'Virgin Atl', 0xc8102e),
    'DLH': ('LH', 'Lufthansa', 0x0a1d5c), 'AFR': ('AF', 'Air France', 0x1b3f8f), 'KLM': ('KL', 'KLM', 0x00a1de),
    'EJA': ('', 'NetJets', 0x9a9a9a), 'LXJ': ('', 'Flexjet', 0x9a3f4b), 'SIL': ('3M', 'Silver', 0x8a94a0),
    'AWI': ('ZW', 'Air Wisconsin', 0x2a6ebb), 'WUP': ('', 'Wheels Up', 0x2a5bd7),
    # airlines from farther away that fly over the U.S. East Coast and Florida, so their logos can be named too
    'CPA': ('CX', 'Cathay', 0x006564), 'JAL': ('JL', 'JAL', 0xcc0000), 'ANA': ('NH', 'ANA', 0x13448f),
    'KAL': ('KE', 'Korean Air', 0x00256c), 'SIA': ('SQ', 'Singapore', 0x1d2c5e), 'EVA': ('BR', 'EVA Air', 0x007a53),
    'UAE': ('EK', 'Emirates', 0xd71921), 'QTR': ('QR', 'Qatar', 0x5c0632), 'ETD': ('EY', 'Etihad', 0xbd8b13),
    'THY': ('TK', 'Turkish', 0xc8102e), 'ELY': ('LY', 'El Al', 0x1b3f8f), 'AIC': ('AI', 'Air India', 0xd71921),
    'IBE': ('IB', 'Iberia', 0xd7192d), 'EIN': ('EI', 'Aer Lingus', 0x00805c), 'SWR': ('LX', 'Swiss', 0xe2001a),
    'EDW': ('WK', 'Edelweiss', 0xc8102e), 'AUA': ('OS', 'Austrian', 0xd81e05), 'SAS': ('SK', 'SAS', 0x1b2f6e),
    'FIN': ('AY', 'Finnair', 0x0b1560), 'TAP': ('TP', 'TAP', 0x00a14b), 'ITY': ('AZ', 'ITA', 0x0b3d91),
    'BEL': ('SN', 'Brussels', 0x0b1f4d), 'ICE': ('FI', 'Icelandair', 0x003a7d), 'CFG': ('DE', 'Condor', 0xfdb913),
    'LAN': ('LA', 'LATAM', 0x1b0088), 'QFA': ('QF', 'Qantas', 0xe0001b), 'ANZ': ('NZ', 'Air NZ', 0x00a9e0),
    'ARG': ('AR', 'Aerolineas', 0x1c75bc), 'GLO': ('G3', 'GOL', 0xf58220), 'AZU': ('AD', 'Azul', 0x1b4f9c),
}
PLAIN = 0xb0b0b0   # aircraft with no airline
# Regional airlines that fly only for one big airline show that airline's logo, colour and brand. Republic and
# SkyWest fly for several, and the flight data does not say which, so they keep their own.
PARENTS = {'EDV': 'DAL', 'ENY': 'AAL', 'JIA': 'AAL', 'PDT': 'AAL', 'AWI': 'AAL', 'ASH': 'UAL', 'GJS': 'UAL',
           'UCA': 'UAL', 'QXE': 'ASA'}
BRANDS = {'DAL': 'Delta Connection', 'AAL': 'American Eagle', 'UAL': 'United Express', 'ASA': 'Alaska Airlines'}
US_MILITARY = (0xADF7C8, 0xAFFFFF)   # the block of aircraft addresses the U.S. gives its military
HELICOPTERS = ('B06', 'B407', 'B412', 'B429', 'B505', 'EC20', 'EC30', 'EC35', 'EC45', 'EC55', 'EC75', 'AS50',
               'AS55', 'AS65', 'A109', 'A119', 'A139', 'A169', 'AW09', 'S76', 'S92', 'R22', 'R44', 'R66', 'H60',
               'UH1', 'MD52', 'MD60', 'H500', 'BK17')
BUSINESS_JETS = ('C25', 'C50', 'C51', 'C52', 'C55', 'C56', 'C65', 'C68', 'C70', 'C75', 'CL30', 'CL35', 'CL60',
                 'GL5T', 'GL6T', 'GL7T', 'GLEX', 'GLF', 'G150', 'G280', 'E50P', 'E55P', 'E545', 'E550', 'LJ',
                 'H25', 'FA', 'F2TH', 'F900', 'PC24', 'HDJT', 'PRM1', 'SF50', 'EA50', 'BE40', 'ASTR', 'GALX')

# The airline's full name where the short one above is not it, for the line that names the airline.
FULL_NAMES = {
    'AAL': 'American Airlines', 'DAL': 'Delta Air Lines', 'UAL': 'United Airlines', 'JBU': 'JetBlue Airways',
    'SWA': 'Southwest Airlines', 'NKS': 'Spirit Airlines', 'FFT': 'Frontier Airlines', 'ASA': 'Alaska Airlines',
    'HAL': 'Hawaiian Airlines', 'AAY': 'Allegiant Air', 'MXY': 'Breeze Airways', 'VXP': 'Avelo Airlines',
    'RPA': 'Republic Airways', 'EDV': 'Endeavor Air', 'ENY': 'Envoy Air', 'JIA': 'PSA Airlines',
    'PDT': 'Piedmont Airlines', 'ASH': 'Mesa Airlines', 'QXE': 'Horizon Air', 'BAW': 'British Airways',
    'VIR': 'Virgin Atlantic', 'CPA': 'Cathay Pacific', 'JAL': 'Japan Airlines', 'THY': 'Turkish Airlines',
    'QTR': 'Qatar Airways', 'SIA': 'Singapore Airlines', 'ANZ': 'Air New Zealand', 'EIN': 'Aer Lingus',
    'SWR': 'Swiss', 'EDW': 'Edelweiss Air', 'AUA': 'Austrian Airlines', 'TAP': 'TAP Air Portugal',
    'BEL': 'Brussels Airlines', 'ARG': 'Aerolineas Argentinas', 'CMP': 'Copa Airlines', 'BWA': 'Caribbean Airlines',
    'KAL': 'Korean Air', 'EVA': 'EVA Air', 'ELY': 'El Al', 'FDX': 'FedEx', 'GTI': 'Atlas Air',
}



def miles_between(lat1, lon1, lat2, lon2):
    """Great-circle distance in statute miles."""
    r = math.radians
    a = math.sin(r(lat2 - lat1) / 2) ** 2 + math.cos(r(lat1)) * math.cos(r(lat2)) * math.sin(r(lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * math.asin(min(1.0, math.sqrt(a)))


def bearing(lat1, lon1, lat2, lon2):
    """The direction from the first place to the second, in degrees clockwise from north."""
    r = math.radians
    y = math.sin(r(lon2 - lon1)) * math.cos(r(lat2))
    x = math.cos(r(lat1)) * math.sin(r(lat2)) - math.sin(r(lat1)) * math.cos(r(lat2)) * math.cos(r(lon2 - lon1))
    return math.degrees(math.atan2(y, x)) % 360


POINTS = ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW')


def compass(degrees):
    """N, NE, E and so on for a direction in degrees, or '' when it is not known."""
    if degrees is None:
        return ''
    return POINTS[int((degrees % 360) / 45 + 0.5) % 8]


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) and v == v and abs(v) < 1e7:
        return v
    return None


def _text(v, most):
    if not isinstance(v, str):
        return ''
    out = ''.join(c for c in v if 32 < ord(c) < 127)
    return out[:most]


STALE_SECONDS = 60   # an aircraft whose last position is older than this is not shown


def planes_from(data, lat, lon):
    """The aircraft in one answer from a network or an antenna, closest first. Networks list them under "ac", an
    antenna under "aircraft". Aircraft with no position, or a position older than a minute, are left out. Text is
    limited to plain characters."""
    if not isinstance(data, dict):
        return []
    rows = data.get('ac')
    if not isinstance(rows, list):
        rows = data.get('aircraft')
    if not isinstance(rows, list):
        return []
    out = []
    for a in rows:
        p = plane_from(a, lat, lon)
        if p is not None:
            out.append(p)
    out.sort(key=lambda p: p['miles'])
    return out


def plane_from(a, lat, lon):
    """One aircraft from a network's or an antenna's list, or None when it has no position, its position is older
    than a minute, or it has no address. Text is limited to plain characters."""
    if not isinstance(a, dict):
        return None
    la, lo = _num(a.get('lat')), _num(a.get('lon'))
    if la is None or lo is None or abs(la) > 90 or abs(lo) > 180:
        return None
    age = _num(a.get('seen_pos'))
    if age is not None and age > STALE_SECONDS:
        return None   # its position is old: it has likely gone, and must not hold the overhead screen
    alt = a.get('alt_baro')
    ground = alt == 'ground'
    alt = _num(alt)
    if alt is None:
        alt = _num(a.get('alt_geom'))
    hexid = _text(a.get('hex'), 8).lower()
    if not hexid:
        return None
    return {
        'hex': hexid, 'flight': _text(a.get('flight'), 8).upper(), 'type': _text(a.get('t'), 4).upper(),
        'reg': _text(a.get('r'), 8).upper(), 'alt': None if ground else alt, 'ground': ground,
        'speed': _num(a.get('gs')), 'climb': _num(a.get('baro_rate')), 'lat': la, 'lon': lo,
        'track': _num(a.get('track')), 'miles': miles_between(lat, lon, la, lo),
        'dir': compass(bearing(lat, lon, la, lo)),
        'cat': _text(a.get('category'), 2).upper(), 'mil': _military(hexid, a.get('dbFlags')),
    }


class NearestReader:
    """Reads a flight list as it arrives, a piece at a time (feed), and keeps only the nearest few aircraft in the
    air within miles (planes). The whole list, which near a big airport can hold 100 or more aircraft and well over
    100 KB, is never held at once: each aircraft's text is read on its own, turned into a plane, and dropped unless
    it is one of the nearest. The list is the "ac" array of a network's answer or the "aircraft" array of an
    antenna's."""

    NAMES = (b'ac', b'aircraft')

    def __init__(self, lat, lon, miles, most, hold=None):
        self.lat, self.lon = lat, lon
        self.hold, self.held = hold, None    # the flight on the overhead screen now, kept wherever it is in the list
        self.miles = max(miles, OVERHEAD_MILES)     # an overhead flight counts even with a range under 3 miles
        self.most = most
        self.kept = []          # nearest first, at most `most`
        self.over = None        # the nearest flight overhead, kept even when `most` nearer flights fly high above it
        self.rows = 0           # aircraft read
        self._depth = 0
        self._key = None        # the last name read in the answer's outer object
        self._in_list = False
        self._carry = b''       # text from the last piece still being read
        self._start = -1        # where the aircraft being read starts in the carried text, or -1
        self._resume = 0        # where reading goes on in the carried text

    def feed(self, chunk):
        buf = self._carry + chunk if self._carry else chunk
        n, i, start = len(buf), self._resume, self._start
        cut = -1                # where an unfinished string starts, at the end of this piece
        while i < n:
            c = buf[i]
            if c == 34:                             # a string: jump to its closing quote
                j = i + 1
                while True:
                    j = buf.find(b'"', j)
                    if j < 0:
                        break
                    k, slashes = j - 1, 0
                    while buf[k] == 92:
                        slashes += 1
                        k -= 1
                    if not slashes % 2:
                        break
                    j += 1
                if j < 0:
                    cut = i
                    break
                if self._depth == 1:
                    self._key = buf[i + 1:j]
                i = j + 1
                continue
            if c == 123 or c == 91:                 # { or [
                self._depth += 1
                if self._depth == 2 and c == 91 and self._key in self.NAMES:
                    self._in_list = True
                elif self._depth == 3 and c == 123 and self._in_list:
                    start = i
            elif c == 125 or c == 93:               # } or ]
                if self._depth == 3 and c == 125 and start >= 0:
                    self._row(buf[start:i + 1])
                    start = -1
                elif self._depth == 2 and c == 93:
                    self._in_list = False
                self._depth -= 1
                if self._depth < 0:
                    raise ValueError('not a flight list')
            elif c == 44 and self._depth == 1:      # , between names in the outer object
                self._key = None
            i += 1
        if start >= 0 and n - start > OBJECT_MOST:
            start = -1                              # one aircraft far too long: skip it, keep reading
        keep = start if start >= 0 else (cut if cut >= 0 else n)
        self._carry = buf[keep:]
        if len(self._carry) > OBJECT_MOST:
            raise ValueError('flight list text too long')
        self._resume = (cut if cut >= 0 else n) - keep
        self._start = 0 if start >= 0 else -1

    def _row(self, text):
        if len(text) > OBJECT_MOST:
            return
        try:
            a = json.loads(text)
        except ValueError:
            return
        self.rows += 1
        p = plane_from(a, self.lat, self.lon)
        if p is None or not airborne(p) or p['miles'] > self.miles:
            return
        if is_overhead(p) and (self.over is None or p['miles'] < self.over['miles']):
            self.over = p
        if p['hex'] == self.hold:
            self.held = p
        kept = self.kept
        if len(kept) >= self.most and p['miles'] >= kept[-1]['miles']:
            return
        at = len(kept)
        while at and kept[at - 1]['miles'] > p['miles']:
            at -= 1
        kept.insert(at, p)
        del kept[self.most:]

    def planes(self):
        """The nearest flights, closest first, then the nearest flight overhead if it is not among them (Codex,
        Dec 19: with one flight to show, a high flight nearer the board hid a low one overhead)."""
        out = self.kept
        for o in (self.over, self.held):
            if o is not None and not any(p['hex'] == o['hex'] for p in out):
                out = out + [o]
        return out


def _military(hexid, flags):
    """'us' for an aircraft of the U.S. military (its address is in the military block, or the network's database
    marks it military and its address is American), 'other' for another country's military, '' otherwise."""
    try:
        n = int(hexid, 16)
    except ValueError:
        n = -1
    marked = isinstance(flags, int) and not isinstance(flags, bool) and flags & 1
    if US_MILITARY[0] <= n <= US_MILITARY[1] or (marked and 0xA00000 <= n <= 0xAFFFFF):
        return 'us'
    return 'other' if marked else ''


def airborne(p):
    return not p['ground'] and p['alt'] is not None


def is_overhead(p, miles=OVERHEAD_MILES):
    return airborne(p) and p['miles'] <= miles and p['alt'] < OVERHEAD_FEET


def nearby(planes, miles=NEARBY_MILES, most=NEARBY_SHOWN):
    """The flights the flights app shows: airborne, inside the owner's range, the nearest `most`, closest first."""
    return [p for p in planes if airborne(p) and p['miles'] <= miles][:most]


def setting_number(text, limits, default):
    """A whole number typed on the settings page, kept inside limits (low, high). Returns (number, ok): the default
    and False for anything that is not a whole number in range; an empty box gives the default and True."""
    t = (text or '').strip() if isinstance(text, str) else ''
    if not t:
        return default, True
    if not t.isdigit() or len(t) > 4:
        return default, False
    n = int(t)
    if not limits[0] <= n <= limits[1]:
        return default, False
    return n, True


def search_radius(miles):
    """The radius in nautical miles to ask the flight networks for, to cover a range in statute miles."""
    return max(1, int(miles / 1.1508 + 0.999))


class Overhead:
    """Which flight, if any, has taken over the screen. A flight overhead takes over whatever is showing and keeps the
    screen until it has left (farther than 3 miles, or climbed above 12,000 feet), and for at least the owner's
    overhead time (20 seconds unless set otherwise). While
    it holds the screen it keeps its place even if another flight comes closer, so the screen does not flicker."""

    def __init__(self, seconds=OVERHEAD_SECONDS, miles=OVERHEAD_MILES):
        self.plane = None
        self.since = 0
        self.seconds, self.miles = seconds, miles

    def update(self, now, planes):
        if self.plane is not None:
            same = None
            for p in planes:
                if p['hex'] == self.plane['hex']:
                    same = p
                    break
            if same is not None and is_overhead(same, self.miles):
                self.plane = same
                return self.plane
            if now - self.since < self.seconds:
                if same is not None:
                    self.plane = same
                return self.plane
            self.plane = None
        for p in planes:
            if is_overhead(p, self.miles):
                self.plane, self.since = p, now
                break
        return self.plane


def flight_name(p):
    """What the first line calls a flight: the airline's flight number (DL1234) for airlines, the callsign or the
    tail number for everything else."""
    cs = p['flight']
    a = AIRLINES.get(cs[:3]) if len(cs) > 3 and cs[3:4].isdigit() else None
    if a and a[0]:
        return a[0] + cs[3:]
    return cs or p['reg'] or p['hex'].upper()


def airline_of(p):
    cs = p['flight']
    if len(cs) > 3 and cs[3:4].isdigit() and not p.get('mil'):
        return AIRLINES.get(cs[:3])
    return None


def brand_prefix(p):
    """The callsign prefix whose logo and colour the flight shows: a regional airline's parent (EDV gives DAL), or
    its own. '' for a flight with no airline."""
    if not airline_of(p):
        return ''
    prefix = p['flight'][:3]
    return PARENTS.get(prefix, prefix)


def kind_of(p):
    """What sort of aircraft: 'airline', 'military', 'helicopter', 'jet' (a business jet) or 'plane' (anything else,
    usually a small private plane). From the airline code, the military flag, the type and the size category."""
    if p.get('mil'):
        return 'military'
    if airline_of(p):
        return 'airline'
    t = p.get('type') or ''
    if p.get('cat') == 'A7' or t in HELICOPTERS:
        return 'helicopter'
    if any(t.startswith(x) for x in BUSINESS_JETS):
        return 'jet'
    if not t and p.get('cat') in ('A2', 'A3'):
        return 'jet'
    return 'plane'


KIND_NAMES = {'military': 'Military', 'helicopter': 'Helicopter', 'jet': 'Private jet', 'plane': 'Private'}
KIND_LOGOS = {'helicopter': 'logos/gen_heli.bin', 'jet': 'logos/gen_jet.bin', 'plane': 'logos/gen_prop.bin'}


def kind_name(p):
    """The second line for an aircraft with no airline: "US Military", "Helicopter", "Private jet" or "Private"."""
    if p.get('mil') == 'us':
        return 'US Military'
    return KIND_NAMES.get(kind_of(p), 'Private')


def colour_of(p):
    b = brand_prefix(p)
    return AIRLINES[b][2] if b else PLAIN


def fit(text, width=21):
    return text if len(text) <= width else text[:width]


def two_columns(left, right, width=21):
    """Left text and right text on one 21-character line, the right text pushed to the end."""
    right = right[:width]
    left = left[:max(0, width - len(right) - 1)]
    return left + ' ' * (width - len(left) - len(right)) + right


def height_text(p):
    if p['alt'] is None:
        return ''
    return thousands(int(round(p['alt'] / 100.0)) * 100) + ' ft'


def thousands(n):
    """12500 as "12,500". MicroPython's format has no thousands separator."""
    s = str(abs(n))
    groups = []
    while len(s) > 3:
        groups.insert(0, s[-3:])
        s = s[:-3]
    groups.insert(0, s)
    return ('-' if n < 0 else '') + ','.join(groups)


def speed_text(p):
    return '' if p['speed'] is None else '%d kt' % int(round(p['speed']))


def flight_lines(p, route, phase):
    """The two lines for one flight. The second line takes turns: the route, then height and speed."""
    top = two_columns(flight_name(p), p['type'])
    facts = two_columns(height_text(p), speed_text(p))
    a = airline_of(p)
    if route:
        second = (route if phase % 2 == 0 else facts)
    elif a and phase % 2 == 0:
        second = a[1]
    else:
        second = facts
    return top, fit(second)


def route_text(answer):
    """The route a route service gave for one flight, as "MCO>ATL", or '' when there is none worth showing."""
    if not isinstance(answer, dict) or answer.get('plausible') in (False, 0):
        return ''
    aps = answer.get('_airports')
    if not isinstance(aps, list) or len(aps) < 2:
        return ''
    codes = []
    for a in aps[:4]:
        if not isinstance(a, dict):
            return ''
        c = _text(a.get('iata'), 3) or _text(a.get('icao'), 4)
        if not c:
            return ''
        codes.append(c.upper())
    if codes[0] == codes[-1]:
        return ''
    return '>'.join(codes)


AIRPORT_WORDS = ('International', 'Intl', 'Airport', 'Regional', 'Rgnl', 'Municipal', 'Muni', 'County', 'Field',
                 'Fld', 'Airfield', 'Airpark', 'Jetport')




def airport_short(name, town=''):
    """An airport's name for the From and To lines: the town it serves when the route service gives one ("White
    Plains", "Vero Beach"), else its own name without words like International, Airport, Municipal or County
    ("Westchester County Airport" becomes "Westchester"). Chris, December 18: "Westchester County" and "Vero Beach
    Muni" ran to the edge of the panel and read awkwardly."""
    town = _text_words(town)
    if ',' in town:
        town = town.split(',')[0].strip()     # "Vero Beach, Florida" keeps the town
    if 2 <= len(town) <= BOTTOM_WIDTH:
        return town
    words = _text_words(name).split()
    kept = [w for w in words if w.strip('.') not in AIRPORT_WORDS]
    n = ' '.join(kept or words)
    if len(n) > BOTTOM_WIDTH and town:
        return town[:BOTTOM_WIDTH]
    return n[:BOTTOM_WIDTH]


def route_list(got):
    """The answers from a route service, by callsign, or None when it did not answer with a list. The service sends
    a list of answers, one for each flight; one that sends the list as a JSON string is read too."""
    if isinstance(got, (str, bytes)):
        try:
            got = json.loads(got)
        except ValueError:
            return None
    if isinstance(got, dict):
        for k in ('planes', 'routes', 'data'):
            if isinstance(got.get(k), list):
                got = got[k]
                break
    if not isinstance(got, list):
        return None
    out = {}
    for x in got:
        if isinstance(x, dict) and isinstance(x.get('callsign'), str):
            out[x['callsign'].strip().upper()] = x
    return out


def route_host(url):
    """A route service's short name for the credit screen: adsb.im, adsb.lol."""
    host = url.split('//', 1)[-1].split('/', 1)[0]
    parts = host.split('.')
    return '.'.join(parts[-2:])


def route_airports(answer):
    """The airports of a route answer, two to four, each {'code', 'name', 'lat', 'lon'} (lat and lon None when the
    service sent no position), or [] when there is no route worth showing."""
    if not route_text(answer) or not 2 <= len(answer['_airports']) <= 4:
        return []
    out = []
    for a in answer['_airports']:
        code = (_text(a.get('iata'), 3) or _text(a.get('icao'), 4)).upper()
        lat, lon = _num(a.get('lat')), _num(a.get('lon'))
        if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            lat = lon = None
        out.append({'code': code, 'name': airport_short(a.get('name'), a.get('location')) or code,
                    'lat': lat, 'lon': lon})
    return out


def leg_for(airports, p):
    """The leg of a route the flight is flying now: {'codes': 'SFO-JFK', 'from': name, 'to': name, 'a': (lat, lon)
    or None, 'b': ...}. With airport positions, the leg it is closest to being on; without, the whole route."""
    if len(airports) < 2:
        return None
    i, j = 0, len(airports) - 1
    if len(airports) > 2 and all(x['lat'] is not None for x in airports) and p.get('lat') is not None:
        best = None
        for k in range(len(airports) - 1):
            x, y = airports[k], airports[k + 1]
            off = (miles_between(x['lat'], x['lon'], p['lat'], p['lon']) +
                   miles_between(p['lat'], p['lon'], y['lat'], y['lon']) -
                   miles_between(x['lat'], x['lon'], y['lat'], y['lon']))
            if best is None or off < best:
                best, i, j = off, k, k + 1
    a, b = airports[i], airports[j]
    return {'codes': a['code'] + '-' + b['code'], 'from': a['name'], 'to': b['name'],
            'a': (a['lat'], a['lon']) if a['lat'] is not None else None,
            'b': (b['lat'], b['lon']) if b['lat'] is not None else None}


def duration_text(hours):
    """ "25 min", "1.5 hr", "4 hr", "11 hr"."""
    m = int(round(hours * 60))
    if m < 55:
        return '%d min' % max(5, int(round(m / 5.0)) * 5)
    if hours < 10:
        half = int(round(hours * 2)) / 2.0
        return ('%d hr' % half) if half == int(half) else ('%.1f hr' % half)
    return '%d hr' % int(round(hours))


def times_lines(p, leg):
    """("Departed ~4 hr ago", "Arriving in ~1.5 hr"), worked out from how far the flight is from the airports it
    left and is going to and its speed now, or None when that cannot be done honestly (no airport positions, no
    speed, or a flight that is not between the two). The ~ says these are estimates: the free networks send no
    schedule or departure times."""
    if not leg or not leg['a'] or not leg['b'] or p.get('lat') is None or not p.get('speed'):
        return None
    if p['speed'] < 80:
        return None
    a, b = leg['a'], leg['b']
    total = miles_between(a[0], a[1], b[0], b[1])
    gone = miles_between(a[0], a[1], p['lat'], p['lon'])
    left = miles_between(p['lat'], p['lon'], b[0], b[1])
    if gone + left > total * 1.25 + 30:
        return None
    mph = p['speed'] * 1.15078
    first = 'Just departed' if gone < 8 else 'Departed ~%s ago' % duration_text(gone / mph)
    second = 'Arriving now' if left < 8 else 'Arriving in ~%s' % duration_text(left / mph)
    return first, second


BOTTOM_WIDTH = 20    # letters that fit on a full-width line in the normal font


def live_text(p):
    """Which way the flight is going and how fast, such as "Flying NE at 251 kt"; just the speed when its heading is
    not known; '' when neither is."""
    speed = p.get('speed')
    if p.get('track') is None:
        return ('Speed %d kt' % int(round(speed))) if speed is not None else ''
    text = 'Flying ' + compass(p['track'])
    if speed is not None:
        text += ' at %d kt' % int(round(speed))
    return text[:BOTTOM_WIDTH]


# ---------- flights the owner follows ----------

def follow_callsign(text):
    """The callsign a followed flight sends, from what the owner typed: an airline flight number (DL1234 or DL 1234
    becomes DAL1234), an airline callsign (DAL1234), or any other callsign or tail number (N12345). '' when the text
    can be none of these."""
    t = ''.join(c for c in (text or '').upper() if c not in ' -')
    if not 2 <= len(t) <= 8 or not all('A' <= c <= 'Z' or '0' <= c <= '9' for c in t):
        return ''
    code, number = t[:2], t[2:]
    if number and number[:1].isdigit() and (number.isdigit() or (number[:-1].isdigit() and number[-1].isalpha())):
        for prefix, a in AIRLINES.items():
            if a[0] == code:
                number = number.lstrip('0') or '0'
                return (prefix + number)[:8]
    return t


def follow_list(text):
    """Up to three callsigns from the setup page's follow box, typed with commas or spaces between them. Returns
    (callsigns, error)."""
    words = (text or '').replace(',', ' ').replace(';', ' ').split()
    # "DL 1234" is one flight: a two-letter airline code followed by its number
    joined = []
    for w in words:
        if joined and w[:1].isdigit() and len(joined[-1]) == 2:
            joined[-1] += w
        else:
            joined.append(w)
    out = []
    for w in joined:
        cs = follow_callsign(w)
        if not cs:
            return [], 'Type flights to follow like DL1234 or AAL100, with commas between them.'
        if cs not in out:
            out.append(cs)
    if len(out) > FOLLOW_MOST:
        return [], 'The board can follow up to three flights.'
    return out, ''


# ---------- the flight card on the 128 by 64 screen ----------
# The left third (42 lights) holds the airline's mark: its logo when the board has a logo file for it, otherwise a
# badge in the airline's colour with its two-letter code. The right two thirds take turns between an airline page
# and a flight page. The route runs along the bottom.

# Short names for common aircraft type codes, for the airline page. Codes not listed show as they are (B738).
TYPES = {
    'A319': 'Airbus A319', 'A320': 'Airbus A320', 'A321': 'Airbus A321', 'A19N': 'Airbus A319neo',
    'A20N': 'Airbus A320neo', 'A21N': 'Airbus A321neo', 'A332': 'Airbus A330-200', 'A333': 'Airbus A330-300',
    'A339': 'Airbus A330-900', 'A359': 'Airbus A350-900', 'A35K': 'Airbus A350-1000', 'A388': 'Airbus A380',
    'BCS1': 'Airbus A220-100', 'BCS3': 'Airbus A220-300', 'B712': 'Boeing 717', 'B737': 'Boeing 737-700',
    'B738': 'Boeing 737-800', 'B739': 'Boeing 737-900', 'B38M': 'Boeing 737 MAX 8', 'B39M': 'Boeing 737 MAX 9',
    'B752': 'Boeing 757-200', 'B753': 'Boeing 757-300', 'B762': 'Boeing 767-200', 'B763': 'Boeing 767-300',
    'B764': 'Boeing 767-400', 'B772': 'Boeing 777-200', 'B77W': 'Boeing 777-300ER', 'B77L': 'Boeing 777-200LR',
    'B744': 'Boeing 747-400', 'B748': 'Boeing 747-8', 'B788': 'Boeing 787-8', 'B789': 'Boeing 787-9',
    'B78X': 'Boeing 787-10', 'MD11': 'MD-11', 'E170': 'Embraer 170', 'E75L': 'Embraer 175', 'E75S': 'Embraer 175',
    'E190': 'Embraer 190', 'E195': 'Embraer 195', 'E290': 'Embraer E190-E2', 'E295': 'Embraer E195-E2',
    'CRJ2': 'CRJ200', 'CRJ7': 'CRJ700', 'CRJ9': 'CRJ900', 'DH8D': 'Dash 8-400', 'AT72': 'ATR 72', 'AT76': 'ATR 72',
    'C172': 'Cessna 172', 'C182': 'Cessna 182', 'SR22': 'Cirrus SR22', 'PA28': 'Piper PA-28', 'PC12': 'Pilatus PC-12',
    'C25C': 'Citation CJ4', 'C56X': 'Citation XLS', 'C68A': 'Citation Latitude', 'C700': 'Citation Longitude',
    'CL35': 'Challenger 350', 'GLF4': 'Gulfstream IV', 'GLF5': 'Gulfstream V', 'GLF6': 'Gulfstream G650',
    'E55P': 'Phenom 300', 'B06': 'Bell 206', 'EC35': 'Airbus H135', 'S76': 'Sikorsky S-76',
}
LOGO_SIZE = 40       # a logo file is a 40 by 40 picture, 3 bytes a light (red, green, blue), row by row


def type_name(code):
    return TYPES.get(code, code)


def badge_of(p):
    """What the left third shows: (text, colour, logo file). An airline gets its two-letter code and a logo file named
    for its callsign prefix (logos/dal.bin; a regional airline gets its parent's); the U.S. military gets the roundel
    (logos/mil.bin); anything else its type code and a picture of a helicopter, business jet or small plane. With no
    file the board draws the code on a block of the colour."""
    b = brand_prefix(p)
    if b:
        a = AIRLINES[b]
        return (a[0] or b, a[2], 'logos/' + b.lower() + '.bin')
    if p.get('mil') == 'us':
        return ('MIL', PLAIN, 'logos/mil.bin')
    return (p['type'] or 'AIR', PLAIN, KIND_LOGOS.get(kind_of(p), ''))


def climb_of(p):
    """1 while climbing, -1 while descending, 0 when level or not known (under 300 feet a minute either way)."""
    c = p.get('climb')
    if c is None or abs(c) < 300:
        return 0
    return 1 if c > 0 else -1


def miles_text(p):
    """How far the flight is and which way from the board: "2.3 mi NW of you", "412 mi NW of you" (a followed
    flight far off), or "2.3 mi away" when the direction is not known."""
    m = p['miles']
    far = ('%.1f' % m) if m < 10 else thousands(int(round(m)))
    d = p.get('dir') or ''
    return ('%s mi %s of you' % (far, d)) if d else ('%s mi away' % far)


def full_name(p):
    """The airline's full name ("American Airlines"), or '' for a plane with no airline. A regional airline that flies
    for one big airline only gives its own name with the brand it flies as: "Endeavor Air for Delta"."""
    a = airline_of(p)
    if not a:
        return ''
    prefix = p['flight'][:3]
    own = FULL_NAMES.get(prefix, a[1])
    if prefix in PARENTS:
        return own + ' for ' + AIRLINES[PARENTS[prefix]][1]
    return own


def brand_name(p):
    """The name a flight's passengers know it by: the brand a one-partner regional airline flies as ("Delta
    Connection" for Endeavor, "American Eagle" for Envoy, PSA and Piedmont), else the airline's own short name.
    Republic and SkyWest fly for several big airlines, and nothing the board can read says which one a flight is
    for, so they keep their own names."""
    a = airline_of(p)
    if not a:
        return ''
    prefix = p['flight'][:3]
    return BRANDS.get(PARENTS[prefix], a[1]) if prefix in PARENTS else a[1]


def card(p, leg, phase):
    """The flight card, laid out like the boards Chris liked: the logo on the left, three lines beside it, and two
    full-width lines under it. The three lines stay put: the flight number, the route's airport codes ("SFO-JFK", or
    the airline when the route is not known), and the aircraft type. The two lines under them take turns, one pair
    each phase: the airports' names; departed and arriving estimates; the height (with the climb mark) and which way
    it flies how fast; the airline's full name and how far and which way it is from the board. A turn with nothing
    to show is skipped. The airports' names come as (label, name) pairs, ("From", "Boston") and ("To", "Washington"),
    so the card says which way the flight goes (Chris, December 18). leg is from leg_for, or None. Returns (lines, (under1, under2), climb): climb is the mark
    for the height, given only on the turn that shows it."""
    a = airline_of(p)
    type_ = type_name(p['type']) if p['type'] else ''
    if a and leg:
        # an airline's name always shows beside its logo (Chris, December 18: a Breeze flight showed the logo and
        # the route but not the name); the aircraft type moves to the turns under the logo
        second, third = leg['codes'], brand_name(p)
    else:
        second = leg['codes'] if leg else (brand_name(p) if a else kind_name(p))
        third, type_ = type_ or (height_text(p) or ''), ''
    lines = [flight_name(p), second, third]
    turns = []
    if leg:
        turns.append(((('From', leg['from']), ('To', leg['to'])), 0))
        t = times_lines(p, leg)
        if t:
            turns.append((t, 0))
    turns.append(((height_text(p) or 'Height not known', live_text(p)), climb_of(p)))
    who = type_ or full_name(p) or kind_name(p)   # the name is on the third line already when the type is here
    turns.append(((who, miles_text(p)), 0))
    under, climb = turns[phase % len(turns)]
    return lines, under, climb


# ---------- the apps, taking turns ----------

IDLE = ('weather', 'forecast', 'cities', 'scores', 'clock')   # the screens for when no flight is showing, in turn

# The waiting screen: Chris's SkyPuppy3D puppy with the white ball going round its collar (sky/screen.py waiting).
# The collar is an ellipse in the 40 by 40 puppy picture (brand/puppy.bin), round (19.9, 24.7), 14.7 lights to each
# side and 3.7 up and down; the ball takes WAIT_STEPS steps to go round, starting at the right and coming forward.
WAIT_STEPS = 12
COLLAR = (19.9, 24.7, 14.7, 3.7)


def ball_spot(step):
    """(x, y, behind) for the collar's ball at this step: where it is in the puppy picture, and whether it is round
    the back of the collar, where the face and ears hide it."""
    a = 2 * math.pi * (step % WAIT_STEPS) / WAIT_STEPS
    cx, cy, rx, ry = COLLAR
    return int(round(cx + rx * math.cos(a))), int(round(cy + ry * math.sin(a))), math.sin(a) < -0.01


CARD_LIMITS = (5, 30)      # the settings page's limits for how long each flight card shows, in seconds
SCREEN_LIMITS = (5, 60)    # and for each of the other apps' screens


def face_spans(data, size, face=(246, 241, 231)):
    """For each row of the puppy picture (raw red-green-blue, size by size), the first and last light of its face
    colour, or None. Round the back of the collar the ball hides anywhere in that span, so it goes behind his whole
    head, nose and mouth included, and comes out the other side."""
    spans = []
    for y in range(size):
        lo = hi = None
        for x in range(size):
            i = (y * size + x) * 3
            if (data[i], data[i + 1], data[i + 2]) == face:
                if lo is None:
                    lo = x
                hi = x
        spans.append(None if lo is None else (lo, hi))
    return spans


MIN_SCREEN = 4   # seconds any screen stays up before a flight that turns up takes the board


class Rotation:
    """The apps take turns on the screen: the flights the owner follows that are in the air, nearby flights (one card
    each, closest first), then the weather now, the next few days, weather around the country, and the clock. An app
    with nothing to show is skipped. (The credit for the data is on the settings page, not the board: Chris, December
    18, found the board's credit screen too hard to read.)"""

    def __init__(self, card_seconds=12, screen_seconds=8, credit_seconds=4):
        self.card_seconds, self.screen_seconds, self.credit_seconds = card_seconds, screen_seconds, credit_seconds
        self.queue, self.until, self.current, self.rounds = [], 0, None, 0
        self.planned = 0            # how many flights the round now going was planned with
        self.city_count = 0         # how many weather cities have answered: more than three scroll (city_seconds)
        self.score_count = 0        # how many games the scores screen lists: more than three scroll too
        self.holiday_at = -HOLIDAY_EVERY   # when the holiday scene last played
        self.allowed = None         # the screens the owner's apps allow (allowed_kinds); None for all
        self.plane = None           # the flight the card now showing is for, held by itself (see frame)
        self.started = 0            # when the screen now showing went up

    def extend(self, seconds):
        """Keep the screen now showing up longer: the weather cities' scroll, whose clock stops while the board waits
        on the internet, gets back the seconds it stood still, so the last cities still go by (Codex, Dec 19)."""
        self.until += seconds

    def _plan(self, flights, followed=0, now=0, holiday=False, santa=False):
        q = [('follow', i, self.card_seconds) for i in range(followed)]
        q += [('flight', i, self.card_seconds) for i in range(len(flights))]
        self.planned = followed + len(flights)
        if holiday and now - self.holiday_at >= HOLIDAY_EVERY:
            q.append(('holiday', 0, HOLIDAY_SECONDS))
            if santa:
                q.append(('santa', 0, SANTA_SECONDS))   # on Christmas Eve, Santa's own flight card after the scene
        for kind in IDLE:
            if kind in ('cities', 'scores'):
                secs = city_seconds(self.city_count if kind == 'cities' else self.score_count, self.screen_seconds)
            else:
                secs = self.screen_seconds
            q.append((kind, 0, secs))
        self.rounds += 1
        return q

    def frame(self, now, flights, have=(), followed=0):
        """What to show now: ('follow', index) for a flight the owner follows, ('flight', index), ('weather', 0),
        ('forecast', 0), ('cities', 0) or ('clock', 0). have is which of weather, forecast and
        cities have something to show (True means the weather alone); the clock always does. followed is the list of
        followed flights in the air (or just how many). Each round starts with the followed flights that are in the air.
        A flight card keeps its own flight (self.plane) for its whole time, even when the nearby list changes order or
        that flight drops out of range on the next refresh: before v1.3.1 the card went by its place in the list, so a
        plane leaving the list cut the card short or swapped it for another one in a blink (Chris, December 18, a
        NetJets card). No screen gives way to a flight that turns up in under MIN_SCREEN seconds."""
        follows = followed if isinstance(followed, (list, tuple)) else None
        if follows is not None:
            followed = len(follows)
        if have is True:
            have = ('weather',)
        elif not have:
            have = ()
        if (not self.planned and (flights or followed) and
                (self.current is None or (self.current[0] in IDLE and now - self.started >= MIN_SCREEN))):
            # flights come first (Chris, December 18): a flight that turns up mid-round doesn't wait behind the
            # weather and the clock, the round starts again with it now
            self.queue, self.current, self.until = [], None, 0
        if self.current is not None and now < self.until:
            kind, i = self.current
            if (self.allowed is None or kind in self.allowed or kind == 'clock') and \
                    (kind not in ('flight', 'follow') or self.plane is not None):
                return self.current
        plans = 0
        while True:
            if not self.queue:
                plans += 1
                if plans > 2:            # nothing the owner's apps allow has anything to show: the clock
                    self.current, self.until, self.started = ('clock', 0), now + self.screen_seconds, now
                    self.plane = None
                    return self.current
                self.queue = self._plan(flights, followed, now, 'holiday' in have, 'santa' in have)
            kind, i, secs = self.queue.pop(0)
            if self.allowed is not None and kind not in self.allowed:
                continue
            if kind == 'flight' and i >= len(flights):
                continue
            if kind == 'follow' and i >= followed:
                continue
            if kind in ('weather', 'forecast', 'cities', 'scores', 'holiday', 'santa') and kind not in have:
                continue
            if kind == 'holiday':
                self.holiday_at = now
            self.plane = flights[i] if kind == 'flight' else (follows[i] if kind == 'follow' and follows else None)
            self.current, self.until, self.started = (kind, i), now + secs, now
            return self.current

    def plane_now(self, planes):
        """The flight the card now showing is for, with the latest that the feed says of it; the last seen when the
        feed has dropped it, so its card still runs its full time."""
        if self.plane is None:
            return None
        for p in planes:
            if p['hex'] == self.plane['hex']:
                self.plane = p
                break
        return self.plane

    def restart(self):
        """After a flight overhead has gone, the turns start again from the top."""
        self.queue, self.current, self.until, self.plane = [], None, 0, None


# ---------- time ----------

MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
DAYS = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')


def days_from_civil(y, m, d):
    """Days since 1970-01-01 for a date (Howard Hinnant's method)."""
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def civil_from_days(z):
    z += 719468
    era = (z if z >= 0 else z - 146096) // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + (3 if mp < 10 else -9)
    return y + (m <= 2), m, d


def http_date(text):
    """Seconds since 1970 (UTC) from a web server's Date header, such as "Sun, 22 Nov 2026 15:04:05 GMT"."""
    try:
        parts = text.replace(',', ' ').split()
        d, mon, y, hms = int(parts[1]), MONTHS.index(parts[2][:1].upper() + parts[2][1:3].lower()) + 1, int(parts[3]), parts[4].split(':')
        if not (1 <= d <= 31 and 2020 <= y <= 2200):
            return None
        return days_from_civil(y, mon, d) * 86400 + int(hms[0]) * 3600 + int(hms[1]) * 60 + int(hms[2])
    except (ValueError, IndexError, AttributeError):
        return None


# Standard offset from UTC in hours for the U.S. time zone names the Weather Service gives, and whether the zone
# keeps daylight saving time. Zones under America/Indiana, America/Kentucky and America/North_Dakota go by their
# prefix.
ZONES = {
    'America/New_York': (-5, True), 'America/Detroit': (-5, True), 'America/Indiana': (-5, True),
    'America/Kentucky': (-5, True), 'America/Chicago': (-6, True), 'America/Menominee': (-6, True),
    'America/North_Dakota': (-6, True), 'America/Indiana/Knox': (-6, True), 'America/Indiana/Tell_City': (-6, True),
    'America/Denver': (-7, True), 'America/Boise': (-7, True), 'America/Phoenix': (-7, False),
    'America/Los_Angeles': (-8, True), 'America/Anchorage': (-9, True), 'America/Juneau': (-9, True),
    'America/Sitka': (-9, True), 'America/Nome': (-9, True), 'America/Yakutat': (-9, True),
    'America/Metlakatla': (-9, True), 'America/Adak': (-10, True), 'Pacific/Honolulu': (-10, False),
    'America/Puerto_Rico': (-4, False), 'America/St_Thomas': (-4, False), 'Pacific/Guam': (10, False),
    'Pacific/Pago_Pago': (-11, False),
}


def zone_rule(name):
    if name in ZONES:
        return ZONES[name]
    parts = (name or '').split('/')
    if len(parts) > 2 and '/'.join(parts[:2]) in ZONES:
        return ZONES['/'.join(parts[:2])]
    return (-5, True)   # Eastern, for a name not in the list


def nth_sunday(y, m, n):
    """Day of the month of the nth Sunday."""
    first = days_from_civil(y, m, 1)
    weekday = (first + 3) % 7          # 1970-01-01 was a Thursday; 0 is Monday
    first_sunday = 1 + (6 - weekday) % 7
    return first_sunday + 7 * (n - 1)


def utc_offset(utc, zone):
    """Seconds to add to UTC for local time. U.S. daylight time runs from 2 AM local on the second Sunday in March
    to 2 AM local on the first Sunday in November."""
    hours, dst = zone_rule(zone)
    base = hours * 3600
    if not dst:
        return base
    y = civil_from_days(utc // 86400)[0]
    start = days_from_civil(y, 3, nth_sunday(y, 3, 2)) * 86400 + 2 * 3600 - base
    end = days_from_civil(y, 11, nth_sunday(y, 11, 1)) * 86400 + 2 * 3600 - (base + 3600)
    return base + 3600 if start <= utc < end else base


FULL_DAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
FULL_MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
               'November', 'December')


def clock_lines(utc, zone):
    """The clock app's two lines: "7:42 PM" and "Sunday, November 22"."""
    t = utc + utc_offset(utc, zone)
    days = t // 86400
    y, m, d = civil_from_days(days)
    secs = t % 86400
    h, mi = secs // 3600, (secs % 3600) // 60
    ampm = 'AM' if h < 12 else 'PM'
    h12 = h % 12 or 12
    weekday = FULL_DAYS[(days + 3) % 7]
    return '%d:%02d %s' % (h12, mi, ampm), '%s, %s %d' % (weekday, FULL_MONTHS[m - 1], d)


# ---------- holidays ----------

# The holiday scenes (Chris, December 8): on a holiday the board shows a short animated scene now and then, between
# the other screens. Christmas is the first; the others come in later updates. (month, first day, last day, scene).
HOLIDAYS = (
    (12, 24, 25, 'christmas'),
    (1, 1, 1, 'newyear'),
    (2, 14, 14, 'valentine'),
    (3, 17, 17, 'stpatrick'),
    (7, 4, 4, 'july4'),
    (10, 31, 31, 'halloween'),
)
# Hanukkah moves with the Hebrew calendar: the evening the first candle is lit each year, from hebcal.com (checked
# December 8, 2026). The scene shows that day and the seven after it, one more candle each day.
HANUKKAH = {2026: (12, 4), 2027: (12, 24), 2028: (12, 12), 2029: (12, 1), 2030: (12, 20), 2031: (12, 9),
            2032: (11, 27), 2033: (12, 16), 2034: (12, 6), 2035: (12, 25), 2036: (12, 13)}
HOLIDAY_SECONDS = 12     # how long a scene plays
HOLIDAY_EVERY = 15 * 60  # and how often, at most: four times an hour


def easter(y):
    """Easter Sunday (month, day) in year y, by the usual Gregorian reckoning (the anonymous algorithm)."""
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    return (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1


def thanksgiving(y):
    """Thanksgiving: the fourth Thursday in November, as (11, day)."""
    weekday = (days_from_civil(y, 11, 1) + 3) % 7      # 0 is Monday
    return 11, 1 + (3 - weekday) % 7 + 21


def hanukkah_night(utc, zone):
    """Which night of Hanukkah it is where the board is (1 to 8), or 0 when it is not Hanukkah or the year is past
    the table."""
    if utc is None:
        return 0
    today = (utc + utc_offset(utc, zone)) // 86400
    y = civil_from_days(today)[0]
    for year in (y, y - 1):
        first = HANUKKAH.get(year)
        if first:
            n = today - days_from_civil(year, first[0], first[1])
            if 0 <= n < 8:
                return n + 1
    return 0


def holidays_today(utc, zone, msgs=None):
    """Every holiday scene for today where the board is, in order: usually none or one. msgs are the owner's
    messages (logic.messages), whose scene comes first on a day one of them shows."""
    if utc is None:
        return []
    y, m, d = civil_from_days((utc + utc_offset(utc, zone)) // 86400)
    out = ['message'] if messages_today(msgs, utc, zone) else []
    out += [scene for hm, first, last, scene in HOLIDAYS if m == hm and first <= d <= last]
    if (m, d) == easter(y):
        out.append('easter')
    if (m, d) == thanksgiving(y):
        out.append('thanksgiving')
    if hanukkah_night(utc, zone):
        out.append('hanukkah')
    return out


def holiday_of(utc, zone, msgs=None):
    """The scene for today where the board is ('christmas'), or '' on an ordinary day. When two holidays fall on the
    same day (Hanukkah and Christmas, some years) they take turns, a scene each quarter hour."""
    scenes = holidays_today(utc, zone, msgs)
    if not scenes:
        return ''
    return scenes[(utc // HOLIDAY_EVERY) % len(scenes)]


def holiday_info(scene, utc, zone, msgs=None):
    """What a scene needs besides the time: the new year for New Year's, the night for Hanukkah, for the Fourth
    of July whether it is dark yet (the fireworks get going after dark), and for messages the ones on today."""
    if scene == 'message':
        return messages_today(msgs, utc, zone)
    if scene == 'newyear':
        return local_year(utc, zone)
    if scene == 'hanukkah':
        return hanukkah_night(utc, zone)
    if scene == 'july4':
        return 1 if utc is not None and not 6 <= local_hour(utc, zone) < 20 else 0
    return 0


def holidays_on(c):
    """Whether the holiday scenes show: on unless the owner turned that app off."""
    return 'holidays' not in apps_off(c)


# Phone alerts (Chris, December 19: "Safety Net: if that happens, it has to let me know"). The board tells the
# owner's phone through ntfy.sh, a free push service: the owner picks a hard-to-guess topic, subscribes to it in the
# ntfy app, and types it on the settings page. Nothing else about the owner goes on the board or to the service.
ALERT_URL = 'https://ntfy.sh/'
TAKEN_BACK = '/update.taken_back'     # left by startup.py when it put the earlier version back
RESTARTS = '/restart.note'            # how many times the board restarted itself, and the day it last told the phone


def read_topic(text):
    """The alerts topic typed on the settings page: ('', '') for none, (topic, '') or (None, error)."""
    t = (text or '').strip()
    if not t:
        return '', ''
    if not 8 <= len(t) <= 64 or any(not (c.isalpha() or c.isdigit() or c in '-_') or ord(c) > 126 for c in t):
        return None, ('The alerts topic should be 8 to 64 letters, digits, - or _, with no spaces, exactly as in the '
                      'ntfy app.')
    return t, ''


def alert_topic(c):
    t = (c if isinstance(c, dict) else {}).get('alert_topic')
    return t if isinstance(t, str) and read_topic(t)[0] else ''


def restart_note(text):
    """(restarts since the phone was last told, the day it was last told) from the restart note's text."""
    try:
        n, day = (text or '').split()[:2]
        return int(n), int(day)
    except ValueError:
        return 0, 0


def restarts_due(n, last, utc):
    """How many restarts to tell the phone about now: all of them, once a day, when the date is known; else 0."""
    return n if n and utc is not None and utc // 86400 != last else 0


def alert_words(where, taken_back=None, restarts=0, tested=True):
    """The alerts to send now, each (title, words): the update taken back as (refused release, release now), the
    restarts the board made itself, and on a new topic a first message to show alerts work."""
    out = []
    name = 'SkyPuppy3D' + (' (' + where + ')' if where else '')
    if taken_back is not None:
        bad, now, why = (tuple(taken_back) + ('start',))[:3]
        what = ('had to restart itself three times in its first day' if why == 'day' else
                'did not start right three times')
        out.append((name + ': update taken back', 'An update%s %s, so the board went back to %s by itself. It is '
                    'running normally and will not take that update again.' %
                    ((' to v' + bad) if bad else '', what, ('v' + now) if now else 'the version before')))
    if restarts:
        out.append((name + ': restarted itself', 'The board ran short of memory and restarted itself %d time%s since '
                    'the last alert. It is running again; no action needed unless this keeps happening.' %
                    (restarts, '' if restarts == 1 else 's')))
    if not tested:
        out.append((name + ': alerts are on', 'This board will tell you here if an update is taken back or it has '
                    'to restart itself.'))
    return out


# Messages (Chris, December 19: "changed Birthday to Message... it can be Happy Birthday or Welcome or anything and it
# cycles through... with a start date and end date"), in place of the birthday of December 18. Up to MOST_MESSAGES,
# each shown in the holiday scenes' turn from its first day to its last where the board is, every year or once.
# Saved as 'messages': [{'text', 'from': [year, month, day], 'to': [...], 'yearly', 'fireworks'}] (year 0 when it
# repeats). The board starts with his son's birthday, the first message, until the owner saves others.
MOST_MESSAGES = 3
MESSAGE_LETTERS = 40        # letters in a message: three lines on the board at most
MESSAGE_TURN = 4000         # thousandths of a second each message shows when more than one is on
MESSAGE_CELEBRATE = 20      # seconds a message with fireworks takes the screen just after midnight on its first day
DEFAULT_MESSAGES = [{'text': 'Happy Birthday Kevin', 'from': [0, 9, 20], 'to': [0, 9, 20], 'yearly': True,
                     'fireworks': True}]
MONTH_DAYS = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def _leap(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def message_plain(text, most=MESSAGE_LETTERS):
    """A message cleaned to what the board's lettering can draw (letters, digits and , . : - ! '), its spaces
    tidied, and cut to most letters."""
    text = text if isinstance(text, str) else ''
    return ' '.join(''.join(c for c in text if c.isalpha() or c.isdigit() or c in " ,.:-!'").split())[:most]


def _day_ok(v):
    if not (isinstance(v, list) and len(v) == 3 and all(isinstance(n, int) and not isinstance(n, bool) for n in v)):
        return False
    y, m, d = v
    return 1 <= m <= 12 and 1 <= d <= MONTH_DAYS[m - 1] and (y == 0 or 1900 <= y <= 2100)


def messages(c):
    """The owner's messages from saved settings, each checked. Settings from before December 19 keep their
    birthday as a message; with nothing saved, the son's birthday."""
    c = c if isinstance(c, dict) else {}
    saved = c.get('messages')
    if not isinstance(saved, list):
        if 'birthday' not in c:
            return [dict(m) for m in DEFAULT_MESSAGES]
        b = c.get('birthday')
        if not _day_ok(b):
            return []
        name = message_plain(c.get('birthday_name'), 12)
        day = [0, b[1], b[2]]
        return [{'text': 'Happy Birthday' + (' ' + name if name else ''), 'from': day, 'to': list(day),
                 'yearly': True, 'fireworks': True}]
    out = []
    for m in saved[:MOST_MESSAGES]:
        if isinstance(m, dict) and message_plain(m.get('text')) and _day_ok(m.get('from')) and _day_ok(m.get('to')):
            out.append({'text': message_plain(m['text']), 'from': list(m['from']), 'to': list(m['to']),
                        'yearly': bool(m.get('yearly')), 'fireworks': bool(m.get('fireworks'))})
    return out


def _on_day(msg, y, m, d):
    """Whether a message shows on the day y, m, d."""
    f, t = msg['from'], msg['to']
    if msg['yearly']:
        a, b, now = (f[1], f[2]), (t[1], t[2]), (m, d)
        if (a, b) == ((2, 29), (2, 29)) and not _leap(y):
            a = b = (2, 28)                     # a February 29 message shows on the 28th in other years
        return a <= now <= b if a <= b else (now >= a or now <= b)    # 12/30 to 1/2 runs over the new year
    today = days_from_civil(y, m, d)
    return days_from_civil(*f) <= today <= days_from_civil(*t)


def messages_today(msgs, utc, zone):
    """The messages that show today where the board is, in the owner's order."""
    if not msgs or utc is None:
        return []
    y, m, d = civil_from_days((utc + utc_offset(utc, zone)) // 86400)
    return [x for x in msgs if _on_day(x, y, m, d)]


def message_takeover(msgs, utc, zone):
    """Seconds since midnight for the first MESSAGE_CELEBRATE seconds of a day that a message with fireworks
    starts (the birthday's midnight moment), otherwise None."""
    if not msgs or utc is None:
        return None
    local = utc + utc_offset(utc, zone)
    secs = local % 86400
    if secs >= MESSAGE_CELEBRATE:
        return None
    y, m, d = civil_from_days(local // 86400)
    yesterday = civil_from_days(local // 86400 - 1)
    for x in msgs:
        if x['fireworks'] and _on_day(x, y, m, d) and not _on_day(x, *yesterday):
            return secs
    return None


def message_now(shown, ms):
    """(text, fireworks) of the message to show ms thousandths of a second into the scene: each in turn."""
    if not shown:
        return '', False
    x = shown[(ms // MESSAGE_TURN) % len(shown)]
    return x['text'], x['fireworks']


def read_date(text, what='the date'):
    """A date typed on the settings page: 9/20/2026, 9/20/26, 9/20 or 2026-09-20.
    Returns ([year, month, day], '') with year 0 when it was left out, ([], '') for none, or (None, error)."""
    text = (text or '').strip()
    if not text:
        return [], ''
    bad = (None, 'Type %s as a date, like 9/20 or 9/20/2027.' % what)
    try:
        if '-' in text:
            parts = [int(p) for p in text.split('-')]
            if len(parts) != 3:
                return bad
            y, m, d = parts
        else:
            parts = [int(p) for p in text.split('/')]
            if len(parts) not in (2, 3):
                return bad
            m, d = parts[0], parts[1]
            y = parts[2] if len(parts) == 3 else 0
            if 0 < y < 100:
                y += 2000
    except ValueError:
        return bad
    if not _day_ok([y, m, d]) or ((m, d) == (2, 29) and y and not _leap(y)):
        return bad
    return [y, m, d], ''


def read_messages(fields):
    """The messages from the settings page's boxes (msg1, msg1_from, msg1_to, msg1_yearly, msg1_fw, and so on).
    Returns (list, '') or (None, error). A message with no words is left out; one with words needs a first day."""
    out = []
    for i in range(1, MOST_MESSAGES + 1):
        k = 'msg%d' % i
        text = message_plain(fields.get(k))
        if not text:
            continue
        yearly = fields.get(k + '_yearly') == 'on'
        first, err = read_date(fields.get(k + '_from'), 'the first day of message %d' % i)
        if err:
            return None, err
        if not first:
            return None, 'Message %d needs a first day, like 12/24.' % i
        last, err = read_date(fields.get(k + '_to'), 'the last day of message %d' % i)
        if err:
            return None, err
        last = last or list(first)
        if yearly:
            first, last = [0] + first[1:], [0] + last[1:]
        else:
            if not first[0]:
                return None, 'Message %d: type the year too, like 12/24/2026, or tick Every year.' % i
            if not last[0]:
                last[0] = first[0] + (1 if (last[1], last[2]) < (first[1], first[2]) else 0)
            if days_from_civil(*last) < days_from_civil(*first):
                return None, 'Message %d: the last day comes before the first.' % i
        out.append({'text': text, 'from': first, 'to': last, 'yearly': yearly, 'fireworks': fields.get(k + '_fw') == 'on'})
    return out, ''


def date_text(v):
    """A saved day as the settings page shows it: 9/20, or 12/24/2026 with its year."""
    return ('%d/%d/%d' % (v[1], v[2], v[0])) if v[0] else ('%d/%d' % (v[1], v[2]))


# Santa (Chris, December 8: "Needs Santa"): his sleigh and reindeer fly over the tree in the Christmas scene, and
# on Christmas Eve evening, after the scene, Santa's own flight card, laid out like any flight's.
SLEIGH_SPEED = 28     # lights a second, right to left across the top of the scene
SLEIGH_GAP = 60       # lights of empty sky before it comes round again: once every eight seconds or so
SLEIGH_WIDTH = 56   # the reindeer, the sleigh and its sparkles
SANTA_SECONDS = 10
SANTA_FROM = 18       # Christmas Eve from 6 PM where the board is, until midnight


def sleigh_spot(ms, width=128):
    """Where the sleigh's left edge and top are ms thousandths of a second into the scene: (x, y). It comes in at
    the right, flies left with a gentle rise and fall, and comes round again after a stretch of empty sky."""
    lap = width + SLEIGH_WIDTH + SLEIGH_GAP
    x = width - (ms * SLEIGH_SPEED // 1000) % lap
    y = 2 + int(round(1.5 + 1.5 * math.sin(ms / 700)))
    return x, y


def santa_time(utc, zone):
    """Whether it is Christmas Eve evening where the board is, when Santa's flight card shows."""
    if utc is None:
        return False
    t = utc + utc_offset(utc, zone)
    y, m, d = civil_from_days(t // 86400)
    return m == 12 and d == 24 and (t % 86400) // 3600 >= SANTA_FROM


# New Year's (Chris, December 8): a countdown from ten to midnight, then a champagne pop and confetti, which takes
# the screen whatever else is up; then the New Year scene takes its turns all through January 1. For a little while
# before the countdown the board asks nothing of the internet, so a slow answer cannot hold up the count.
COUNTDOWN = 10        # seconds counted down to midnight
CELEBRATE = 60        # seconds the celebration keeps the screen after midnight
QUIET = 45            # seconds before midnight from which the board asks nothing of the internet
CONFETTI_COLOURS = 6


def new_year_takeover(utc, zone):
    """What New Year's midnight needs right now where the board is: ('quiet', seconds to go) just before the
    countdown, ('count', 10 down to 1) during it, ('party', seconds since midnight) for the celebration after it, or
    None the rest of the year."""
    if utc is None:
        return None
    t = utc + utc_offset(utc, zone)
    y, m, d = civil_from_days(t // 86400)
    secs = t % 86400
    if m == 12 and d == 31:
        left = 86400 - secs
        if left <= COUNTDOWN:
            return ('count', left)
        if left <= QUIET:
            return ('quiet', left)
    elif m == 1 and d == 1 and secs < CELEBRATE:
        return ('party', secs)
    return None


def local_year(utc, zone):
    return civil_from_days((utc + utc_offset(utc, zone)) // 86400)[0] if utc is not None else 0


def confetti(i, ms, width=128, height=64):
    """Where confetti piece i is ms thousandths of a second in: (x, y, colour number, upright). It falls faster than
    snow, swings side to side and flutters, and comes round again from the top; no list of pieces is kept."""
    speed = 14 + (i * 11) % 13
    fall = height + 6
    y = int((i * 29 + ms * speed // 1000) % fall) - 3
    x = int((i * 37 + i * i * 5) % width + 3 * math.sin(ms / 400 + i * 1.7)) % width
    return x, y, i % CONFETTI_COLOURS, (ms // 150 + i) % 2 == 0


SANTA_TURNS = (('North Pole', 'To: your house'), ('Rooftop height', 'Very fast, going west'),
               ('Santa Claus', 'Nearly here: sleep!'))


def santa_card(phase):
    """Santa's flight card, like logic.card: (lines, (under1, under2), climb)."""
    return ['SANTA1', 'NPL-HOME', 'Sleigh, 9 deer'], SANTA_TURNS[phase % len(SANTA_TURNS)], 0


# ---------- the apps ----------

# Each kind of screen belongs to an app the owner can turn on or off on the settings page (Chris, December 8: "Can
# the board cycle through the apps too"). The apps that are on take turns; or the board stays on one of them. A
# flight that comes overhead takes the screen whatever is on. (app, name on the settings page, its screens)
APPS = (
    ('flights', 'Flights nearby', ('follow', 'flight')),
    ('weather', 'Weather here', ('weather',)),
    ('forecast', '5-day forecast here', ('forecast',)),    # Chris, December 18: "cycle through local 5 day weather"
    ('cities', 'Weather cities', ('cities',)),
    ('scores', 'Baseball scores', ('scores',)),
    ('clock', 'Clock', ('clock',)),
    ('holidays', 'Holiday scenes', ('holiday', 'santa')),
)


def apps_off(c):
    """The apps the owner turned off, from saved settings."""
    off = c.get('apps_off') if isinstance(c, dict) else None
    keys = [a[0] for a in APPS]
    return [k for k in off if k in keys] if isinstance(off, list) else []


def stay_app(c):
    """The one app the board stays on, or '' when the apps take turns."""
    v = c.get('stay') if isinstance(c, dict) else ''
    return v if v in [a[0] for a in APPS] else ''


def allowed_kinds(c):
    """The screens that may take turns: the stay app's, or every app's that is on; the clock when that is none."""
    stay = stay_app(c)
    out = set()
    for key, _, kinds in APPS:
        if (key == stay) if stay else key not in apps_off(c):
            out.update(kinds)
    return out or {'clock'}


def read_apps(fields):
    """The apps part of the settings page: (apps turned off, the app to stay on), or None when the page had no apps
    part (an older page), so the saved choice stays."""
    if not fields.get('apps_form'):
        return None
    off = [key for key, _, _ in APPS if fields.get('app_' + key) != 'on']
    stay = fields.get('stay') if fields.get('stay') in [a[0] for a in APPS] else ''
    return off, stay


def snowflake(i, ms, width=128, height=64):
    """Where snowflake i is ms thousandths of a second into a scene: (x, y, bright). Each falls at its own pace with
    a little side to side, and comes round again from the top; no list of flakes is kept."""
    speed = 6 + (i * 7) % 9                      # lights a second
    fall = height + 4
    y = int((i * 23 + ms * speed // 1000) % fall) - 2
    sway = math.sin(ms / 900 + i) * 1.5
    x = int((i * 53 + i * i * 7) % width + sway) % width
    return x, y, i % 3 != 0


def local_hour(utc, zone):
    return ((utc + utc_offset(utc, zone)) % 86400) // 3600


# ---------- weather ----------

def _text_words(v):
    if not isinstance(v, str):
        return ''
    return ' '.join(''.join(c if 31 < ord(c) < 127 else ' ' for c in v).split())[:40]


# The Weather Service's names for what a station sees falling or hanging in the air (presentWeather), in words
SEEN_WORDS = {'fog_mist': 'mist', 'ice_pellets': 'sleet', 'small_hail': 'hail', 'snow_grains': 'snow grains',
              'ice_crystals': 'ice crystals', 'funnel_cloud': 'funnel cloud', 'snow_pellets': 'snow pellets'}
# How much of the sky a station's cloud layers cover (cloudLayers amount), most first, with the words for it
CLOUD_WORDS = (('OVC', 'Cloudy'), ('VV', 'Cloudy'), ('BKN', 'Mostly Cloudy'), ('SCT', 'Partly Cloudy'),
               ('FEW', 'A Few Clouds'), ('SKC', 'Clear'), ('CLR', 'Clear'), ('NCD', 'Clear'), ('NSC', 'Clear'))


def _capitals(text):
    return ' '.join(w[:1].upper() + w[1:] for w in text.split())


def obs_words(props):
    """The sky in words from a station's observation: its own description, or when a station sends that empty (many
    do), words made from what it sees falling (presentWeather) or else from its cloud layers. '' when it says
    nothing the board can use."""
    if not isinstance(props, dict):
        return ''
    words = _text_words(props.get('textDescription'))
    if words:
        return words
    seen = props.get('presentWeather')
    for x in seen if isinstance(seen, list) else ():
        if not isinstance(x, dict) or x.get('inVicinity') or not isinstance(x.get('weather'), str):
            continue
        what = _text_words(SEEN_WORDS.get(x['weather'], x['weather'].replace('_', ' ')))
        how = x.get('modifier')
        if how == 'freezing':
            what = 'freezing ' + what
        elif how == 'showers':
            what = what + ' showers'
        if x.get('intensity') in ('light', 'heavy'):
            what = x['intensity'] + ' ' + what
        if sky_kind(what):
            return _capitals(what)[:40]
    layers = props.get('cloudLayers')
    amounts = [x.get('amount') for x in layers if isinstance(x, dict)] if isinstance(layers, list) else []
    for amount, words in CLOUD_WORDS:
        if amount in amounts:
            return words
    return metar_words(props.get('rawMessage'))


# A METAR's weather groups the board can name (Dec 19: the Weather Service often drops its own reading of a report,
# leaving the description, the picture and the cloud layers empty while the report's own text still has them)
METAR_WEATHER = (('TS', 'Thunderstorm'), ('FZRA', 'Freezing Rain'), ('FZDZ', 'Freezing Drizzle'), ('SN', 'Snow'),
                 ('PL', 'Sleet'), ('GR', 'Hail'), ('GS', 'Hail'), ('SHRA', 'Rain Showers'), ('RA', 'Rain'),
                 ('DZ', 'Drizzle'), ('FG', 'Fog'), ('BR', 'Mist'), ('HZ', 'Haze'), ('FU', 'Smoke'))


def metar_words(raw):
    """The sky in words from a station's own report text (its rawMessage), such as "KLGA 191051Z 32012KT 10SM BKN050
    02/M08 A3012 RMK AO2": what falls first (-RA is Light Rain), else the most cloud ("Mostly Cloudy"). Only the part
    before RMK is read, since remarks can name clouds that are not there. '' when it says nothing the board can use."""
    if not isinstance(raw, str):
        return ''
    words = raw.split(' RMK')[0].split()[2:]
    for w in words:
        if w.startswith('VC') or w.startswith('RE') or len(w) > 9:
            continue
        how = ''
        if w[:1] in '-+':
            how, w = ('Light ' if w[0] == '-' else 'Heavy '), w[1:]
        if not w.isalpha() or not w.isupper():
            continue
        for code, name in METAR_WEATHER:
            if code in w:
                return how + name
    amounts = [w[:3] for w in words if w[:3] in ('FEW', 'SCT', 'BKN', 'OVC') or w[:2] == 'VV']
    amounts += [w for w in words if w in ('CLR', 'SKC', 'NCD', 'NSC', 'CAVOK')]
    for amount, name in CLOUD_WORDS:
        if amount in amounts or (amount == 'VV' and any(a[:2] == 'VV' for a in amounts)):
            return name
    return 'Clear' if 'CAVOK' in amounts else ''


def sky_kind(text, day=True):
    """Which little picture goes with a Weather Service description: sun, moon, partly (sun or moon behind a cloud),
    cloud, rain, storm, snow, fog or wind; '' when the words say nothing the board can draw."""
    t = (text or '').lower() if isinstance(text, str) else ''
    if not t:
        return ''
    if 'thunder' in t or 'storm' in t or 'hail' in t:
        return 'storm'
    if 'snow' in t or 'sleet' in t or 'flurr' in t or 'ice' in t or 'freezing' in t or 'blizzard' in t:
        return 'snow'
    if 'rain' in t or 'shower' in t or 'drizzle' in t:
        return 'rain'
    if 'fog' in t or 'haze' in t or 'mist' in t or 'smoke' in t:
        return 'fog'
    if 'partly' in t or 'mostly sunny' in t or 'mostly clear' in t or 'few clouds' in t or 'scattered' in t:
        return 'partly' if day else 'partlymoon'
    if 'cloud' in t or 'overcast' in t:
        return 'cloud'
    if 'sunny' in t or 'clear' in t or 'fair' in t:
        return 'sun' if day else 'moon'
    if 'wind' in t or 'breez' in t or 'gust' in t or 'squall' in t:
        return 'wind'
    return ''


def _fahrenheit(obs):
    """The temperature in whole degrees F from a Weather Service observation, or None."""
    if not isinstance(obs, dict):
        return None
    p = obs.get('properties') if isinstance(obs.get('properties'), dict) else {}
    t = p.get('temperature') if isinstance(p.get('temperature'), dict) else {}
    c = _num(t.get('value'))
    if c is None or not -60 < c < 60:
        return None
    return int(round(c * 9 / 5 + 32))


def _period_day(period):
    """The day of the week a forecast period starts on, from its startTime ("2026-12-05T06:00:00-05:00"): 'Sat'."""
    st = period.get('startTime') if isinstance(period, dict) else None
    try:
        y, m, d = int(st[0:4]), int(st[5:7]), int(st[8:10])
        return DAYS[(days_from_civil(y, m, d) + 3) % 7]
    except (TypeError, ValueError, IndexError):
        return ''


FORECAST_DAYS = 5    # the days the forecast screen shows, after today


def weather_info(obs, periods, day=True):
    """Everything the three local weather screens show, from the latest observation and the forecast periods:
    {'temp': 72 or None, 'words': 'Partly Cloudy', 'kind': 'partly', 'high': 81 or None, 'low': 62 or None,
    'days': [('Sat', 64, 41, 'rain'), ...] for the next five days}. day says whether it is daytime at the board,
    for the picture of a clear sky now. None when there is nothing to show."""
    temp = _fahrenheit(obs)
    words = ''
    if isinstance(obs, dict):
        words = obs_words(obs.get('properties'))
    periods = [x for x in periods if isinstance(x, dict)][:14] if isinstance(periods, list) else []
    high = low = None
    days = []
    if periods:
        first = periods[0]
        t0 = _num(first.get('temperature'))
        if first.get('isDaytime'):
            high = int(t0) if t0 is not None else None
            if len(periods) > 1 and not periods[1].get('isDaytime'):
                t1 = _num(periods[1].get('temperature'))
                low = int(t1) if t1 is not None else None
        else:
            low = int(t0) if t0 is not None else None
        if not words:
            words = _text_words(first.get('shortForecast'))
        for i, x in enumerate(periods):
            if i == 0 or not x.get('isDaytime') or len(days) >= FORECAST_DAYS:
                continue
            hi = _num(x.get('temperature'))
            lo = None
            if i + 1 < len(periods) and not periods[i + 1].get('isDaytime'):
                lo = _num(periods[i + 1].get('temperature'))
            name = _period_day(x)
            if hi is None or not name:
                continue
            days.append((name, int(hi), int(lo) if lo is not None else None, sky_kind(x.get('shortForecast'), True)))
    if temp is None and high is None and low is None and not days:
        return None
    return {'temp': temp, 'words': words[:21], 'kind': sky_kind(words, day), 'high': high, 'low': low, 'days': days}


def high_low_text(info):
    """ "High 81  Low 62", "Low 45 tonight" after dark, or ''."""
    hi, lo = info.get('high'), info.get('low')
    if hi is not None and lo is not None:
        return 'High %d  Low %d' % (hi, lo)
    if hi is not None:
        return 'High %d' % hi
    if lo is not None:
        return 'Low %d tonight' % lo
    return ''


# Weather around the country: cities the board knows by name, each with its Weather Service station and time zone
# (for whether it is day there). The owner picks which to show, in order, on the settings page, by name or by ZIP code
# for anywhere else, ten at most; without a pick the board shows the first ten. The local weather always comes first, on
# its own screens. Each city's weather is asked in turn. Three cities fit on the screen; more scroll up slowly, once
# round the list, and the screen stays up until they have all gone by.
CITIES = (
    ('New York', 'KLGA', 'America/New_York'), ('Chicago', 'KORD', 'America/Chicago'),
    ('Los Angeles', 'KLAX', 'America/Los_Angeles'), ('Miami', 'KMIA', 'America/New_York'),
    ('Atlanta', 'KATL', 'America/New_York'), ('Dallas', 'KDFW', 'America/Chicago'),
    ('Denver', 'KDEN', 'America/Denver'), ('Seattle', 'KSEA', 'America/Los_Angeles'),
    ('Boston', 'KBOS', 'America/New_York'), ('Phoenix', 'KPHX', 'America/Phoenix'),
    ('Orlando', 'KMCO', 'America/New_York'), ('Las Vegas', 'KLAS', 'America/Los_Angeles'),
    ('Albuquerque', 'KABQ', 'America/Denver'), ('Anchorage', 'PANC', 'America/Anchorage'),
    ('Austin', 'KAUS', 'America/Chicago'), ('Baltimore', 'KBWI', 'America/New_York'),
    ('Bridgeport', 'KBDR', 'America/New_York'), ('Charlotte', 'KCLT', 'America/New_York'),
    ('Cincinnati', 'KCVG', 'America/New_York'), ('Cleveland', 'KCLE', 'America/New_York'),
    ('Columbus', 'KCMH', 'America/New_York'), ('Detroit', 'KDTW', 'America/Detroit'),
    ('Fort Myers', 'KRSW', 'America/New_York'), ('Hartford', 'KBDL', 'America/New_York'),
    ('Honolulu', 'PHNL', 'Pacific/Honolulu'), ('Houston', 'KIAH', 'America/Chicago'),
    ('Indianapolis', 'KIND', 'America/Indiana'), ('Jacksonville', 'KJAX', 'America/New_York'),
    ('Kansas City', 'KMCI', 'America/Chicago'), ('Milwaukee', 'KMKE', 'America/Chicago'),
    ('Minneapolis', 'KMSP', 'America/Chicago'), ('Nashville', 'KBNA', 'America/Chicago'),
    ('New Orleans', 'KMSY', 'America/Chicago'), ('Philadelphia', 'KPHL', 'America/New_York'),
    ('Pittsburgh', 'KPIT', 'America/New_York'), ('Portland', 'KPDX', 'America/Los_Angeles'),
    ('Providence', 'KPVD', 'America/New_York'), ('Raleigh', 'KRDU', 'America/New_York'),
    ('Sacramento', 'KSMF', 'America/Los_Angeles'), ('Salt Lake City', 'KSLC', 'America/Denver'),
    ('San Antonio', 'KSAT', 'America/Chicago'), ('San Diego', 'KSAN', 'America/Los_Angeles'),
    ('San Francisco', 'KSFO', 'America/Los_Angeles'), ('St. Louis', 'KSTL', 'America/Chicago'),
    ('Tampa', 'KTPA', 'America/New_York'), ('Washington DC', 'KDCA', 'America/New_York'),
)
DEFAULT_CITIES = tuple(c[0] for c in CITIES[:10])
MOST_CITIES = 10
CITIES_SHOWN = 3
CITY_ROW = 21        # lights from one city's line to the next
CITY_SPEED = 10      # lights a second the list scrolls up: a city goes by about every two seconds (Dec 19: "slow")
CITY_PAUSE = 3       # seconds the list holds still at the top before it scrolls, and again when it is back


def city_named(name):
    """The CITIES row for a name, in any case, or None."""
    want = ' '.join((name or '').split()).lower().replace('.', '')
    for c in CITIES:
        if c[0].lower().replace('.', '') == want:
            return c
    return None


def read_cities(text, zip_lookup):
    """The weather cities typed on the settings page, in order: names the board knows or five-digit ZIP codes, split
    by commas or new lines. Returns (list, error). Nothing typed means no cities screen."""
    out = []
    parts = []
    for line in (text or '').replace(';', '\n').split('\n'):
        bits = [' '.join(b.split()) for b in line.split(',')]
        if len(bits) == 2 and len(bits[1]) == 2 and bits[1].isalpha():
            parts.append(bits[0])       # one box holding a town and its state, such as Oldsmar, FL or Miami, FL
        else:
            parts += bits
    for part in parts:
        if not part:
            continue
        if len(part) == 5 and part.isdigit():
            if zip_lookup(part) is None:
                return None, 'ZIP code %s is not one the board knows.' % part
            key = part
        else:
            c = city_named(part)
            if c is None:
                return None, ("Weather cities: the board doesn't know %s by name. Type its ZIP code in that box "
                              'instead (any town works by ZIP code), or a big-city name from the list.'
                              % escape_plain(part[:30]))
            key = c[0]
        if key not in out:
            out.append(key)
    if len(out) > MOST_CITIES:
        return None, 'Pick up to %d weather cities.' % MOST_CITIES
    return out, ''


def escape_plain(text):
    return ''.join(c for c in text if c.isalpha() or c.isdigit() or c in ' .-')


def city_list(config):
    """The weather cities to show, from the saved settings or the default twelve."""
    picked = config.get('cities') if isinstance(config, dict) else None
    if not isinstance(picked, list):
        return list(DEFAULT_CITIES)
    return [c for c in picked if isinstance(c, str) and (city_named(c) or (len(c) == 5 and c.isdigit()))][:MOST_CITIES]


def city_places(picked, zip_lookup):
    """What the internet code needs for each weather city, in order: {'key', 'name', 'station', 'zone'}, or for a ZIP
    code {'key', 'name', 'station': None, 'zone', 'lat', 'lon'} (its station is looked up when first asked)."""
    places = []
    for key in picked:
        c = city_named(key)
        if c is not None:
            places.append({'key': c[0], 'name': c[0], 'station': c[1], 'zone': c[2]})
        else:
            spot = zip_lookup(key)
            if spot is not None:
                places.append({'key': key, 'name': key, 'station': None, 'zone': 'America/New_York',
                               'lat': spot[0], 'lon': spot[1]})
    return places


def town_name(rel):
    """The town the Weather Service names nearest a spot, with its state, such as Redding, CT, from a points
    answer's relativeLocation; '' when it names none. Kept short enough for the screen."""
    p = rel.get('properties') if isinstance(rel, dict) else None
    if not isinstance(p, dict) or not isinstance(p.get('city'), str):
        return ''
    city = _text_words(p['city'])[:16]
    state = _text_words(p['state'])[:2] if isinstance(p.get('state'), str) else ''
    return (city + ', ' + state) if city and state else city


class StationIds:
    """The first few weather station ids in a Weather Service stations list, read a piece at a time so the whole
    list (tens of thousands of letters for a gridpoint) is never in memory at once."""

    KEY = b'"stationIdentifier"'

    def __init__(self, most=3):
        self.most, self.ids, self.tail = most, [], b''

    def feed(self, data):
        if len(self.ids) >= self.most:
            return
        buf = self.tail + data
        at = 0
        while len(self.ids) < self.most:
            i = buf.find(self.KEY, at)
            if i < 0:
                break
            q1 = buf.find(b'"', i + len(self.KEY))
            q2 = buf.find(b'"', q1 + 1) if q1 >= 0 else -1
            if q2 < 0:
                at = i
                break                       # the id runs on into the next piece
            sid = ''.join(chr(c) for c in buf[q1 + 1:q2] if chr(c).isalpha() or chr(c).isdigit())[:8]
            if sid and sid not in self.ids:
                self.ids.append(sid)
            at = q2 + 1
        else:
            at = len(buf)
        keep = max(at, len(buf) - 40)
        self.tail = buf[keep:]


def city_words(places, readings, notes):
    """The settings page's line on the weather cities that have not given a reading yet, with why, or ''. notes is
    key: why, from the internet code."""
    waiting = []
    for p in places:
        if p['key'] not in readings:
            why = notes.get(p['key'], 'not asked yet')
            name = p['name'] if p['name'] == p['key'] else '%s (%s)' % (p['name'], p['key'])
            waiting.append('%s: %s' % (name, why))
    if not waiting:
        return ''
    return 'Weather cities with no reading yet: ' + '; '.join(waiting) + '.'


def city_reading(obs, utc, zone):
    """(temperature F, picture, words such as Cloudy) for a city from its station's latest observation, or None."""
    t = _fahrenheit(obs)
    if t is None:
        return None
    words = obs_words(obs['properties'])
    day = True if utc is None else 7 <= local_hour(utc, zone) < 18
    return t, sky_kind(words, day), words[:21]


def city_rows(readings, places=None):
    """Every city that has answered, as (name, temperature, picture, words), in the owner's order (places, or the
    default cities). readings is key: (temperature, picture, words). [] until any city has answered."""
    if places is None:
        places = [{'key': c[0], 'name': c[0]} for c in CITIES if c[0] in DEFAULT_CITIES]
    out = []
    for p in places:
        r = readings.get(p['key'])
        if r:
            out.append((p['name'], r[0], r[1], r[2] if len(r) > 2 else ''))
    return out


def city_scroll(count, ms):
    """How far up the cities list has scrolled, in lights, ms thousandths of a second after the screen came up. Three
    or fewer cities fit and never scroll. More hold still for CITY_PAUSE seconds, then go up CITY_SPEED lights a
    second, the first city following the last, until the list is back at the top, where it stays."""
    if count <= CITIES_SHOWN:
        return 0
    t = ms / 1000 - CITY_PAUSE
    if t <= 0:
        return 0
    return min(int(t * CITY_SPEED), count * CITY_ROW)


def city_seconds(count, screen_seconds):
    """How long the cities screen stays up: the usual time when they fit, or long enough for the list to go round
    once and rest at the top again."""
    if count <= CITIES_SHOWN:
        return screen_seconds
    return 2 * CITY_PAUSE + (count * CITY_ROW + CITY_SPEED - 1) // CITY_SPEED


# ---------- baseball scores ----------

# The scores app (Chris, December 8): live scores for the owner's teams, not game feeds. Minor league teams first;
# the major league is a switch. From MLB's free stats service (statsapi.mlb.com), which needs no key and allows
# individual, non-commercial use. A team is typed by name on the settings page and found once the board is online.
LEVELS = ((1, 'MLB'), (11, 'Triple-A'), (12, 'Double-A'), (13, 'High-A'), (14, 'Single-A'))
MINORS = (11, 12, 13, 14)
MOST_TEAMS = 6


def read_teams(text):
    """The baseball teams typed on the settings page, split by commas or new lines. Returns (list, error)."""
    out = []
    for part in (text or '').replace('\n', ',').replace(';', ',').split(','):
        part = ' '.join(escape_plain(part.replace("'", '')).split())[:40]
        if part and part.lower() not in [t.lower() for t in out]:
            out.append(part)
    if len(out) > MOST_TEAMS:
        return None, 'Pick up to %d baseball teams.' % MOST_TEAMS
    return out, ''


# The teams a board starts with (Chris, December 14): the Miami Marlins and their minor league teams, for his son in
# Florida. Typed on the setup page like any others, so they can be changed there.
DEFAULT_TEAMS = ('Miami Marlins', 'Jacksonville Jumbo Shrimp', 'Pensacola Blue Wahoos', 'Beloit Sky Carp',
                 'Jupiter Hammerheads')


def team_names(c):
    """The baseball teams the owner typed, from saved settings; the starting teams until any are saved."""
    if isinstance(c, dict) and 'teams' not in c:
        return list(DEFAULT_TEAMS)
    v = c.get('teams') if isinstance(c, dict) else None
    return [t for t in v if isinstance(t, str) and t][:MOST_TEAMS] if isinstance(v, list) else []


def mlb_on(c):
    """Whether major league teams count too (off: minor leagues only)."""
    return isinstance(c, dict) and (c.get('mlb') is True or ('mlb' not in c and 'teams' not in c))


def score_levels(c):
    """The levels to look for the owner's teams in: the minor leagues first, then the majors when they are on."""
    return MINORS + ((1,) if mlb_on(c) else ())


def saved_teams(c):
    """The owner's teams as the board found them ([{'id', 'short', 'sport'}]), or None when they have not been
    found yet for the names and levels now saved (the board then looks once it is online)."""
    if not isinstance(c, dict) or c.get('teams_for') != [team_names(c), mlb_on(c)]:
        return None
    out = []
    for t in c.get('team_ids') if isinstance(c.get('team_ids'), list) else ():
        if (isinstance(t, dict) and isinstance(t.get('id'), int) and isinstance(t.get('short'), str) and
                t.get('sport') in score_levels(c)):
            out.append({'id': t['id'], 'short': t['short'][:10], 'sport': t['sport']})
    return out[:MOST_TEAMS]


def _plain_lower(v):
    return ' '.join(escape_plain(v).lower().split()) if isinstance(v, str) else ''


def team_short(t):
    """A team's short name for the screen: its abbreviation (HFD), or failing that its own name (Yard Goats)."""
    for key in ('abbreviation', 'teamName', 'shortName'):
        v = ' '.join(escape_plain(t.get(key) or '').split()) if isinstance(t.get(key), str) else ''
        if v and len(v) <= 10:
            return v
    words = escape_plain(t.get('name') or '').split() if isinstance(t.get('name'), str) else []
    out = ''
    while words and len(words[-1] + (' ' + out if out else '')) <= 10:   # Portland Sea Dogs: Sea Dogs
        out = words.pop() + (' ' + out if out else '')
    return out or (' '.join(words)[:10] if words else '?')


def team_match(teams, wanted):
    """The team for a typed name among the teams the service lists ({'id', 'name', 'teamName', 'locationName',
    'shortName', 'abbreviation', 'sport'}). A whole-name match wins (Hartford Yard Goats, Yard Goats, HFD, Hartford),
    then a part of the full name. Returns (team, '') or (None, why)."""
    want = _plain_lower(wanted)
    if not want:
        return None, 'empty'
    found = []
    for keys in (('name', 'teamName', 'abbreviation'), ('shortName', 'locationName')):
        found = [t for t in teams if isinstance(t, dict) and any(_plain_lower(t.get(k)) == want for k in keys)]
        if found:
            break
    if not found:
        found = [t for t in teams if isinstance(t, dict) and want in _plain_lower(t.get('name'))]
    if len(found) == 1 and isinstance(found[0].get('id'), int):
        return found[0], ''
    return None, 'more than one team' if found else 'not found'


def iso_time(text):
    """Seconds since 1970 (UTC) from a time like "2026-07-15T23:05:00Z", or None."""
    try:
        d, t = text.rstrip('Z').split('T')
        y, m, dd = [int(x) for x in d.split('-')]
        hms = [int(float(x)) for x in t.split(':')]
        return days_from_civil(y, m, dd) * 86400 + hms[0] * 3600 + hms[1] * 60 + (hms[2] if len(hms) > 2 else 0)
    except (ValueError, IndexError, AttributeError):
        return None


def local_date(utc, zone):
    """Today's date where the board is, as the stats service writes it: "2026-07-15"."""
    return '%04d-%02d-%02d' % civil_from_days((utc + utc_offset(utc, zone)) // 86400)


SHORT_STATES = (('postponed', 'Ppd'), ('cancel', 'Canc'), ('suspend', 'Susp'), ('delay', 'Delay'))
HALVES = {'top': 'Top', 'bottom': 'Bot', 'middle': 'Mid', 'end': 'End'}


def game_row(game, short, zone):
    """One game for the scores screen: (away, away runs, home, home runs, state, live), or None. short is team id:
    short name for the owner's teams; the other team goes by its own name. state is the start time ("7:05PM"),
    the inning ("Top 7"), Final, or a word for a game that is not being played (Ppd, Delay)."""
    if not isinstance(game, dict) or not isinstance(game.get('teams'), dict):
        return None
    sides = []
    for side in ('away', 'home'):
        s = game['teams'].get(side)
        t = s.get('team') if isinstance(s, dict) else None
        if not isinstance(t, dict):
            return None
        name = short.get(t.get('id')) or team_short(t)
        score = s.get('score')
        sides.append((name, score if isinstance(score, int) and not isinstance(score, bool) and 0 <= score < 100
                       else None))
    status = game.get('status') if isinstance(game.get('status'), dict) else {}
    abstract = status.get('abstractGameState') if isinstance(status.get('abstractGameState'), str) else ''
    detail = status.get('detailedState') if isinstance(status.get('detailedState'), str) else ''
    word = detail.lower()
    live = False
    state = ''
    for part, short_word in SHORT_STATES:
        if part in word:
            state = short_word
    if state:
        pass
    elif abstract == 'Final' or word.startswith('final') or word.startswith('game over') or word.startswith('completed'):
        state = 'Final'
    elif abstract == 'Live' or word.startswith('in progress'):
        live = True
        ls = game.get('linescore') if isinstance(game.get('linescore'), dict) else {}
        inning = ls.get('currentInning')
        half = HALVES.get(str(ls.get('inningState') or '').lower())
        state = ('%s %d' % (half, inning)) if half and isinstance(inning, int) and 0 < inning < 40 else 'Live'
    else:
        start = iso_time(game.get('gameDate')) if isinstance(game.get('gameDate'), str) else None
        if start is None:
            state = 'Today'
        else:
            t = (start + utc_offset(start, zone)) % 86400
            h, mi = t // 3600, (t % 3600) // 60
            state = '%d:%02d%s' % (h % 12 or 12, mi, 'AM' if h < 12 else 'PM')
        sides = [(n, None) for n, _ in sides]
    return sides[0][0], sides[0][1], sides[1][0], sides[1][1], state, live


def score_rows(answers, short, zone):
    """Every game in the stats service's schedule answers (one per team), each once, in the order they start."""
    games, seen = [], set()
    for got in answers:
        dates = got.get('dates') if isinstance(got, dict) else None
        for d in dates if isinstance(dates, list) else ():
            for g in (d.get('games') if isinstance(d, dict) and isinstance(d.get('games'), list) else ()):
                key = g.get('gamePk') if isinstance(g, dict) else None
                if key is None or key in seen:
                    continue
                seen.add(key)
                row = game_row(g, short, zone)
                if row is not None:
                    games.append((iso_time(g.get('gameDate')) or 0, key, row))
    games.sort()
    return [row for _, _, row in games]


# ---------- the owner's settings ----------

SETTINGS = (
    # config key, settings page field, limits, default
    ('range_miles', 'range', RANGE_MILES, int(NEARBY_MILES)),
    ('max_planes', 'planes', PLANES_LIMITS, NEARBY_SHOWN),
    ('overhead_seconds', 'overhead', OVERHEAD_LIMITS, OVERHEAD_SECONDS),
    ('card_seconds', 'card', CARD_LIMITS, 12),
    ('screen_seconds', 'screens', SCREEN_LIMITS, 30),
)


def fail_words(e):
    """Why an ask of the internet failed, in a few plain words for the board's waiting screen."""
    if isinstance(e, MemoryError):
        return 'Out of memory'
    if isinstance(e, (ValueError, IndexError)):
        return 'Answer unreadable'
    code = e.args[0] if getattr(e, 'args', None) and isinstance(e.args[0], int) else None
    if code in (12, -16, -32512):
        return 'Out of memory'             # ENOMEM, or the TLS library could not get the memory it needed
    if code in (-2, -3, -6, 202):
        return "Can't find server"         # the name lookup failed: no internet, or no DNS
    if code in (110, 116, -110):
        return 'Timed out'
    if code in (103, 104, 113, -104):
        return 'Connection dropped'
    if code is not None and code < -200:
        return 'Secure link failed'        # the TLS library's own codes
    if code is not None:
        return 'Network error %d' % code
    return (str(e) or 'No answer')[:20]


def ntp_seconds(answer):
    """The time in seconds since 1970 from a time server's 48-byte answer, or None for a short or empty one."""
    if len(answer) < 48:
        return None
    t = int.from_bytes(answer[40:44], 'big') - 2208988800      # the server counts from 1900
    return t if t > 1767225600 else None                         # nothing before 2026 is right


MEMORY_WORDS = ('Out of memory', 'Secure link failed')   # failures a restart of the board clears


def internet_words(why, quiet_for):
    """How the board's asks of the internet are going, in a sentence for the settings page: quiet_for is the
    seconds since the last answer."""
    if not why:
        return 'Internet: answering.'
    mins = int(quiet_for // 60)
    return 'Internet: no answer for %s (%s).' % ('%d minute%s' % (mins, '' if mins == 1 else 's') if mins else
                                                'under a minute', why)


def routes_on(c):
    """Whether flight cards show where each flight is from and going (the route services): on unless turned off."""
    return not (isinstance(c, dict) and c.get('routes') is False)


def route_words(tries, on=True):
    """How the board's last look for flights' routes went, in a sentence for the settings page. tries is
    (service, found, asked, how it failed) for each service asked, in turn: how it failed is None when the service
    answered, 0 when it did not answer, else the code it refused with."""
    head = 'Where flights are from and going: '
    if not on:
        return head + 'turned off.'
    if not tries:
        return head + 'no airline flight has been looked up since the board started.'
    words = []
    for name, got, n, failed in tries:
        if failed is None:
            words.append('%s knew %d of %d' % (name, got, n))
        elif failed:
            words.append('%s refused the board (%d)' % (name, failed))
        else:
            words.append('%s did not answer' % name)
    return head + 'found %d of the last %d flights looked up (%s).' % (sum(t[1] for t in tries), tries[0][2],
                                                                       '; '.join(words))


def flip_on(c):
    """Whether the clock shows as a flip clock (cards that flip each minute) rather than the plain clock: the plain
    one unless the owner picked the flip clock (Chris, December 18)."""
    return isinstance(c, dict) and c.get('flip') is True


def wipes_on(c):
    """Whether the screens change with transitions (sky/wipe.py): on unless the owner turned them off."""
    return not (isinstance(c, dict) and c.get('wipes') is False)


def board_settings(c):
    """The five numbers the owner can set, from saved settings, each a whole number inside its limits; anything
    missing or out of range is its default."""
    out = {}
    c = c if isinstance(c, dict) else {}
    for key, _, limits, default in SETTINGS:
        v = c.get(key)
        ok = isinstance(v, int) and not isinstance(v, bool) and limits[0] <= v <= limits[1]
        out[key] = v if ok else default
    return out


def read_settings(fields):
    """The five numbers from the settings page. Returns (settings, error)."""
    out = {}
    names = {'range': 'The range', 'planes': 'How many flights to show', 'overhead': 'How long a flight overhead stays',
             'card': 'How long each flight shows', 'screens': 'How long each other screen shows'}
    for key, field, limits, default in SETTINGS:
        n, ok = setting_number(fields.get(field), limits, default)
        if not ok:
            return None, '%s should be a whole number from %d to %d.' % (names[field], limits[0], limits[1])
        out[key] = n
    return out, ''


# ---------- an exact spot: latitude and longitude, or a street address ----------

SPOT_MILES = 50          # an exact spot must be this close to the ZIP code's centre, to catch a slip in typing
GEOCODER = ('https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?benchmark=Public_AR_Current'
            '&format=json&address=')


def read_spot(text):
    """What was typed in the settings page's exact spot box: ('', None) for nothing, ('latlon', (lat, lon)) for two
    numbers such as 41.3012, -73.3834 or 41.3012 N 73.3834 W, ('address', text) for anything else that could be a
    street address, or ('bad', why)."""
    text = ' '.join((text or '').split())
    if not text:
        return '', None
    words = text.replace(',', ' ').upper().split()
    nums, signs = [], []
    for w in words:
        sign = 1
        if w and w[-1] in 'NSEW':
            sign = -1 if w[-1] in 'SW' else 1
            w = w[:-1]
            if not w:
                if signs:
                    signs[-1] = sign
                continue
        try:
            nums.append(float(w))
            signs.append(sign)
        except ValueError:
            nums = None
            break
    if nums is not None and len(nums) == 2:
        lat, lon = nums[0] * signs[0], nums[1] * signs[1]
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return 'latlon', (lat, lon)
        return 'bad', 'Latitude goes from -90 to 90 and longitude from -180 to 180.'
    if nums is not None:
        return 'bad', 'Type latitude and longitude as two numbers, like 41.3012, -73.3834.'
    if len(text) < 6 or len(text) > 100 or not any(c.isdigit() for c in text):
        return 'bad', 'Type a street address with its house number, like 12 Main St, Redding CT.'
    return 'address', text


def url_quote(text):
    """Text made safe to put at the end of a web address."""
    out = []
    for b in text.encode('utf-8'):
        c = chr(b)
        if c.isalpha() and b < 128 or c.isdigit() or c in '-_.~':
            out.append(c)
        elif c == ' ':
            out.append('+')
        else:
            out.append('%%%02X' % b)
    return ''.join(out)


def address_url(text):
    return GEOCODER + url_quote(text)


def address_place(data):
    """(latitude, longitude) from the Census Bureau's answer for an address, or None when it found no match."""
    try:
        c = data['result']['addressMatches'][0]['coordinates']
        lat, lon = float(c['y']), float(c['x'])
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return lat, lon
    return None


def address_found(data):
    """(latitude, longitude, ZIP code, the address as the Census Bureau matched it) for an address, or None when it
    found no match. The ZIP code is '' when the answer gives none; the address is kept short for the settings page."""
    spot = address_place(data)
    if spot is None:
        return None
    m = data['result']['addressMatches'][0]
    words = m.get('matchedAddress') if isinstance(m.get('matchedAddress'), str) else ''
    comps = m.get('addressComponents') if isinstance(m.get('addressComponents'), dict) else {}
    z = comps.get('zip') if isinstance(comps.get('zip'), str) else ''
    if not z and words:
        z = words.rsplit(',', 1)[-1].strip()
    z = z if len(z) == 5 and z.isdigit() else ''
    return spot[0], spot[1], z, ' '.join(''.join(c if 31 < ord(c) < 127 else ' ' for c in words).split())[:80]


def place_words(config):
    """Where the board says it is, for the settings page: "26.1224, -80.1373 (1 E Las Olas Blvd, Fort Lauderdale,
    FL, 33301)" for a spot found from an address, the spot alone for typed numbers, or the middle of the ZIP code."""
    lat, lon = config.get('lat'), config.get('lon')
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        return ''
    at = '%.4f, %.4f' % (lat, lon)
    if config.get('exact'):
        found = config.get('spot_found')
        return at + (' (' + found + ')' if isinstance(found, str) and found else '')
    return at + ' (the middle of ZIP code %s)' % config.get('zip', '')


def town_of(matched):
    """ "Palm Harbor, FL" from the Census Bureau's matched address "123 MAIN ST, PALM HARBOR, FL, 34683", or ''."""
    parts = [p.strip() for p in (matched or '').split(',')]
    if len(parts) >= 4 and len(parts[-2]) == 2:
        return _capitals(parts[-3].lower()) + ', ' + parts[-2].upper()
    return ''


def take_address(config, found, zip_lookup):
    """Put an address the Census Bureau found (address_found) into the settings. The address wins: one far from the
    saved ZIP code moves the board to the address's own ZIP code (Dec 18, a Florida address typed with the
    Connecticut ZIP code still in its box). Returns '' when it was taken, else why not, for the settings page."""
    config.pop('look_up', None)
    if not found:
        config['spot_missed'] = True
        return 'not found'
    spot = (found[0], found[1])
    centre = zip_lookup(config.get('zip', ''))
    own = zip_lookup(found[2]) if found[2] and found[2] != config.get('zip') else None
    if centre is not None and near_zip(spot, centre):
        pass
    elif own is not None and near_zip(spot, own):
        config['zip_was'], config['zip'] = config.get('zip', ''), found[2]
        config['moved_to'] = (town_of(found[3]) + ' ' + found[2]).strip()
    elif centre is None and own is None and found[2] == config.get('zip'):
        pass
    else:
        config['spot_missed'] = True     # far from the ZIP code, with no ZIP code of its own: keep the ZIP's middle
        return 'no zip'
    config['lat'], config['lon'], config['exact'] = found[0], found[1], True
    config['spot_found'] = found[3]
    config.pop('spot_missed', None)
    return ''




def near_zip(spot, centre, most=SPOT_MILES):
    """Whether an exact spot is close enough to the ZIP code's centre to be the same place."""
    return miles_between(spot[0], spot[1], centre[0], centre[1]) <= most


# ---------- the ZIP code table ----------

ZIP_RECORD = 9


def zip_record(rec):
    z = int.from_bytes(rec[0:3], 'big')
    la = _signed24(rec[3:6]) / 10000.0
    lo = _signed24(rec[6:9]) / 10000.0
    return z, la, lo


def _signed24(b):
    v = int.from_bytes(b, 'big')
    return v - 0x1000000 if v & 0x800000 else v


def nearest_zip(f, size, lat, lon):
    """The five-digit ZIP code whose middle is nearest a spot, from the open table file, read a piece at a time; ''
    when the table is empty. Used when latitude and longitude are typed far from the saved ZIP code."""
    k = math.cos(math.radians(lat))
    best, best_d = '', None
    f.seek(0)
    left = size - size % ZIP_RECORD
    while left > 0:
        chunk = f.read(min(left, ZIP_RECORD * 256))
        if not chunk:
            break
        left -= len(chunk)
        for i in range(0, len(chunk) - ZIP_RECORD + 1, ZIP_RECORD):
            z, la, lo = zip_record(chunk[i:i + ZIP_RECORD])
            d = (la - lat) ** 2 + ((lo - lon) * k) ** 2
            if best_d is None or d < best_d:
                best, best_d = '%05d' % z, d
    return best




def find_zip(f, size, zipcode):
    """Look up a five-digit ZIP code in the open table file. Returns (latitude, longitude) or None."""
    if not (isinstance(zipcode, str) and len(zipcode) == 5 and zipcode.isdigit()):
        return None
    want = int(zipcode)
    lo, hi = 0, size // ZIP_RECORD - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        f.seek(mid * ZIP_RECORD)
        z, la, lon = zip_record(f.read(ZIP_RECORD))
        if z == want:
            return la, lon
        if z < want:
            lo = mid + 1
        else:
            hi = mid - 1
    return None


# ---------- when the saved Wi-Fi is gone ----------
# A board that moves house (or whose router's password changes) cannot find or join the Wi-Fi it was given. After a
# few tries it opens its own setup network by itself, so a phone can give it the new Wi-Fi with no button to find.
# A router that was only off for a while is no harm: setup mode gives up after ten quiet minutes with no phone on it,
# and the board restarts and tries the saved Wi-Fi again.
AWAY_TRIES = 6        # failed tries at the saved Wi-Fi (about four minutes) before setup opens by itself
AWAY_RETRY = 600      # seconds of setup mode with no phone on it before the board tries the saved Wi-Fi again


def away_why(ssid, reason):
    """The note on the setup page when the board has opened it by itself: reason is net.why_not()'s words."""
    if reason == 'Wrong password':
        return "Couldn't join %s. Check its password, or pick another Wi-Fi network." % ssid
    return "Couldn't find %s. Pick the Wi-Fi network where the board is now." % ssid


def away_lines(ssid, reason):
    """The lines under the board's own warning in setup mode, when it opened setup by itself."""
    if reason == 'Wrong password':
        return [ssid, 'Check its password', 'on your phone']
    return [ssid, 'Pick your Wi-Fi', 'on your phone']


def setup_gives_up(retry_after, quiet, phone_here):
    """Whether setup mode should stop and the board try its saved Wi-Fi again: only when it was opened by itself
    (retry_after is set), no phone is on its network, and nothing has asked it anything for retry_after seconds."""
    return bool(retry_after) and not phone_here and quiet >= retry_after


# ---------- the setup page ----------

def escape(text):
    return (text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('"', '&quot;').replace("'", '&#39;'))


def form_fields(body):
    """Read a submitted form (application/x-www-form-urlencoded) into a dict of text."""
    out = {}
    if isinstance(body, (bytes, bytearray)):
        body = bytes(body)
    else:
        body = str(body).encode('utf-8')
    for pair in body.split(b'&'):
        if not pair:
            continue
        kv = pair.split(b'=', 1)
        out[_unquote(kv[0])] = _unquote(kv[1] if len(kv) > 1 else b'')
    return out


def _unquote(b):
    b = b.replace(b'+', b' ')
    out = bytearray()
    i = 0
    while i < len(b):
        c = b[i]
        if c == 37 and i + 2 < len(b) and _ishex(b[i + 1:i + 3]):   # '%'
            out.append(int(bytes(b[i + 1:i + 3]).decode(), 16))
            i += 3
        else:
            out.append(c)
            i += 1
    try:
        return bytes(out).decode('utf-8')
    except UnicodeError:
        return ''.join(chr(c) for c in out)


def _ishex(two):
    return len(two) == 2 and all(c in b'0123456789abcdefABCDEF' for c in two)


def antenna_address(text):
    """The owner's own antenna, as typed on the setup page: "192.168.1.20" or "192.168.1.20:8099". Only an address
    on a home network is taken. Returns the address of its aircraft list, or '' for none."""
    text = (text or '').strip()
    if not text:
        return ''
    if text.startswith('http://'):
        text = text[7:]
    text = text.split('/')[0]
    hp = text.split(':', 1)
    host, port = hp[0], (hp[1] if len(hp) > 1 else '')
    nums = host.split('.')
    if len(nums) != 4 or not all(n.isdigit() and len(n) <= 3 and int(n) <= 255 for n in nums):
        return None
    a, b = int(nums[0]), int(nums[1])
    if not (a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)):
        return None
    if port and not (port.isdigit() and 0 < int(port) < 65536):
        return None
    return 'http://%s:%s/data/aircraft.json' % (host, port or '8099')
