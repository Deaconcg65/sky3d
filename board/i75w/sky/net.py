# Everything the board asks the internet besides its own updates (sky/updater.py): flights, routes and weather. Every
# request goes out from the board; nothing ever connects in, so the home router needs no change.
import json
import time

import network

from sky import http, logic

AGENT = 'skypuppy3d-board/2 (+https://github.com/Deaconcg65/sky3d)'
WEATHER = 'https://api.weather.gov/'

# The free flight networks, in the order the board tries them. Each allows personal use and about one request a
# second; the board asks once every 10 seconds. A 9 nautical mile circle is a little over 10 statute miles.
# ADSB.lol comes first: on the first board test (December 1) it answered the board, while airplanes.live answered
# 403 Forbidden even in HTTP/1.1, so airplanes.live is only the last fallback.
NETWORKS = (
    ('adsb.lol', 'https://api.adsb.lol/v2/point/%.4f/%.4f/9'),
    ('adsb.fi', 'https://opendata.adsb.fi/api/v2/lat/%.4f/lon/%.4f/dist/9'),
    ('airplanes.live', 'https://api.airplanes.live/v2/point/%.4f/%.4f/9'),
)
REFUSED_WAIT = 6 * 3600     # a network that answers 403 (refused) is left alone this long
BUSY_WAIT = 120             # one that answers 429 (too many requests) this long, or as long as it asks, up to an hour
ROUTES = ('https://adsb.im/api/0/routeset', 'https://api.adsb.lol/api/0/routeset')
FAILED = (network.STAT_WRONG_PASSWORD, network.STAT_NO_AP_FOUND, network.STAT_CONNECT_FAIL)


def seconds():
    """Seconds since the board started counting. The board's own clock is never set, so this only ever goes up; the
    time of day comes from the web servers instead (see Net.utc). Always whole seconds."""
    return int(time.time())


class Net:
    def __init__(self):
        network.country('US')
        self.wlan = network.WLAN(network.STA_IF)
        self.wlan.active(True)
        try:
            self.wlan.config(pm=0xa11140)   # Wi-Fi power saving off, as Pimoroni's examples do, for slow routers
        except (OSError, ValueError):
            pass
        self.utc_at, self.mono_at = None, 0
        self.network = 0            # which free network answered last
        self.network_since = 0
        self.resting = [0] * len(NETWORKS)   # when each network may be asked again after refusing the board
        self.status, self.wait = 0, 0        # the last answer's code, and how long it asked the board to wait
        self.source = ''
        self.routes = {}            # callsign: (route text, when to ask again)
        self.routes_asked = -999
        self.wx_place = None        # (forecast address, station address, time zone, when to look again)
        self.wx_station = None
        self.zone = 'America/New_York'

    # ---------- plumbing ----------

    def connect(self, ssid, password, timeout=20):
        """Join the Wi-Fi, or stay on it. Returns True once the board is on it, False when it gave up."""
        if self.wlan.isconnected():
            return True
        if self.wlan.status() != network.STAT_CONNECTING:
            try:
                self.wlan.connect(ssid, password or None)
            except OSError:
                return False
        start = seconds()
        while seconds() - start < timeout:
            if self.wlan.isconnected():
                return True
            if self.wlan.status() in FAILED:
                return False
            time.sleep(0.5)
        return self.wlan.isconnected()

    def why_not(self):
        s = self.wlan.status()
        if s == network.STAT_WRONG_PASSWORD:
            return 'Wrong password'
        if s == network.STAT_NO_AP_FOUND:
            return 'Network not found'
        return 'No answer'

    def utc(self):
        """The time in seconds since 1970, from the Date the web servers send. None until one has answered."""
        if self.utc_at is None:
            return None
        return self.utc_at + seconds() - self.mono_at

    def _note_date(self, r):
        date = ''
        for k, v in (r.headers or {}).items():
            if k.lower() == 'date':
                date = v
        t = logic.http_date(date)
        if t is not None:
            self.utc_at, self.mono_at = t, seconds()

    def _ask(self, method, url, body, timeout):
        headers = {'User-Agent': AGENT, 'Accept': 'application/json'}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        # the board's own HTTP/1.1 client (sky/http.py): the firmware's requests speaks HTTP/1.0, which the flight
        # networks refuse
        return http.request(method, url, body, headers, timeout)

    def _json(self, method, url, body=None, timeout=8):
        r = None
        self.status, self.wait = 0, 0
        try:
            r = self._ask(method, url, body, timeout)
            self._note_date(r)
            self.status = r.status_code
            if r.status_code != 200:
                for k, v in (r.headers or {}).items():
                    if k.lower() == 'retry-after':
                        try:
                            self.wait = int(v)
                        except ValueError:
                            pass
                return None
            return r.json()
        except (OSError, ValueError, MemoryError, IndexError):
            return None
        finally:
            if r is not None:
                try:
                    r.close()
                except Exception:   # the connection is already gone
                    pass

    def get_json(self, url, timeout=8):
        return self._json('GET', url, None, timeout)

    def post_json(self, url, body, timeout=8):
        return self._json('POST', url, json.dumps(body), timeout)

    # ---------- flights ----------

    def planes(self, lat, lon, antenna=''):
        """The aircraft around the board, closest first, or None when nothing answered. A board at a house with its
        own antenna reads that first; every board falls back to the free networks."""
        if antenna:
            data = self.get_json(antenna, timeout=4)
            if data is not None:
                self.source = 'your antenna'
                return logic.planes_from(data, lat, lon)
        now = seconds()
        if self.network and now - self.network_since > 1800:
            self.network = 0        # after half an hour on a fallback, try the first network again
        for step in range(len(NETWORKS)):
            i = (self.network + step) % len(NETWORKS)
            if now < self.resting[i]:
                continue            # it refused the board lately: the next network answers instead
            name, url = NETWORKS[i]
            data = self.get_json(url % (lat, lon))
            if data is not None:
                if i != self.network:
                    self.network, self.network_since = i, now
                self.source = name
                return logic.planes_from(data, lat, lon)
            if self.status == 403:
                self.resting[i] = now + REFUSED_WAIT
            elif self.status == 429:
                self.resting[i] = now + min(max(self.wait, BUSY_WAIT), 3600)
        return None

    def route(self, p):
        r = self.routes.get(p['flight'])
        return r[0] if r else ''

    def ask_routes(self, planes):
        """Ask the route services where a few of the flights on the screen are going, at most once a minute. Only
        the callsign and position are sent. Answers are kept for half an hour."""
        now = seconds()
        if now - self.routes_asked < 60:
            return
        for k in [k for k, v in self.routes.items() if v[1] < now]:
            del self.routes[k]
        want = []
        for p in planes:
            cs = p['flight']
            if logic.airline_of(p) and cs not in self.routes and len(want) < 5:
                want.append({'callsign': cs, 'lat': p['lat'], 'lng': p['lon']})
        if not want:
            return
        self.routes_asked = now
        for url in ROUTES:
            got = self.post_json(url, {'planes': want})
            if isinstance(got, list):
                answers = {}
                for x in got:
                    if isinstance(x, dict) and isinstance(x.get('callsign'), str):
                        answers[x['callsign']] = x
                for w in want:
                    self.routes[w['callsign']] = (logic.route_text(answers.get(w['callsign'])), now + 1800)
                return

    # ---------- weather ----------

    def weather(self, lat, lon):
        """The two weather lines from the National Weather Service, or None when it did not answer. The forecast
        office and the nearest weather station are looked up once a day."""
        now = seconds()
        if self.wx_place is None or now > self.wx_place[3]:
            pts = self.get_json(WEATHER + 'points/%.4f,%.4f' % (lat, lon))
            props = pts.get('properties') if isinstance(pts, dict) else None
            if not isinstance(props, dict):
                return None
            fc, st = props.get('forecast'), props.get('observationStations')
            if not (_ours(fc) and _ours(st)):
                return None
            if isinstance(props.get('timeZone'), str):
                self.zone = props['timeZone']
            self.wx_place, self.wx_station = (fc, st, self.zone, now + 86400), None
        if self.wx_station is None:
            sts = self.get_json(self.wx_place[1])
            feats = sts.get('features') if isinstance(sts, dict) else None
            sid = None
            if isinstance(feats, list) and feats and isinstance(feats[0], dict):
                fp = feats[0].get('properties')
                if isinstance(fp, dict) and isinstance(fp.get('stationIdentifier'), str):
                    sid = ''.join(c for c in fp['stationIdentifier'] if c.isalpha() or c.isdigit())[:8]
            if not sid:
                return None
            self.wx_station = WEATHER + 'stations/%s/observations/latest' % sid
        obs = self.get_json(self.wx_station)
        fc = self.get_json(self.wx_place[0], timeout=12)
        period = None
        if isinstance(fc, dict) and isinstance(fc.get('properties'), dict):
            periods = fc['properties'].get('periods')
            if isinstance(periods, list) and periods:
                period = periods[0]
        fc = None
        top, second = logic.weather_lines(obs, period)
        if not top and not second:
            return None
        return top or 'Weather', second


def _ours(url):
    """Only follow addresses on the Weather Service's own site."""
    return isinstance(url, str) and url.startswith(WEATHER) and len(url) < 200 and ' ' not in url
