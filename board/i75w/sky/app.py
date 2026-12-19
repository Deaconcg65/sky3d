# The board's program, started by main.py. Shows the flights near it in turns with the weather and the clock, and a
# flight overhead takes over the screen until it has passed. Serves the settings page on the home Wi-Fi, and shows
# how to reach it when button A is pressed. Once an hour it asks for a new version of its files (see
# sky/updater.py). See board/i75w/README.md in the repository.
import gc
import os
import socket
import time

import machine

from interstate75 import Interstate75


def early_panels(path='/panel.txt'):
    """The panels' driver, made before anything else: it needs two blocks of 32 KB in one piece each, and once the
    board has read its program the memory is broken up too much to find them (Chris, December 18: version 1.3.1 would
    not start, MemoryError allocating 32768 bytes). Reads /panel.txt the way sky/screen.py's panel_settings does."""
    try:
        with open(path) as f:
            words = f.read().lower().split()
    except (OSError, ValueError):
        words = []
    chip = words[0] if words and words[0] in ('generic', 'fm6126a') else 'generic'
    order = words[1] if len(words) > 1 and words[1] in ('rgb', 'rbg', 'grb', 'gbr', 'brg', 'bgr') else 'rgb'
    return Interstate75(display=Interstate75.DISPLAY_INTERSTATE75_128X64,
                        panel_type=Interstate75.PANEL_FM6126A if chip == 'fm6126a' else Interstate75.PANEL_GENERIC,
                        color_order=getattr(Interstate75, 'COLOR_ORDER_' + order.upper()))


gc.collect()
panels = early_panels()
gc.collect()
from sky import logic   # noqa: E402  (after the panels: see early_panels)
gc.collect()
from sky import store, updater, web   # noqa: E402
gc.collect()
from sky.screen import Screen, WHITE, GREY, AMBER   # noqa: E402
gc.collect()

FLIGHTS_EVERY = 10          # seconds between asks for flights
WEATHER_EVERY = 15 * 60
WEATHER_RETRY = 60          # after the local weather did not answer
UPDATE_EVERY = 60 * 60
CARD_TURN = 3               # the line along the bottom of a flight card takes its next turn every 3 seconds
HEALTHY = 10 * 60           # after an update, this long running means the new version works
ADDRESS_SECONDS = 45        # how long button A shows the settings address: the code to scan, then the words
ADDRESS_CODE = 30           # how much of that is the code
STARTUP_ADDRESS = 60        # how long it shows once the board has joined the Wi-Fi
STARTUP_CODE = 45           # and how much of that is the code
STARTUP_LATEST = 90         # shown by then even if the time or the first look for flights and weather has not come
STUCK_NOTE = 120            # no answer from the internet this long: the clock says why in small letters
STUCK_RESTART = 300         # and this long with a memory or secure-link failure: the board restarts, which clears it


def ms():
    """A clock in thousandths of a second, for smooth scrolling (the board's ticks; whole seconds elsewhere)."""
    if hasattr(time, 'ticks_ms'):
        return time.ticks_ms()
    return int(time.time() * 1000)


def ms_since(start):
    if hasattr(time, 'ticks_diff'):
        return time.ticks_diff(time.ticks_ms(), start)
    return ms() - start


def view_is(view, cut=False):
    """Note which screen is about to be drawn: a different one from last time comes in with a transition."""
    global last_view
    if view != last_view:
        screen.change(cut)
        last_view = view


def wrap(text, width=20, most=3):
    """Words split into lines of about width letters, for the full-width pages."""
    lines, now = [], ''
    for word in (text or '').split():
        if now and len(now) + 1 + len(word) > width:
            lines.append(now)
            now = word
        else:
            now = (now + ' ' + word) if now else word
    if now:
        lines.append(now)
    return lines[:most]


screen = Screen(panels)
screen.led(0, 0, 0)
setup_asked = screen.button('A')
screen.waiting('Starting', 'v' + logic.RELEASE)
config = store.load_config()
# 1.5.8: no slides or wipes, whatever is saved: their two screen copies (64 KB) are the largest single use of the
# board's memory, and 1.5.x ran out of it (Dec 19: "Out of Memory" again, and the settings page would not open)
screen.wipes, screen.no_buffers = False, True
flip = logic.flip_on(config)           # the flip clock in place of the plain one
routes_on = logic.routes_on(config)   # where each flight is from and going, on its card

if config is None or setup_asked:
    from sky import setup
    setup.run(screen, config)

from sky.net import Net, seconds   # noqa: E402  (setup mode does not need the internet code)

net = Net()
screen.waiting('Joining Wi-Fi', config['ssid'])
tries = 0
while not net.connect(config['ssid'], config['password'], tick=screen.spin):
    tries += 1
    if config.get('fresh') and tries >= 4:
        # the settings were just typed and do not work: back to setup, so the phone can fix them
        from sky import setup
        setup.run(screen, config, "Couldn't join that Wi-Fi. Check the name and password.")
    if not config.get('fresh') and tries >= logic.AWAY_TRIES:
        # the Wi-Fi that used to work is gone (the board has moved house) or its password changed: open setup by
        # itself, so a phone can give it the new one; with no phone it tries the saved Wi-Fi again in ten minutes
        from sky import setup
        why = net.why_not()
        setup.run(screen, config, logic.away_why(config['ssid'], why),
                  "Can't join Wi-Fi" if why == 'Wrong password' else "Can't find Wi-Fi",
                  logic.away_lines(config['ssid'], why), logic.AWAY_RETRY)
    screen.page("Can't join Wi-Fi", [net.why_not(), 'Trying again soon', 'Hold A + replug: setup'], AMBER)
    time.sleep(20)
    screen.waiting('Joining Wi-Fi', config['ssid'])
if config.get('fresh'):
    config['fresh'] = False
    try:
        store.save_config(config)
    except OSError:
        pass

if isinstance(config.get('look_up'), str):
    # an address typed on the settings page: look it up once, now the board is on the internet
    screen.waiting('Finding', 'your address')
    found = net.find_address(config['look_up'])
    if found is not None:
        logic.take_address(config, found, store.zip_place)    # an address in another ZIP code moves the board there
        try:
            store.save_config(config)
        except OSError:
            pass
    # no answer: the ZIP's middle for now, and another try at the next start

if logic.team_names(config) and logic.saved_teams(config) is None:
    # baseball teams typed on the settings page: found once by name, now the board is on the internet
    screen.waiting('Finding', 'your teams')
    got = net.find_teams(logic.team_names(config), logic.score_levels(config))
    if got is not None:
        config['team_ids'], config['teams_missed'] = got
        config['teams_for'] = [logic.team_names(config), logic.mlb_on(config)]
        try:
            store.save_config(config)
        except OSError:
            pass
    # no answer: no scores for now, and another try at the next start

lat, lon = config['lat'], config['lon']
antenna = config.get('antenna', '')
follows = [cs for cs in config.get('follow', []) if isinstance(cs, str) and logic.follow_callsign(cs) == cs][:3]
followed = []
chosen = logic.board_settings(config)
overhead = logic.Overhead(chosen['overhead_seconds'])
turns = logic.Rotation(chosen['card_seconds'], chosen['screen_seconds'])
turns.allowed = logic.allowed_kinds(config)
planes, planes_at = [], -999
weather, weather_at = None, -999
msgs = logic.messages(config)          # the owner's messages, such as a birthday, each shown on its days
cities = {}
places = logic.city_places(logic.city_list(config), store.zip_place)
turns.city_count = 0
my_teams = logic.saved_teams(config) or []
scores = []
scores_from = None   # when the scores screen came up, in thousandths of a second, for its scroll
holiday_from = None  # when the holiday scene started, in thousandths of a second
city_from = None     # how far the cities screen has scrolled, in thousandths of a second of drawing
city_still = None    # when its last burst of scrolling ended, so the screen gets back the time it stood still
city_lost = 0        # thousandths of a second still to give back
pressed_a = False    # button A was pressed while the cities scrolled
topic = logic.alert_topic(config)      # the owner's ntfy.sh topic for phone alerts ('' for none)
alerts_at = 0        # when to look next for alerts to send (an update taken back, the board's own restarts)


def read_text(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


def note_restart():
    """Count a restart the board makes itself for memory, for the next alert (at most one a day), and for an update
    on its first day (updater.count_restart)."""
    try:
        try:
            updater.count_restart(net.utc())
        except TypeError:
            updater.count_restart()       # the updater of 1.5.3, if it is the one on the board (Codex, Dec 19)
    except Exception:   # an older updater has none, and nothing here may stop the restart
        pass
    try:
        n, day = logic.restart_note(read_text(logic.RESTARTS))
        with open(logic.RESTARTS, 'w') as f:
            f.write('%d %d\n' % (n + 1, day))
    except Exception:   # nothing here may stop the restart
        pass


def send_alerts():
    """Tell the owner's phone what the board did on its own: an update taken back, restarts for memory, and on a
    new topic that alerts work. Returns True when nothing is left to send."""
    utc = net.utc()
    why = read_text(logic.TAKEN_BACK)
    taken = why is not None
    n, last = logic.restart_note(read_text(logic.RESTARTS))
    if taken:
        web.alert_status = ('An update did not start right and was taken back; the board is on v%s.' %
                            logic.RELEASE)
    if not topic:
        return True
    day = utc // 86400 if utc is not None else 0
    restarts = logic.restarts_due(n, last, utc)     # the restarts wait for the date: one alert a day
    tested = config.get('alert_tested') == topic
    back = ((updater.load_manifest('/manifest.refused').get('release') or ''), logic.RELEASE,
            why.strip()) if taken else None
    for title, words in logic.alert_words(net.wx_town or ('ZIP ' + config.get('zip', '')), back, restarts, tested):
        if not net.alert(topic, title, words):
            return False
    if taken:
        try:
            os.remove(logic.TAKEN_BACK)
        except OSError:
            pass
    if restarts:
        with open(logic.RESTARTS, 'w') as f:
            f.write('0 %d\n' % day)
    if not tested:
        config['alert_tested'] = topic
        try:
            store.save_config(config)
        except OSError:
            pass
    web.alert_status = 'Alerts go to your phone (ntfy topic set).'
    return not n or (restarts == n and day)


def open_server():
    """The settings page on the home Wi-Fi: a socket on port 80 that never waits. None if it cannot be opened."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(socket.getaddrinfo('0.0.0.0', 80)[0][-1])
        sock.listen(4)       # Safari opens a spare connection or two beside the one it asks on
        sock.settimeout(0)
        return sock
    except OSError:
        return None


def show_address(page):
    """How to reach the settings page: a code to scan, then the words."""
    ip = net.address()
    if page == 0 and ip:
        # in capitals the address makes the smallest code (the alphanumeric kind), so its squares can be bigger
        screen.code_page('HTTP://%s' % ip, ['Settings:', 'scan, or', 'type', ip, 'in a browser'], 'Settings')
    else:
        screen.page('Settings', ['On your phone, on the', 'same Wi-Fi, open', web.NAME + '.local',
                                 ('or ' + ip) if ip else ''], WHITE, GREY)


server = open_server()
token = web.new_token(os.urandom(8))
update_at = seconds() + 120          # the first look for an update, two minutes after start
failures = 0
was_overhead = False
last_view = None     # which screen is up, so a new one comes in with a transition (screen.change)
started = seconds()
trial_open = updater.update_on_trial()
trial_at = 0         # when to look at the update's trial next
# The settings code shows once the board is ready to answer a phone (it has the time and has looked for flights and
# weather once): Chris, December 18, scanned it while the board was still starting up and the page did not load.
address_until = code_until = 0
code_ready = False      # the startup code has been shown
pages_seen = web.pages_shown   # phones that had opened the settings page, last time the board looked (web.pages_shown)


web.find_address, web.zip_nearest = net.find_address, store.zip_nearest   # a typed spot is checked as it is saved


def serve_settings():
    """Answer the phones asking for the settings page, if any are (a few connections at most each time). A save is
    kept and the board restarts with it. Called each time round and before each ask of the internet, so a phone is
    answered within a few seconds even while the board is busy."""
    if server is None:
        return
    web.route_status = logic.route_words(net.route_tries, routes_on)
    web.flight_source = net.source or ''
    web.city_status = logic.city_words(places, cities, net.city_notes)
    web.city_names = {p['key']: p['name'] for p in places if p.get('name') and p['name'] != p['key']}
    web.internet_status = logic.internet_words(net.why, seconds() - net.ok_at) + \
        (' Free memory: %d KB.' % (gc.mem_free() // 1024) if hasattr(gc, 'mem_free') else '') + \
        ' Board version: v' + logic.RELEASE + '.'
    choice = None
    for _ in range(4):
        choice = web.serve_one(server, [], config, store.zip_place, token, True, web.home_hosts(net.address()), 2)
        if choice is not None or not web.last_accepted:
            break
    if choice is None:
        return
    try:
        store.save_config(choice)
    except OSError:
        screen.show("Can't save settings", 'Try again', AMBER)
        time.sleep(5)
        return
    screen.waiting('Saved', 'Restarting')
    screen.spin_for(2)
    machine.reset()

def message_moment():
    """The first seconds after midnight of a message's first day, when it has fireworks: the fireworks and the
    confetti fly, with more of them, on the screen alone (logic.message_takeover)."""
    start = ms()
    shown = logic.holiday_info('message', net.utc(), net.zone, msgs)
    while logic.message_takeover(msgs, net.utc(), net.zone) is not None:
        view_is(('message', len(shown)), cut=True)
        screen.message(ms_since(start), shown, burst=True)
        time.sleep(0.04)


def celebrate():
    """New Year's midnight: the countdown, then the champagne and confetti, on the screen alone for about a
    minute (logic.new_year_takeover)."""
    party_from, year = None, 0
    while True:
        utc = net.utc()
        step = logic.new_year_takeover(utc, net.zone)
        if step is None or step[0] == 'quiet':
            return
        if step[0] == 'count':
            view_is(('count', step[1]), cut=True)
            screen.countdown(step[1], ms())
        else:
            if party_from is None:
                party_from, year = ms(), logic.local_year(utc, net.zone)
            view_is(('party', year), cut=True)
            screen.new_year(ms_since(party_from), year)
        time.sleep(0.04)


net.between = serve_settings
net.on_memory = screen.drop_buffers   # the transitions give way when the internet needs their memory
web.on_memory = screen.drop_buffers   # and when the settings page does
screen.allow_buffers = False          # and wait for the first weather answer before taking it

while True:
    try:
        now = seconds()
        serve_settings()
        if web.pages_shown != pages_seen:
            pages_seen = web.pages_shown
            address_until = code_until = 0       # a phone has the page: the code has done its job
        if (not code_ready and net.utc() is not None and planes_at > 0 and weather_at > 0) or \
                (not code_ready and now - started > STARTUP_LATEST):
            code_ready = True                    # ready to answer a phone: the code to scan, then the words
            address_until, code_until = now + STARTUP_ADDRESS, now + STARTUP_CODE
        nye = logic.new_year_takeover(net.utc(), net.zone) if logic.holidays_on(config) else None
        if nye is not None and nye[0] != 'quiet':
            celebrate()
            turns.restart()
            continue
        if logic.holidays_on(config) and logic.message_takeover(msgs, net.utc(), net.zone) is not None:
            message_moment()
            turns.restart()
            continue
        quiet = nye is not None    # just before the countdown: nothing asked of the internet, so nothing holds it up
        if screen.button('A') or pressed_a:
            pressed_a = False
            address_until = now + ADDRESS_SECONDS
            code_until = now + ADDRESS_CODE
        if not quiet and now - planes_at >= FLIGHTS_EVERY:
            net.hold = overhead.plane['hex'] if overhead.plane else None
            got = net.planes(lat, lon, antenna, chosen['range_miles'], chosen['max_planes'])
            planes_at = now
            if got is not None:
                planes, failures = got, 0
            else:
                failures += 1
            if failures >= 6:
                planes = []          # a minute with no answer: stop showing flights that may have gone
            if not net.connect(config['ssid'], config['password'], timeout=10):
                screen.show("Can't reach Wi-Fi", 'Trying again', AMBER)
        if follows and not quiet:
            followed = net.follow(lat, lon, follows)
        scrolling = city_from is not None     # the weather cities are going by: only flights are asked meanwhile
        if not quiet and not scrolling and now - weather_at >= WEATHER_EVERY:
            weather_at = now
            w = net.weather(lat, lon)
            if w is not None:
                weather = w
                screen.allow_buffers = True      # the internet answers: the transitions may have their memory now
            else:
                weather_at = now - WEATHER_EVERY + WEATHER_RETRY   # no answer: try again in a minute
        if not quiet and not scrolling:
            cities = net.city_weather(places)
        city_list = logic.city_rows(cities, places)
        turns.city_count = len(city_list)
        if my_teams and 'scores' in turns.allowed and not quiet:
            scores = net.scores(my_teams, net.zone)
            turns.score_count = len(scores)
        if now >= update_at and not quiet:
            update_at = now + UPDATE_EVERY
            gc.collect()
            if updater.check():
                screen.waiting('Updated', 'Restarting')
                screen.spin_for(2)
                machine.reset()
        if alerts_at is not None and now >= alerts_at and not quiet and net.answered:   # once the internet answers
            alerts_at = None if send_alerts() else now + 600
        if net.utc() is None:
            net.clock_from_ntp()     # no web server has answered yet: ask a time server
        quiet_for = now - net.ok_at
        if net.why in logic.MEMORY_WORDS and quiet_for > STUCK_RESTART and not quiet:
            screen.waiting('Restarting', net.why)   # the board's memory is too broken up to reach the internet
            screen.spin_for(2)
            note_restart()
            machine.reset()
        stuck = net.why if net.why and quiet_for > STUCK_NOTE else ''
        utc = net.utc()
        if utc is not None:
            hour = logic.local_hour(utc, net.zone)
            screen.night(hour >= 23 or hour < 6)

        shown = logic.nearby(planes, chosen['range_miles'], chosen['max_planes'])
        over = overhead.update(now, planes)
        near = set(p['hex'] for p in shown)
        far = [p for p in followed if p['hex'] not in near]   # a followed flight that is nearby shows as nearby
        if not quiet and routes_on and not scrolling:
            net.ask_routes(([over] if over else []) + shown + far)
        phase = now // CARD_TURN
        on_cities = on_holiday = on_scores = False
        if now < address_until:
            view_is(('address', now < code_until), cut=True)   # straight on, so a camera reads it at once
            show_address(0 if now < code_until else 1)
        elif over:
            # a flight that has just come overhead goes up at once, with no transition to wait through
            view_is(('over', over['hex']), cut=not was_overhead)
            lines, under, climb = logic.card(over, net.leg(over) if routes_on else None, phase)
            flash = now - overhead.since < 3 and now % 2 == 0
            screen.flight(logic.badge_of(over), lines, under, climb, logic.colour_of(over), flash)
            was_overhead = True
        else:
            if was_overhead:
                turns.restart()
                was_overhead = False
            have = []
            if weather is not None and (weather['temp'] is not None or weather['high'] is not None or
                                        weather['low'] is not None):
                have.append('weather')
            if weather is not None and weather['days']:
                have.append('forecast')
            if cities:
                have.append('cities')
            if scores:
                have.append('scores')
            scene = logic.holiday_of(utc, net.zone, msgs) if logic.holidays_on(config) else ''
            if scene:
                have.append('holiday')
                if scene == 'christmas' and logic.santa_time(utc, net.zone):
                    have.append('santa')
            kind, i = turns.frame(now, shown, have, far)
            p = turns.plane_now(planes + far) if kind in ('flight', 'follow') else None
            view_is((kind, p['hex']) if p else (kind, i))
            if p:
                lines, under, climb = logic.card(p, net.leg(p) if routes_on else None, phase)
                # a followed flight's number shows in amber, a nearby one's in its airline's colour
                screen.flight(logic.badge_of(p), lines, under, climb, AMBER if kind == 'follow' else logic.colour_of(p))
            elif kind == 'weather':
                screen.weather_now(weather)
            elif kind == 'forecast':
                screen.forecast(weather['days'])
            elif kind == 'cities':
                # up to three seconds of smooth scrolling each time round the loop (Dec 19: "a little jumpy", then
                # "still slow/jumpy"), with nothing but flights asked of the internet while the list goes by. The
                # scroll's own clock runs only while it is drawn, so a wait pauses the list instead of jumping it
                on_cities = True
                if city_from is None:
                    city_from, city_still = 0, None
                if city_still is not None and len(city_list) > logic.CITIES_SHOWN:
                    lost = ms_since(city_still) + city_lost   # the time the list stood still since the last burst
                    turns.extend(lost // 1000)
                    city_lost = lost % 1000
                began = ms()
                while True:
                    shown_ms = city_from + ms_since(began)
                    screen.cities(city_list, logic.city_scroll(len(city_list), shown_ms))
                    if ms_since(began) >= 3000 or len(city_list) <= logic.CITIES_SHOWN:
                        break
                    if screen.button('A'):
                        pressed_a = True        # a press during the scroll still brings up the settings address
                        break
                    time.sleep(0.03)
                city_from = shown_ms
                city_still = ms()
            elif kind == 'scores':
                on_scores = True
                if scores_from is None:
                    scores_from = ms()
                screen.scores(scores, logic.city_scroll(len(scores), ms_since(scores_from)))
            elif kind == 'holiday':
                # about a second of the scene's frames each time round the loop, so it moves smoothly while the
                # board still answers the phone and looks for flights in between
                on_holiday = True
                if holiday_from is None:
                    holiday_from = ms()
                stop = ms_since(holiday_from) + 900
                while ms_since(holiday_from) < stop:
                    screen.holiday(scene, ms_since(holiday_from), logic.holiday_info(scene, utc, net.zone, msgs))
                    time.sleep(0.04)
            elif kind == 'santa':
                lines, under, climb = logic.santa_card(phase)
                screen.flight(('', 0, '@sleigh'), lines, under, climb, 0xe23b3b)
            else:
                if utc is None:
                    screen.waiting('Waiting for', net.why or 'the time')   # why the internet hasn't answered
                    screen.spin()
                else:
                    a, b = logic.clock_lines(utc, net.zone)
                    (screen.flip_clock if flip else screen.clock)(a, b, stuck)
        if not on_cities:
            city_from = None
        if not on_holiday:
            holiday_from = None
        if not on_scores:
            scores_from = None
        if trial_open and now >= trial_at and (now - started >= HEALTHY or net.utc() is not None):
            # past its first ten minutes, an update stays on trial for its first day: three restarts for memory in
            # that day and startup.py takes it back (Chris, December 19: "Add it now"). A day already over is
            # finished as soon as the time is known. An updater from before this (it only changes over USB) has no
            # first day: the update is kept after ten minutes, as it was then (Codex, December 19)
            trial_at = now + 60
            if not hasattr(updater, 'trial_day'):
                if now - started >= HEALTHY:
                    updater.update_worked()
                    trial_open = False
            else:
                if now - started >= HEALTHY:
                    updater.update_started()
                if updater.trial_day(net.utc()):
                    updater.update_worked()
                    trial_open = False
        gc.collect()
        time.sleep(0.2)
    except MemoryError:
        note_restart()
        machine.reset()
    except Exception as e:   # anything unexpected: show it briefly, then carry on
        screen.page('Oops, retrying', wrap(str(e), 20, 2), AMBER)
        time.sleep(5)
