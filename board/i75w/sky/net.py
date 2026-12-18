# Everything the board asks the internet besides its own updates (sky/updater.py): flights, routes and weather. Every
# request goes out from the board; nothing ever connects in, so the home router needs no change.
import gc
import json
import socket
import time

import network

from sky import http, logic

NTP_SERVER = 'pool.ntp.org'   # where the board asks the time when no web server has answered yet
AGENT = 'skypuppy3d-board/2 (+https://github.com/Deaconcg65/sky3d)'
WEATHER = 'https://api.weather.gov/'

# The free flight networks, in the order the board tries them. Each allows personal use and about one request a
# second; the board asks once every 10 seconds. The circle asked for is the owner's range in nautical miles (see
# logic.search_radius), 9 for the usual 10 statute miles.
# ADSB.lol comes first: on the first board test (December 1) it answered the board, while airplanes.live answered
# 403 Forbidden even in HTTP/1.1, so airplanes.live is only the last fallback.
NETWORKS = (
    ('adsb.lol', 'https://api.adsb.lol/v2/point/%.4f/%.4f/%d'),
    ('adsb.fi', 'https://opendata.adsb.fi/api/v2/lat/%.4f/lon/%.4f/dist/%d'),
    ('airplanes.live', 'https://api.airplanes.live/v2/point/%.4f/%.4f/%d'),
)
# The same networks asked for one flight by its callsign, wherever it is: for the flights the owner follows.
FOLLOW_URLS = (
    'https://api.adsb.lol/v2/callsign/%s',
    'https://opendata.adsb.fi/api/v2/callsign/%s',
    'https://api.airplanes.live/v2/callsign/%s',
)
FOLLOW_EVERY = 30           # seconds between asks for a followed flight (one flight each time, in turn)
FOLLOW_GONE = 180           # a followed flight not heard of for this long is taken off the screen
REFUSED_WAIT = 6 * 3600     # a network that answers 403 (refused) is left alone this long
BUSY_WAIT = 120             # one that answers 429 (too many requests) this long, or as long as it asks, up to an hour
CITY_EVERY = 60             # seconds between asks for one city's weather, in turn
CITY_FIRST = 6              # at the start, until every city has answered once (three tries each at most)
ROUTES = ('https://adsb.im/api/0/routeset', 'https://api.adsb.lol/api/0/routeset')
ROUTE_TIMEOUT = 12
# When neither route service answers, the route table they are both built from is read instead, one small file a
# flight, as the SkyPuppy3D app's relay does (relay/relay.py). It cannot judge whether a route fits where the flight
# is, so it is used only then.
STANDING = 'https://vrs-standing-data.adsb.lol/routes/%s/%s.json'
STANDING_MOST = 2           # flights looked up in the table each time
ROUTES_EVERY = 30           # seconds between asks about routes
SCORES = 'https://statsapi.mlb.com/api/v1/'   # MLB's free stats service: no key, individual non-commercial use
SCORES_LIVE = 60            # seconds between asks for scores while one of the owner's games is being played
SCORES_IDLE = 5 * 60        # and otherwise (start times, finals, or no game today)
SPORT_IDLE = 10 * 60        # the other sports, when none of their games is being played (their answers are bigger)
BASEBALL_AHEAD = 10         # days ahead to look for a baseball team's next game
SPORT_AHEAD = 3 * 60 * 60   # and a look a few days ahead for the owner's teams' next games
GAME_FIELDS = ('dates,games,gamePk,gameDate,status,abstractGameState,detailedState,teams,away,home,team,id,name,'
               'teamName,abbreviation,score,linescore,currentInning,inningState,outs')
TEAM_FIELDS = 'teams,id,name,teamName,locationName,shortName,abbreviation'   # seconds: the route answer is slower than a flight list, and a TLS start takes the board a while
FAILED = (network.STAT_WRONG_PASSWORD, network.STAT_NO_AP_FOUND, network.STAT_CONNECT_FAIL)


def seconds():
    """Seconds since the board started counting. The board's own clock is never set, so this only ever goes up; the
    time of day comes from the web servers instead (see Net.utc). Always whole seconds."""
    return int(time.time())


class Net:
    def __init__(self):
        self.why = ''           # why the last ask of the internet got no answer, in a few words ('' when it did)
        self.ok_at = seconds()  # when the internet last answered an ask (from the start until the first answer)
        self.ntp_at = -999     # when the board last asked a time server (clock_from_ntp)
        self.between = None      # called before each ask of the internet (sky/app.py answers phones there)
        self.on_memory = None    # called when an ask failed for lack of memory (sky/app.py frees the screen copies)
        network.country('US')
        try:
            network.hostname('skypuppy3d')     # so a phone on the home Wi-Fi finds it at http://skypuppy3d.local
        except (AttributeError, ValueError, OSError, TypeError):
            pass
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
        self.routes = {}  # callsign: (route airports from logic.route_airports, when to ask again)
        self.route_note = 'not asked yet'   # how the last route ask went (ask_routes)
        self.route_tries = []    # the last route ask, for the settings page: (service, found, asked, refusal code)
        self.followed = {}          # callsign: (the flight, or None when it is not in the air, when last heard)
        self.follow_turn, self.follow_asked = 0, -999
        self.routes_asked = -999
        self.wx_place = None        # (forecast address, station address, time zone, when to look again)
        self.wx_station = None
        self.wx_town = ''              # the town the Weather Service names for the board's spot, such as Redding, CT
        self.zone = 'America/New_York'
        self.cities = {}            # city key: (temperature, picture), the owner's weather cities
        self.city_notes = {}        # city key: why it has no reading yet, for the settings page
        self.city_turn, self.city_asked = 0, -999
        self.score_rows, self.scores_at = [], -99999   # today's games for the owner's baseball teams (scores)
        self.sport_games = {}       # sport key: its rows for the scores screen (other sports, from ESPN)
        self.sport_at = {}          # sport key: when it was last asked
        self.sport_turn = 0
        self.sport_note = ''        # how the last ask for the other sports went, for the settings page

    # ---------- plumbing ----------

    def connect(self, ssid, password, timeout=20, tick=None):
        """Join the Wi-Fi, or stay on it. Returns True once the board is on it, False when it gave up. While it waits it
        calls tick, if given, about ten times a second (the waiting puppy's ball goes round)."""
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
            for _ in range(5):
                if tick:
                    tick()
                time.sleep(0.1)
        return self.wlan.isconnected()

    def address(self):
        """The board's address on the home network, like 192.168.1.23, or '' when it has none."""
        try:
            return self.wlan.ifconfig()[0]
        except (OSError, IndexError, AttributeError):
            return ''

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

    def clock_from_ntp(self, server=NTP_SERVER):
        """Set the time from an internet time server when no web server has given it yet: one small question that
        needs almost no memory, asked at most every half minute. True when it gave the time."""
        now = seconds()
        if self.utc_at is not None or now - self.ntp_at < 30:
            return self.utc_at is not None
        self.ntp_at = now
        sock = None
        try:
            addr = socket.getaddrinfo(server, 123)[0][-1]
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(3)
            sock.sendto(b'\x1b' + bytes(47), addr)
            t = logic.ntp_seconds(sock.recv(48))
        except Exception:      # no answer, no internet, or a socket this firmware lacks: the web's Date still comes
            t = None
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
        if t is None:
            return False
        self.utc_at, self.mono_at = t, seconds()
        return True

    def _note_date(self, r):
        date = ''
        for k, v in (r.headers or {}).items():
            if k.lower() == 'date':
                date = v
        t = logic.http_date(date)
        if t is not None:
            self.utc_at, self.mono_at = t, seconds()

    def _ask(self, method, url, body, timeout):
        if self.between is not None:
            self.between()        # a phone waiting for the settings page is answered before the board asks again
        gc.collect()              # a secure connection needs a big piece of free memory: tidy up just before it
        headers = {'User-Agent': AGENT, 'Accept': 'application/json'}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        # the board's own HTTP/1.1 client (sky/http.py): the firmware's requests speaks HTTP/1.0, which the flight
        # networks refuse
        return http.request(method, url, body, headers, timeout)

    def _refused(self, r):
        """Note a refusal's status and how long it asks the board to wait."""
        self.status = r.status_code
        if r.status_code == 200:
            return False
        for k, v in (r.headers or {}).items():
            if k.lower() == 'retry-after':
                try:
                    self.wait = int(v)
                except ValueError:
                    pass
        return True

    def _json(self, method, url, body=None, timeout=8):
        r = None
        self.status, self.wait = 0, 0
        try:
            r = self._ask(method, url, body, timeout)
            self._note_date(r)
            self.why, self.ok_at = '', seconds()
            if self._refused(r):
                return None
            return r.json()
        except (OSError, ValueError, MemoryError, IndexError) as e:
            self.why = logic.fail_words(e)
            if self.why == 'Out of memory' and self.on_memory is not None:
                self.on_memory()
            return None
        finally:
            if r is not None:
                try:
                    r.close()
                except Exception:   # the connection is already gone
                    pass

    def _nearest(self, url, lat, lon, miles, most, timeout=8):
        """The nearest `most` aircraft in the air within miles from one flight list, read a piece at a time so the
        whole list is never in memory (logic.NearestReader); None when it did not answer."""
        r = None
        self.status, self.wait = 0, 0
        try:
            r = self._ask('GET', url, None, timeout)
            self._note_date(r)
            self.why, self.ok_at = '', seconds()
            if self._refused(r):
                return None
            reader = logic.NearestReader(lat, lon, miles, most)
            while True:
                data = r.read(1024)
                if not data:
                    break
                reader.feed(data)
            return reader.planes()
        except (OSError, ValueError, MemoryError, IndexError) as e:
            self.why = logic.fail_words(e)
            if self.why == 'Out of memory' and self.on_memory is not None:
                self.on_memory()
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

    def planes(self, lat, lon, antenna='', miles=logic.NEARBY_MILES, most=logic.NEARBY_SHOWN):
        """The nearest `most` aircraft in the air within miles of the board, closest first, or None when nothing
        answered. A board at a house with its own antenna reads that first; every board falls back to the free
        networks. Only those few are kept while the list is read, however many aircraft it holds."""
        if antenna:
            got = self._nearest(antenna, lat, lon, miles, most, timeout=4)
            if got is not None:
                self.source = 'your antenna'
                return got
        radius = logic.search_radius(miles)
        return self._from_networks([url % (lat, lon, radius) for _, url in NETWORKS],
                                   lambda url: self._nearest(url, lat, lon, miles, most))

    def _from_networks(self, urls, fetch=None):
        """The first answer from the free networks, one address for each in NETWORKS order, or None. A network that
        refused the board lately is skipped, and after half an hour on a fallback the first network is tried again."""
        now = seconds()
        if self.network and now - self.network_since > 1800:
            self.network = 0
        for step in range(len(NETWORKS)):
            i = (self.network + step) % len(NETWORKS)
            if now < self.resting[i]:
                continue            # it refused the board lately: the next network answers instead
            data = (fetch or self.get_json)(urls[i])
            if data is not None:
                if i != self.network:
                    self.network, self.network_since = i, now
                self.source = NETWORKS[i][0]
                return data
            if self.status == 403:
                self.resting[i] = now + REFUSED_WAIT
            elif self.status == 429:
                self.resting[i] = now + min(max(self.wait, BUSY_WAIT), 3600)
        return None

    def follow(self, lat, lon, callsigns):
        """Ask after one of the flights the owner follows, in turn, at most every FOLLOW_EVERY seconds, and return
        the ones in the air, in the owner's order. Only the callsign is sent."""
        now = seconds()
        for cs in [cs for cs in self.followed if cs not in callsigns]:
            del self.followed[cs]
        if callsigns and now - self.follow_asked >= FOLLOW_EVERY:
            self.follow_asked = now
            cs = callsigns[self.follow_turn % len(callsigns)]
            self.follow_turn += 1
            data = self._from_networks([url % cs for url in FOLLOW_URLS])
            if data is not None:
                found = [p for p in logic.planes_from(data, lat, lon) if p['flight'] == cs and logic.airborne(p)]
                self.followed[cs] = (found[0] if found else None, now)
        out = []
        for cs in callsigns:
            p, heard = self.followed.get(cs, (None, 0))
            if p is not None and now - heard < FOLLOW_GONE:
                out.append(p)
        return out

    def leg(self, p):
        """The leg of its route this flight is flying (logic.leg_for), or None when the route is not known."""
        r = self.routes.get(p['flight'])
        return logic.leg_for(r[0], p) if r else None

    def ask_routes(self, planes):
        """Ask the route services where a few of the flights on the screen are going, at most once a minute. Only
        the callsign and position are sent. A flight the first service does not know is asked of the next. Answers
        are kept for half an hour, a flight neither knows for ten minutes. route_note says how the last ask went,
        for the credit screen."""
        now = seconds()
        if now - self.routes_asked < ROUTES_EVERY:
            return
        for k in [k for k, v in self.routes.items() if v[1] < now]:
            del self.routes[k]
        want = []
        for p in planes:
            cs = p['flight']
            if (logic.airline_of(p) and cs not in self.routes and len(want) < 5 and
                    isinstance(p.get('lat'), (int, float)) and isinstance(p.get('lon'), (int, float))):
                want.append({'callsign': cs, 'lat': p['lat'], 'lng': p['lon']})
        if not want:
            return
        self.routes_asked = now
        notes, answered, tries = [], False, []
        for url in ROUTES:
            got = self.post_json(url, {'planes': want}, timeout=ROUTE_TIMEOUT)
            got = logic.route_list(got)
            name = logic.route_host(url)
            if got is None:
                notes.append(name + (' ' + str(self.status) if self.status else ' no answer'))
                tries.append((name, 0, len(want), self.status or 0))
                continue
            answered = True
            left = []
            for w in want:
                found = logic.route_airports(got.get(w['callsign']))
                if found:
                    self.routes[w['callsign']] = (found, now + 1800)
                else:
                    left.append(w)
            notes.append('%s %d/%d' % (name, len(want) - len(left), len(want)))
            tries.append((name, len(want) - len(left), len(want), None))
            want = left
            if not want:
                break
        if answered:
            for w in want:
                self.routes[w['callsign']] = ([], now + 600)
        else:
            looked, found_n = 0, 0
            for w in want[:STANDING_MOST]:
                cs = w['callsign']
                if not (cs[:3].isalpha() and cs[3:4].isdigit()):
                    continue
                looked += 1
                got = self.get_json(STANDING % (cs[:2], cs), timeout=ROUTE_TIMEOUT)
                found = logic.route_airports(got) if isinstance(got, dict) else []
                if found:
                    found_n += 1
                    self.routes[cs] = (found, now + 1800)
                elif self.status == 404 or isinstance(got, dict):
                    self.routes[cs] = ([], now + 600)      # the table has no route for this flight
            if looked:
                notes.append('table %d/%d' % (found_n, looked))
                tries.append(('the route table', found_n, looked, None))
        self.route_note = ', '.join(notes)[:40]
        self.route_tries = tries

    # ---------- an exact spot ----------

    # ---------- baseball scores ----------

    def find_teams(self, names, levels):
        """The owner's baseball teams, found by name in the stats service's list for each level (a short list each,
        so the board never holds every team at once). Returns (found, missed): found is [{'id', 'short', 'sport'}],
        missed the names not found, each with why. None when the service did not answer, to try again later."""
        found, missed, left = [], [], list(names)
        reasons = {}
        for level in levels:
            if not left:
                break
            got = self.get_json(SCORES + 'teams?sportId=%d&activeStatus=Y&fields=%s' % (level, TEAM_FIELDS),
                                timeout=ROUTE_TIMEOUT)
            teams = got.get('teams') if isinstance(got, dict) else None
            if not isinstance(teams, list):
                return None
            for name in list(left):
                t, why = logic.team_match(teams, name)
                if t is not None:
                    found.append({'id': t['id'], 'short': logic.team_short(t), 'sport': level})
                    left.remove(name)
                elif why == 'more than one team':
                    reasons[name] = why
            teams = got = None
        for name in left:
            missed.append('%s (%s)' % (name, reasons.get(name, 'not found')))
        return found, missed

    def scores(self, teams, zone, league=False):
        """Today's games for the owner's teams (and with league, every major league game), asked of the stats
        service one team at a time, every SCORES_LIVE
        seconds while one is being played and every SCORES_IDLE otherwise. Returns the rows for the scores screen
        (logic.score_rows); the last ones known when the service does not answer."""
        now = seconds()
        if not teams and not league:
            self.score_rows = []
            return self.score_rows
        every = SCORES_LIVE if any(r[5] for r in self.score_rows) else SCORES_IDLE
        if now - self.scores_at < every:
            return self.score_rows
        utc = self.utc()
        if utc is None:
            return self.score_rows
        self.scores_at = now
        day = logic.local_date(utc, zone)
        short = dict((t['id'], t['short']) for t in teams)
        answers = []
        asks = ['sportId=1'] if league else []
        asks += ['sportId=%d&teamId=%d' % (t['sport'], t['id']) for t in teams]   # each also for its next game
        today = logic.local_day(utc, zone)
        later = logic.day_text(today + BASEBALL_AHEAD)
        for ask in asks:
            when = ('date=' + day) if ask == 'sportId=1' else ('startDate=%s&endDate=%s' % (day, later))
            got = self.get_json(SCORES + 'schedule?%s&%s&hydrate=linescore,team&fields=%s' %
                                (ask, when, GAME_FIELDS), timeout=ROUTE_TIMEOUT)
            if got is None:
                self.scores_at = now - every + min(every, 120)   # no answer: try again in a couple of minutes
                return self.score_rows
            answers.append(got)
        self.score_rows = logic.score_rows(answers, short, zone, today)
        if league:
            # in the whole league's games, only the owner's own teams count for the scoreboard
            self.score_rows = [r if (r[0] in short.values() or r[2] in short.values()) else
                               r[:6] + ('', False, r[8] if len(r) > 8 else '') for r in self.score_rows]
        return self.score_rows

    def sports(self, picks, names, zone):
        """Today's games in the other sports the owner turned on (logic.SPORTS), one ask each time: each sport's
        games today every SCORES_LIVE seconds while one is being played and every SPORT_IDLE otherwise, and, for the
        teams the owner typed, a look a few days ahead every SPORT_AHEAD seconds for the next game of a team with
        none today. Returns every sport's rows in the settings page's order; the last ones known when ESPN does not
        answer."""
        now = seconds()
        on = [s[0] for s in logic.SPORTS if s[0] in picks]
        for key in list(self.sport_games):
            if key not in on:
                del self.sport_games[key]
        utc = self.utc()
        if on and utc is not None:
            today = logic.local_day(utc, zone)
            day = logic.local_date(utc, zone)
            for step in range(len(on)):
                key = on[(self.sport_turn + step) % len(on)]
                rows, ahead = self.sport_games.get(key, ([], []))
                every = logic.LIVE_EVERY.get(key, SCORES_LIVE) if any(r[5] for r in rows) else SPORT_IDLE
                look = names and now - self.sport_at.get(key + '+', -99999) >= SPORT_AHEAD
                if not look and now - self.sport_at.get(key, -99999) < every:
                    continue
                self.sport_turn = (self.sport_turn + step + 1) % len(on)
                self.sport_at[key] = now
                if look:
                    self.sport_at[key + '+'] = now
                until = logic.day_text(today + logic.AHEAD[key]) if look else ''
                got = self._games(key, day, picks[key] == 'mine', names, until)
                if got is not None:
                    now_rows, next_rows = logic.sport_rows(got, key, zone, names, picks[key], today)
                    self.sport_games[key] = (now_rows, next_rows if look else
                                             [r for r in ahead if not logic.plays_today(now_rows, r)])
                else:
                    self.sport_at[key] = now - every + min(every, 120)   # no answer: again in a couple of minutes
                    if look:
                        self.sport_at[key + '+'] = now - SPORT_AHEAD + 600
                break
        out = []
        for key in on:
            rows, ahead = self.sport_games.get(key, ([], []))
            out += rows + ahead
        return out

    def _games(self, key, day, mine, names, until=''):
        """One sport's games today (or from today to until) from its ESPN scoreboard, read a piece at a time
        (logic.GameReader), or None."""
        r = None
        self.status, self.wait = 0, 0
        sport = logic.sport_of(key)
        keep = (lambda g: any(logic.team_wanted(names, t) for t in g['teams'])) if (mine or until) else None
        try:
            r = self._ask('GET', logic.espn_url(key, day, mine, until), None, ROUTE_TIMEOUT)
            self._note_date(r)
            self.why, self.ok_at = '', seconds()
            if self._refused(r):
                self.sport_note = '%s: ESPN said no (%d).' % (sport[1], self.status)
                return None
            if until and not mine:
                # looking ahead with all the games on: keep today's games all, and later ones of the owner's teams
                today = logic.iso_time(day + 'T00:00:00Z') // 86400
                keep = (lambda g, k=keep: (logic.iso_time(g.get('date', '')) or 0) // 86400 <= today + 1 or k(g))
            reader = logic.GameReader(keep)
            size, began = 0, seconds()
            while True:
                data = r.read(1024)
                if not data:
                    break
                size += len(data)
                reader.feed(data)
            # what it took, so a slow answer shows on the settings page
            self.sport_note = '%s: %d games%s (%d KB in %d s).' % (
                sport[1], reader.seen, (', %d with your teams' % len(reader.games)) if mine else '',
                size // 1024, seconds() - began)
            return reader.games
        except (OSError, ValueError, MemoryError, IndexError) as e:
            self.why = logic.fail_words(e)
            self.sport_note = '%s: no answer (%s).' % (sport[1], self.why)
            if self.why == 'Out of memory' and self.on_memory is not None:
                self.on_memory()
            return None
        finally:
            if r is not None:
                try:
                    r.close()
                except Exception:   # the connection is already gone
                    pass

    def find_address(self, text):
        """(latitude, longitude, ZIP code, matched address) for a street address from the US Census Bureau
        (logic.address_found), False when it found no match, or None when it did not answer."""
        data = self.get_json(logic.address_url(text), timeout=12)
        if data is None:
            return None
        return logic.address_found(data) or False

    # ---------- weather ----------

    def weather(self, lat, lon):
        """The local weather from the National Weather Service (see logic.weather_info), or None when it did not
        answer. The forecast office and the nearest weather station are looked up once a day."""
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
            self.wx_town = logic.town_name(props.get('relativeLocation'))
            self.wx_place, self.wx_station = (fc, st, self.zone, now + 86400), None
        if self.wx_station is None:
            ids = self._station_ids(self.wx_place[1], 1)
            sid = ids[0] if ids else None
            if not sid:
                return None
            self.wx_station = WEATHER + 'stations/%s/observations/latest' % sid
        obs = self.get_json(self.wx_station)
        fc = self.get_json(self.wx_place[0], timeout=12)
        periods = None
        if isinstance(fc, dict) and isinstance(fc.get('properties'), dict):
            periods = fc['properties'].get('periods')
        fc = None
        utc = self.utc()
        day = True if utc is None else 7 <= logic.local_hour(utc, self.zone) < 18
        info = logic.weather_info(obs, periods, day)
        if isinstance(info, dict) and self.wx_town:
            info['town'] = self.wx_town
        return info

    def city_weather(self, places):
        """Ask after one weather city's weather, in turn (logic.city_places), every few seconds until each has
        answered once and then at most every CITY_EVERY seconds; returns what is known so far (key: (temperature,
        picture)). A city typed as a ZIP code has its station, time zone and name looked up the first time."""
        now = seconds()
        if not places:
            return {}
        quick = self.city_turn < 3 * len(places) and not all(p['key'] in self.cities for p in places)
        every = CITY_FIRST if quick else CITY_EVERY
        if now - self.city_asked >= every:
            self.city_asked = now
            place = places[self.city_turn % len(places)]
            self.city_turn += 1
            key = place['key']
            if place['station'] is None and not self._find_station(place):
                self.city_notes[key] = 'its weather station not found yet' + (' (%s)' % self.why if self.why else '')
                return self.cities
            got = logic.city_reading(self.get_json(WEATHER + 'stations/%s/observations/latest' % place['station']),
                                     self.utc(), place['zone'])
            if got is not None:
                self.cities[key] = got
                self.city_notes.pop(key, None)
            else:
                self.city_notes[key] = ('station %s gave no temperature' % place['station'] +
                                        (' (%s)' % self.why if self.why else ''))
                more = place.get('stations') or []
                if place['station'] in more and len(more) > 1:
                    # the nearest station sent nothing usable: the next nearest is asked next time
                    place['station'] = more[(more.index(place['station']) + 1) % len(more)]
        return self.cities

    def _find_station(self, place):
        """Fill in a ZIP code city's nearest station, time zone and town name from the Weather Service."""
        pts = self.get_json(WEATHER + 'points/%.4f,%.4f' % (place['lat'], place['lon']))
        props = pts.get('properties') if isinstance(pts, dict) else None
        if not isinstance(props, dict) or not _ours(props.get('observationStations')):
            return False
        if isinstance(props.get('timeZone'), str):
            place['zone'] = props['timeZone']
        town = props.get('relativeLocation')
        town = town.get('properties') if isinstance(town, dict) else None
        if isinstance(town, dict) and isinstance(town.get('city'), str):
            name = logic._text_words(town['city'])[:16]
            if name:
                place['name'] = name
        stations, pts, props = props['observationStations'], None, None
        ids = self._station_ids(stations)
        if ids:
            place['stations'], place['station'] = ids, ids[0]
            return True
        return False

    def _station_ids(self, url, most=3):
        """The nearest few weather station ids from a Weather Service stations list, read a piece at a time
        (logic.StationIds), or [] when it did not answer."""
        r = None
        self.status, self.wait = 0, 0
        try:
            r = self._ask('GET', url, None, 8)
            self._note_date(r)
            self.why, self.ok_at = '', seconds()
            if self._refused(r):
                return []
            reader = logic.StationIds(most)
            while len(reader.ids) < most:
                data = r.read(1024)
                if not data:
                    break
                reader.feed(data)
            return reader.ids
        except (OSError, ValueError, MemoryError, IndexError) as e:
            self.why = logic.fail_words(e)
            if self.why == 'Out of memory' and self.on_memory is not None:
                self.on_memory()
            return []
        finally:
            if r is not None:
                try:
                    r.close()
                except Exception:   # the connection is already gone
                    pass


def _ours(url):
    """Only follow addresses on the Weather Service's own site."""
    return isinstance(url, str) and url.startswith(WEATHER) and len(url) < 200 and ' ' not in url
