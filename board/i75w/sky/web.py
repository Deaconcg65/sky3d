# The settings page the board shows a phone. Only plain sockets are used, so this file also runs on a computer for the
# checks in tools/board_i75w_test.py. The board serves it in setup mode on its own Wi-Fi network (at
# http://192.168.4.1, and the page opens by itself when a phone joins), and once it is on the home Wi-Fi at
# http://skypuppy3d.local or its address, which it shows when button A is pressed.
import gc

from sky import logic

MOST_HEADERS = 2048
MOST_BODY = 4096
NAME = 'skypuppy3d'                 # the board's name on the home network: http://skypuppy3d.local
SETUP_NETWORK = 'skypuppy3d-setup'
SETUP_ADDRESS = '192.168.4.1'
route_status = ''                    # how the board's last look for flights' routes went (set by sky/app.py)
flight_source = ''                   # the flight network the board is reading now (set by sky/app.py)
internet_status = ''                 # how the board's asks of the internet are going (set by sky/app.py)
city_status = ''                     # which weather cities have no reading yet, and why (set by sky/app.py)
alert_status = ''                    # an update taken back, or that alerts go to the phone (set by sky/app.py)
pages_shown = 0                      # how many times a phone has opened the settings page since the board started
last_accepted = False                # whether serve_one found a phone waiting, the last time it looked
# The data the board shows and where it comes from, under every tab of the settings page (on the board itself until
# December 18, when Chris found that screen too hard to read)
CREDITS = ('Flights from airplanes.live, adsb.lol and adsb.fi (opendata.adsb.fi). Where flights are from and going: '
           'adsb.im and adsb.lol. Weather from the National Weather Service. Baseball scores from MLB\'s free stats '
           'service, for personal use.')
APP_NAME = 'SkyPuppy3D'                # the name under the icon when the page is added to a phone's home screen
ICON_FILE = '/brand/icon.bin'        # that icon, 180 by 180, from Chris's SkyPuppy3D logo (a PNG, named .bin because the updater only takes .py, .mpy, .json, .bin and .txt; served at /icon.png)
MANIFEST = ('{"name":"SkyPuppy3D","short_name":"SkyPuppy3D","start_url":"/","display":"standalone",'
            '"background_color":"#0b1320","theme_color":"#0b1320",'
            '"icons":[{"src":"/icon.png","sizes":"180x180","type":"image/png"}]}')

STYLE = ('body{font-family:-apple-system,Helvetica,Arial,sans-serif;margin:0;padding:20px;background:#0b1320;'
         'color:#e8eef7}h1{font-size:22px;margin:0 0 6px}p,li{color:#9fb0c8;line-height:1.4}label{display:block;'
         'margin:16px 0 6px;font-weight:600}input,select,textarea{width:100%;box-sizing:border-box;font-size:18px;padding:10px;'
         'border-radius:8px;border:1px solid #33445c;background:#111c2e;color:#e8eef7}button{margin-top:22px;'
         'width:100%;font-size:18px;padding:12px;border:0;border-radius:8px;background:#3b82f6;color:#fff}'
         '.err{background:#4a1d1d;color:#ffd7d7;padding:10px;border-radius:8px}.small{font-size:13px}'
         '.tab{display:none}.tabs{display:flex;gap:6px;margin:14px 0 4px}.tabs label{flex:1;text-align:center;'
         'margin:0;padding:10px 0;border-radius:8px;background:#111c2e;border:1px solid #33445c;font-weight:600}'
         '.pane{display:none}#t1:checked~.tabs .l1,#t2:checked~.tabs .l2,#t3:checked~.tabs .l3,#t4:checked~.tabs .l4{'
         'background:#3b82f6;border-color:#3b82f6}#t1:checked~form .p1,#t2:checked~form .p2,#t3:checked~.p3,'
         '#t4:checked~form .p4{display:block}.check{display:flex;align-items:center;gap:10px;margin:10px 0;'
         'font-weight:400}.check input{width:22px;height:22px;margin:0}'
         '.row{display:flex;gap:10px}.row div{flex:1}b{color:#e8eef7}.wait{display:block;margin:24px auto 8px}'
         '.step{color:#7fb2e5;font-size:14px;font-weight:600;margin:18px 0 0}.big{font-size:17px}'
         'label.go{display:block;text-align:center;margin-top:22px;font-size:20px;padding:14px;border-radius:10px;'
         'background:#3b82f6;color:#fff}label.back{display:block;text-align:center;margin-top:10px;'
         'font-weight:400;color:#9fb0c8}.go+.back{margin-top:12px}button.go{font-size:20px;padding:14px}'
         '#w1:checked~form .q1,#w2:checked~form .q2,#w3:checked~form .q3,#w4:checked~form .q4{display:block}'
         'a{color:#7fb2e5}.cz{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:center;margin:6px 0}'
         '.cz select{flex:3;min-width:0}.cz input{flex:2;min-width:0}'
         '.cz select:not(:has(option[value=zip]:checked))+input{display:none}'
         '.zn{flex-basis:100%;font-size:14px;color:#9fb0c8;padding-left:4px}')

# The SkyPuppy3D puppy, with the white ball going round its orange-red collar when it moves (the waiting spinner).
COLLAR_BACK = 'M86.56 61.75A36.8 9.14 0 0 0 13 61.75'
COLLAR_FRONT = 'M13 61.75A36.8 9.14 0 0 0 86.56 61.75'
COLLAR_LOOP = 'M86.56 61.75A36.8 9.14 0 0 1 13 61.75A36.8 9.14 0 0 1 86.56 61.75'


def _ball(front):
    shown = ("<animate attributeName='opacity' values='1;0' keyTimes='0;0.5' dur='1.2s' calcMode='discrete' "
             "repeatCount='indefinite'/>" if front else '')
    return ("<circle r='3.4' fill='#f6f1e7'>%s<animateMotion dur='1.2s' repeatCount='indefinite' path='%s'/>"
            "</circle>" % (shown, COLLAR_LOOP))


def _puppy_svg(size, moving=False, extra=''):
    return ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100' width='%d' height='%d'%s>"
            "<circle cx='50' cy='50' r='50' fill='#16304f'/>"
            "<path d='%s' fill='none' stroke='#c4562e' stroke-width='3'/>%s"
            "<ellipse cx='21' cy='38.5' rx='18' ry='10' fill='#7fb2e5' transform='rotate(-10 21 38.5)'/>"
            "<ellipse cx='79' cy='38.5' rx='18' ry='10' fill='#7fb2e5' transform='rotate(10 79 38.5)'/>"
            "<ellipse cx='49.6' cy='43.7' rx='19.5' ry='18.5' fill='#f6f1e7'/>"
            "<circle cx='57' cy='42.3' r='6' fill='#7fb2e5'/>"
            "<circle cx='42.5' cy='42.5' r='2.8' fill='#16304f'/><circle cx='57' cy='42.3' r='2.8' fill='#16304f'/>"
            "<path d='M46.4 49.4h6.4l-3.2 3.4z' fill='#16304f'/>"
            "<path d='M45 56.2q4.6 3 9.2 0' fill='none' stroke='#16304f' stroke-width='1.6' stroke-linecap='round'/>"
            "<path d='%s' fill='none' stroke='#ff7a45' stroke-width='3'/>%s</svg>"
            % (size, size, extra, COLLAR_BACK, _ball(False) if moving else '', COLLAR_FRONT,
               _ball(True) if moving else "<circle cx='86.56' cy='61.75' r='3.4' fill='#f6f1e7'/>"))


SPINNER = _puppy_svg(96, True, " class='wait' role='img' aria-label='Working'")


def page_parts(title, parts):
    """A whole page as its pieces, to send one at a time (send_parts) without ever joining them: the settings page
    grew to about 17 KB, and building it as one text ran the board short of memory (Dec 19: the page stopped
    opening). The pieces are those of page()."""
    head = page(title, '\x00').split('\x00')
    return [head[0]] + parts + [head[1]]


def page(title, inner):
    """A whole page. Its head lets a phone keep it on the home screen as the SkyPuppy3D app: the browser's Add
    to Home Screen, gives Chris's SkyPuppy3D icon, and the page then opens full screen like an app."""
    return ('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width,initial-scale=1"><title>' + logic.escape(title) + '</title>'
            '<link rel="manifest" href="/manifest.webmanifest"><link rel="apple-touch-icon" href="/icon.png">'
            '<meta name="apple-mobile-web-app-capable" content="yes">'
            '<meta name="mobile-web-app-capable" content="yes">'
            '<meta name="apple-mobile-web-app-title" content="' + APP_NAME + '">'
            '<meta name="apple-mobile-web-app-status-bar-style" content="black">'
            '<meta name="theme-color" content="#0b1320"><style>' + STYLE +
            '</style></head><body>' + inner + '</body></html>')


def _number(field, label, value, limits, unit):
    return ('<div><label for="%s">%s</label><input id="%s" name="%s" inputmode="numeric" maxlength="3" value="%s" '
            'placeholder="%d to %d"><p class="small">%s</p></div>' % (field, label, field, field, value, limits[0],
                                                                      limits[1], unit))


def _onoff(field, label, value, on_words, off_words):
    opts = ''.join('<option value="%s"%s>%s</option>' % (v, ' selected' if v == value else '', words)
                   for v, words in (('on', on_words), ('off', off_words)))
    return '<div><label for="%s">%s</label><select id="%s" name="%s">%s</select></div>' % (field, label, field, field,
                                                                                         opts)


def _wipes(value):
    """The choice of transitions between screens: on (slides, wipes and plain swaps, at random) or off."""
    return _onoff('wipes', 'Changing screens', value, 'Slides and wipes', 'Plain swap')


# Set by the board: find_address looks a street address up with the Census Bureau while the phone waits (on the home
# network, where the board has the internet), and zip_nearest finds the ZIP code nearest a latitude and longitude.
# Without them (tests, or the setup network for an address) an address is looked up at the next start instead.
find_address = None
zip_nearest = None
city_names = {}       # a weather city's ZIP code: the town the Weather Service names for it (set by sky/app.py)
on_memory = None      # set by sky/app.py: frees the screen copies when the page cannot be built for lack of memory
error_tab = ''        # the settings tab the last refused save was about ('t4', the Apps tab), so the page opens there


def spot_note(old):
    """A line under the exact spot box saying where the board is now, so a save shows what took."""
    where = logic.place_words(old)
    at = (' The board is at ' + where + '.') if where else ''
    if old.get('look_up'):
        return ('The board looks this address up the next time it starts on your Wi-Fi. Until then it uses the '
                'middle of the ZIP code.' + at)
    if old.get('spot_missed'):
        return ('The board could not find that address, so it uses the middle of the ZIP code. Check the address '
                '(street, town, state), or type latitude and longitude instead.' + at)
    if old.get('exact'):
        moved = ''
        if old.get('moved_to'):
            moved = 'Moved to %s to match the %s. ' % (old['moved_to'], 'address' if old.get('spot_found') else
                                                      'latitude and longitude')
        return moved + 'The board is at ' + where + '.'
    return ('Without it the board uses the middle of the ZIP code. An address is looked up once with the US Census '
            'Bureau, then only the spot is kept.' + at)


def form_page(networks, old=None, error='', home=False, token='', typed=None, tab=''):
    """The settings page as one text (for checks; the board sends form_parts piece by piece)."""
    return ''.join(form_parts(networks, old, error, home, token, typed, tab))


def form_parts(networks, old=None, error='', home=False, token='', typed=None, tab=''):
    """The settings page, in four tabs. Flights: the ZIP code where the board hangs and, if wanted, an exact spot
    (a street address or latitude and longitude), how far out to show flights,
    how long a flight overhead stays and how long each screen shows, up to three flights to follow wherever they
    are, and a house antenna's address. Wi-Fi: the home network (picked from the networks the board can hear, or
    typed) and its password; an empty password keeps the saved one. Apps: which apps take turns, or the one to stay on,
    how long each shows and how screens change. Help: how to get back to this page later.

    old is the saved settings ({} the first time); typed is what the phone just sent, shown again with an error.
    home: the page is served on the home network (not the board's own setup network), so it opens on the Flights
    tab and shows the network the board is on. token is this start's secret, which a save must send back."""
    old = old if isinstance(old, dict) else {}
    typed = typed if isinstance(typed, dict) else {}
    nums = logic.board_settings(old)

    def val(field, saved):
        v = typed.get(field)
        return logic.escape(v if isinstance(v, str) else saved)

    saved = bool(old.get('ssid'))
    first = tab if (error and tab) else ('t1' if (home or saved) else 't2')
    follow = ', '.join(c for c in old.get('follow', []) if isinstance(c, str))
    out = ['<h1>' + APP_NAME + ' settings</h1>']
    if error:
        out.append('<p class="err">' + logic.escape(error) + '</p>')
    for t in ('t1', 't4', 't2', 't3'):
        out.append('<input class="tab" type="radio" name="tab" id="%s"%s>' % (t, ' checked' if t == first else ''))
    out.append('<div class="tabs"><label class="l1" for="t1">Flights</label><label class="l4" for="t4">Apps</label>'
              '<label class="l2" for="t2">Wi-Fi</label><label class="l3" for="t3">Help</label></div>')
    out.append('<form method="post" action="/save"><input type="hidden" name="t" value="%s">' % logic.escape(token))
    # ---- Flights ----
    out.append('<div class="pane p1"><label for="zip">ZIP code where the board is</label>'
              '<input id="zip" name="zip" inputmode="numeric" pattern="[0-9]{5}" maxlength="5" value="' +
              val('zip', old.get('zip', '')) + '">'
              '<label for="spot">Exact spot (optional): street address, or latitude, longitude</label>'
              '<input id="spot" name="spot" maxlength="100" placeholder="12 Main St, Redding CT  or  41.3012, -73.3834" '
              'value="' + val('spot', old.get('spot', '')) + '" autocomplete="off">'
              '<p class="small">Moving the board? A street address changes the ZIP code by itself; with latitude and '
              'longitude, change the ZIP code too. ' + logic.escape(spot_note(old)) + '</p><div class="row">' +
              _number('range', 'Show flights within', val('range', str(nums['range_miles'])), logic.RANGE_MILES,
                      'miles') +
              _number('planes', 'Flights to show', val('planes', str(nums['max_planes'])), logic.PLANES_LIMITS,
                      'the nearest ones') +
              '</div><div class="row">' +
              _number('overhead', 'Overhead flight stays', val('overhead', str(nums['overhead_seconds'])),
                      logic.OVERHEAD_LIMITS, 'seconds, at least') +
              _number('card', 'Each flight shows', val('card', str(nums['card_seconds'])), logic.CARD_LIMITS,
                      'seconds') +
              '</div>'
              '<input type="hidden" name="flights_form" value="1"><div class="row">' +
              _onoff('routes', 'Where each flight is from and going', val('routes', 'on' if logic.routes_on(old)
                                                                            else 'off'), 'Show it', "Don't show it") +
              '</div><p class="small">' + logic.escape(route_status or logic.route_words([], logic.routes_on(old))) +
              '</p>'
              '<label for="follow">Flights to follow, up to three (like DL1234, UA 455)</label>'
              '<input id="follow" name="follow" maxlength="40" placeholder="DL1234, UA455" value="' +
              val('follow', follow) + '" autocapitalize="characters" autocomplete="off">'
              '<p class="small">The board shows these wherever they are while they fly. For a flight run by a '
              'regional airline, type the callsign it flies under, such as EDV5012.</p>'
              '<label for="antenna">Your own antenna (leave empty if you have none)</label>'
              '<input id="antenna" name="antenna" maxlength="21" placeholder="192.168.1.20" value="' +
              val('antenna', old.get('antenna_typed', '')) + '" autocapitalize="none" autocomplete="off"></div>')
    # ---- Apps ----
    if typed.get('apps_form'):
        off = [k for k, _, _ in logic.APPS if typed.get('app_' + k) != 'on']
        stay = typed.get('stay', '')
    else:
        off, stay = logic.apps_off(old), logic.stay_app(old)
    out.append('<div class="pane p4"><input type="hidden" name="apps_form" value="1">' +
              ('<p class="err">' + logic.escape(error) + ' Nothing was saved yet.</p>' if error and tab == 't4' else '') +
              '<label>Apps that take turns on the board</label>')
    for key, name, _ in logic.APPS:
        out.append('<label class="check"><input type="checkbox" name="app_%s" value="on"%s>%s</label>' %
                  (key, '' if key in off else ' checked', name))
    out.append(_onoff('flip', 'Clock face', val('flip', 'on' if logic.flip_on(old) else 'off'), 'Flip clock',
                    'Plain clock'))
    choices = [('', 'Take turns')] + [(key, 'Only ' + name) for key, name, _ in logic.APPS]
    out.append('<label for="stay">Show</label><select id="stay" name="stay">' +
              ''.join('<option value="%s"%s>%s</option>' % (k, ' selected' if k == stay else '', w) for k, w in choices) +
              '</select><p class="small">A flight that comes overhead always takes the screen.</p>')
    # each part of the Apps tab goes out as its own piece, so no piece is large (Dec 19)
    out.append(_cities(typed_list(typed, 'cities', logic.city_list(old))))
    out.append(_teams(typed_list(typed, 'teams', logic.team_names(old)),
                      (typed.get('mlb') == 'on') if typed.get('apps_form') else logic.mlb_on(old), old))
    out.append(_messages(typed, old))
    out.append('<label for="alert_topic">Phone alerts: your ntfy topic (optional)</label>'
              '<input id="alert_topic" name="alert_topic" maxlength="64" autocomplete="off" autocapitalize="off" '
              'spellcheck="false" placeholder="skypuppy3d-..." value="' + val('alert_topic', logic.alert_topic(old)) +
              '"><p class="small">The board tells your phone, through the free ntfy app, if an update is taken back '
              'or it has to restart itself. Subscribe to the same topic in the app.' +
              (' ' + logic.escape(alert_status) if alert_status else '') + '</p>' +
              '<div class="row">' +
              _number('screens', 'Each app shows', val('screens', str(nums['screen_seconds'])), logic.SCREEN_LIMITS,
                      'seconds (a flight card: on the Flights tab)') +
              '<input type="hidden" name="wipes" value="off"></div></div>')   # 1.5.8: no slides or wipes
    # ---- Wi-Fi ----
    out.append('<div class="pane p2">')
    if home and saved:
        out.append('<p>The board is on <b>' + logic.escape(old['ssid']) + '</b>. To move it to another network, '
                  'type that network here. If the board cannot join it, it opens its own setup network, ' +
                  SETUP_NETWORK + ', so you can fix it.</p>')
    else:
        out.append('<p>Pick your home Wi-Fi. The board only hears 2.4 GHz networks.</p>')
    if networks:
        opts = ''.join('<option value="%s"%s>%s</option>' % (logic.escape(n), ' selected' if n == old.get('ssid')
                                                              else '', logic.escape(n)) for n in networks)
        out.append('<label for="pick">Wi-Fi network</label><select id="pick" name="pick">' + opts +
                  '<option value="">Another network (type it below)</option></select>'
                  '<label for="ssid">Or type its name</label>')
    else:
        out.append('<label for="ssid">Wi-Fi network name</label>')
    ssid_value = val('ssid', old.get('ssid', '') if (home and not networks) else '')
    out.append('<input id="ssid" name="ssid" maxlength="32" autocapitalize="none" autocomplete="off" value="' +
              ssid_value + '"><label for="password">Wi-Fi password' +
              (' (leave empty to keep the saved one)' if saved else '') + '</label>'
              '<input id="password" name="password" type="password" maxlength="63" autocomplete="off"></div>'
              '<button type="submit">Save and restart</button></form>')
    # ---- Help ----
    out.append('<div class="pane p3"><p><b>Getting back to this page.</b> With your phone on the same Wi-Fi as the '
              'board, open <b>http://' + NAME + '.local</b> in your phone\'s browser (some Android phones need the '
              'board\'s number address instead, which button A shows). Easier still: press and hold button A on the '
              'back of the board for a second. It shows its address and a code; point the phone\'s camera at the '
              'code and tap the link.</p>' + HOME_TIP + '<p><b>Moving the board to a new Wi-Fi</b> (a new router, a new house): unplug '
              'it, hold button A while you plug it back in, and keep holding until it says Set me up. Then on your '
              'phone join the Wi-Fi network <b>' + SETUP_NETWORK + '</b>. This page opens by itself; if it does not, '
              'open <b>http://' + SETUP_ADDRESS + '</b>.</p><p><b>If the password was wrong</b>, the board opens its '
              'setup network by itself after a minute, so you can fix it.</p></div>')
    out.append('<p class="small">' + CREDITS + (' Flights are coming from ' + logic.escape(flight_source) + ' now.'
                                              if flight_source else '') + (' ' + logic.escape(internet_status)
                                                                            if internet_status else '') + '</p>')
    return page_parts(APP_NAME + ' settings', out)


def typed_list(typed, field, saved):
    """What a list of boxes (teams, weather cities) shows: what was just typed, when the page comes back with an
    error, else what is saved."""
    v = typed.get(field)
    if isinstance(v, str):
        return v.split('\n')
    return list(saved)


def line_boxes(prefix, values, count, placeholder):
    """count boxes, one thing in each, named prefix1, prefix2, ... (joined into one list again by join_lines)."""
    out = ''
    values = [' '.join(v.split()) for v in values if isinstance(v, str) and v.strip()][:count]
    for i in range(count):
        v = values[i] if i < len(values) else ''
        out += ('<input id="%s%d" name="%s%d" maxlength="40" autocomplete="off" placeholder="%s" value="%s" '
                'aria-label="%d">' % (prefix, i + 1, prefix, i + 1, placeholder if i == 0 else '', logic.escape(v),
                                      i + 1))
    return out


def join_lines(fields, prefix, count, field):
    """Put the one-per-box answers (prefix1 to prefixN) back into the one field the rest of the board reads, a line
    each, when the page sent boxes."""
    names = ['%s%d' % (prefix, i + 1) for i in range(count)]
    if any(n in fields for n in names):
        fields[field] = '\n'.join(fields.get(n) or '' for n in names)
    return fields


def city_slot(i, v):
    """One weather city: a drop-down of the big cities the board knows (filled in by the page's script from one
    list, to keep the page small), with "Other: type a ZIP" showing a ZIP code box beside it. A saved ZIP code shows
    the town the Weather Service names for it, once the board has looked it up (city_names)."""
    known = logic.city_named(v) if v else None
    other = bool(v) and not known
    opts = '<option value="">None</option>'
    if known:
        opts += '<option selected>%s</option>' % logic.escape(known[0])
    opts += '<option value="zip"%s>Other: type a ZIP code</option>' % (' selected' if other else '')
    name = city_names.get(v, '') if other else ''
    return ('<div class="cz"><select class="cs" name="city%d" aria-label="City %d">%s</select>'
            '<input name="cityzip%d" inputmode="numeric" maxlength="10" placeholder="ZIP code" autocomplete="off" '
            'value="%s" aria-label="ZIP code %d">%s</div>'
            % (i, i, opts, i, logic.escape(v) if other else '', i,
               ('<span class="zn">' + logic.escape(name) + '</span>') if name else ''))


CITY_SCRIPT = ("<script>(function(){var n=document.getElementById('cn').getAttribute('data-n').split('|');"
               "var s=document.querySelectorAll('select.cs');for(var i=0;i<s.length;i++){var e=s[i],v=e.value,"
               "h='<option value=\"\">None</option>';for(var j=0;j<n.length;j++)h+='<option>'+n[j]+'</option>';"
               "e.innerHTML=h+'<option value=\"zip\">Other: type a ZIP code</option>';e.value=v;}})();</script>")


def _cities(values):
    """The weather cities part of the Apps tab: ten drop-downs, in the order to show them (Chris, December 18: "a
    pull down for major cities it knows or other is enter zipcode")."""
    values = [' '.join(v.split()) for v in values if isinstance(v, str) and v.strip()][:logic.MOST_CITIES]
    names = sorted(c[0] for c in logic.CITIES)
    return ('<label>Weather cities, in the order to show them (up to ' + str(logic.MOST_CITIES) + ')</label>' +
            '<div id="cn" data-n="' + logic.escape('|'.join(names)) + '"></div>' +
            ''.join(city_slot(i + 1, values[i] if i < len(values) else '') for i in range(logic.MOST_CITIES)) +
            CITY_SCRIPT +
            '<p class="small">Pick a big city, or pick Other and type the ZIP code of any town (Oldsmar, FL is '
            '34677).</p>' +
            ('<p class="small">' + logic.escape(city_status) + '</p>' if city_status else '') +
            '<p class="small">Your own weather always shows first. Then these, three at a time; more scroll up '
            'slowly. Pick None for a box you do not need.</p>')


def zip_slots(fields):
    """Each weather city picked as Other takes the ZIP code typed beside it."""
    for i in range(1, logic.MOST_CITIES + 1):
        if fields.get('city%d' % i) == 'zip':
            fields['city%d' % i] = fields.get('cityzip%d' % i) or ''
    return fields


def _messages(typed, old):
    """The Messages part of the Apps tab (Chris, December 19): up to three, each its words, first and last day,
    every year or not, and fireworks or not. They show in the holiday scenes' turn on their days."""
    sent = bool(typed.get('apps_form'))
    saved = logic.messages(old)
    out = ('<input type="hidden" name="msg_form" value="1"><label>Messages on the board, shown on their days (up to ' +
           str(logic.MOST_MESSAGES) + ')</label>')
    for i in range(1, logic.MOST_MESSAGES + 1):
        k = 'msg%d' % i
        m = saved[i - 1] if i <= len(saved) else None
        if sent:
            text, first, last = typed.get(k, ''), typed.get(k + '_from', ''), typed.get(k + '_to', '')
            yearly, fw = typed.get(k + '_yearly') == 'on', typed.get(k + '_fw') == 'on'
        elif m:
            text, first = m['text'], logic.date_text(m['from'])
            last = logic.date_text(m['to']) if m['to'] != m['from'] else ''
            yearly, fw = m['yearly'], m['fireworks']
        else:
            text, first, last, yearly, fw = '', '', '', True, True
        out += ('<input name="%s" maxlength="%d" placeholder="Message %d, like Welcome home" autocomplete="off" '
                'aria-label="Message %d" value="%s"><div class="row"><div><input name="%s_from" maxlength="10" '
                'placeholder="First day 12/24" inputmode="numeric" autocomplete="off" aria-label="First day" '
                'value="%s"></div><div><input name="%s_to" maxlength="10" placeholder="Last day (same)" '
                'inputmode="numeric" autocomplete="off" aria-label="Last day" value="%s"></div></div>'
                '<label class="check"><input type="checkbox" name="%s_yearly" value="on"%s>Every year</label>'
                '<label class="check"><input type="checkbox" name="%s_fw" value="on"%s>Fireworks</label>'
                % (k, logic.MESSAGE_LETTERS, i, i, logic.escape(text), k, logic.escape(first), k, logic.escape(last),
                   k, ' checked' if yearly else '', k, ' checked' if fw else ''))
    return out + ('<p class="small">Leave the words empty for none. A message with "birthday" in it gets a cake. '
                  'More than one on the same day take turns.</p>')


def _teams(values, mlb, old):
    """The baseball scores part of the Apps tab: the teams to follow and whether major league teams count."""
    found = logic.saved_teams(old)
    note = ''
    if found:
        note += ' Found: ' + ', '.join(logic.escape(t['short']) for t in found) + '.'
    missed = old.get('teams_missed') if found is not None and isinstance(old.get('teams_missed'), list) else []
    if missed:
        note += ' Not found: ' + ', '.join(logic.escape(m) for m in missed if isinstance(m, str)) + '. Check the name.'
    return ('<label>Baseball teams to follow (up to ' + str(logic.MOST_TEAMS) + ')</label>' +
            line_boxes('team', values, logic.MOST_TEAMS, 'Hartford Yard Goats') +
            '<label class="check"><input type="checkbox" name="mlb" value="on"' + (' checked' if mlb else '') +
            '>Major league teams too</label><p class="small">Live scores for these teams on game days. One team in '
            "each box: its name, like Hartford Yard Goats, Yard Goats or HFD. Minor league teams always count; tick "
            'the box for major league teams too. The board looks them up when it restarts.' + note + '</p>')


HOME_TIP = ('<p><b>Keep this page on your phone like an app.</b> With your phone on the same Wi-Fi as the board, open '
            'this page in your phone\'s browser. On an iPhone, tap the Share button, then <b>Add to Home Screen</b>. '
            'On an Android phone, tap the menu (three dots), then <b>Add to Home screen</b>. The SkyPuppy3D icon then '
            'opens this page.</p>')

# Which step of the simple setup holds the box each error is about, so the page opens on it.
WIZARD_STEP_OF = (('Wi-Fi', 1), ('ZIP', 2), ('latitude', 2), ('address', 2), ('spot', 2), ('team', 3))


def wizard_step(error):
    for words, step in WIZARD_STEP_OF:
        if words in error:
            return step
    return 1


def wizard_page(networks, old=None, error='', token='', typed=None):
    """The simple setup a phone sees first on the board's own setup network: four short steps with big buttons. 1 Wi-Fi,
    2 where the board is (ZIP code and, if wanted, the street address), 3 baseball teams (the Miami Marlins and their
    minor league teams to start), 4 save. It never fills in the ZIP code or address saved before, because a board
    that comes here has usually moved house. Every other setting is carried over unchanged in hidden boxes, and
    All settings (at /all) has the full page. typed is what the phone just sent, shown again with an error."""
    old = old if isinstance(old, dict) else {}
    typed = typed if isinstance(typed, dict) else {}
    nums = logic.board_settings(old)

    def val(field, saved):
        v = typed.get(field)
        return logic.escape(v if isinstance(v, str) else saved)

    def hidden(field, value):
        return '<input type="hidden" name="%s" value="%s">' % (field, logic.escape(str(value)))

    first = wizard_step(error) if error else 1
    inner = '<h1>Set up your ' + APP_NAME + '</h1><p class="big">Four quick steps, then the board starts.</p>'
    if error:
        inner += '<p class="err">' + logic.escape(error) + '</p>'
    for i in (1, 2, 3, 4):
        inner += '<input class="tab" type="radio" name="step" id="w%d"%s>' % (i, ' checked' if i == first else '')
    inner += ('<form method="post" action="/save">' + hidden('t', token) + hidden('wizard', '1') +
              hidden('teams_form', '1'))
    # everything the simple steps don't ask about stays as it was
    for field, key in (('range', 'range_miles'), ('planes', 'max_planes'), ('overhead', 'overhead_seconds'),
                       ('card', 'card_seconds'), ('screens', 'screen_seconds')):
        inner += hidden(field, nums[key])
    inner += hidden('cities', ', '.join(logic.city_list(old)))
    inner += hidden('follow', ', '.join(c for c in old.get('follow', []) if isinstance(c, str)))
    inner += hidden('antenna', old.get('antenna_typed', '') if isinstance(old.get('antenna_typed'), str) else '')
    inner += hidden('wipes', 'on' if logic.wipes_on(old) else 'off')
    inner += hidden('routes', 'on' if logic.routes_on(old) else 'off')
    inner += hidden('flip', 'on' if logic.flip_on(old) else 'off')
    # ---- 1: Wi-Fi ----
    picked = typed.get('pick') if isinstance(typed.get('pick'), str) else ''
    inner += ('<div class="pane q1"><p class="step">Step 1 of 4</p><h1>Your Wi-Fi</h1>'
              '<p>Pick the Wi-Fi in your home and type its password. The board only sees 2.4 GHz Wi-Fi, so if your '
              'network shows twice, pick the one without 5G in its name.</p>')
    if networks:
        opts = '<option value="">Choose your Wi-Fi</option>' + ''.join(
            '<option value="%s"%s>%s</option>' % (logic.escape(n), ' selected' if n == picked else '', logic.escape(n))
            for n in networks)
        inner += ('<label for="pick">Wi-Fi network</label><select id="pick" name="pick">' + opts + '</select>'
                  '<label for="ssid">Not in the list? Type its name</label>')
    else:
        inner += '<label for="ssid">Wi-Fi network name</label>'
    inner += ('<input id="ssid" name="ssid" maxlength="32" autocapitalize="none" autocomplete="off" value="' +
              val('ssid', '') + '"><label for="password">Wi-Fi password</label>'
              '<input id="password" name="password" type="password" maxlength="63" autocomplete="off">'
              '<label class="go" for="w2">Next</label></div>')
    # ---- 2: where the board is ----
    inner += ('<div class="pane q2"><p class="step">Step 2 of 4</p><h1>Where is the board?</h1>'
              '<p>The board shows the planes flying near here and the weather here.</p>'
              '<label for="zip">Your ZIP code</label>'
              '<input id="zip" name="zip" inputmode="numeric" maxlength="5" placeholder="33139" value="' +
              val('zip', '') + '"><label for="spot">Your street address (optional, for planes right over '
              'your house)</label><input id="spot" name="spot" maxlength="100" placeholder="12 Ocean Dr, Miami FL" '
              'value="' + val('spot', '') + '" autocomplete="off">'
              '<label class="go" for="w3">Next</label><label class="back" for="w1">Back</label></div>')
    # ---- 3: teams ----
    if typed.get('teams_form'):
        teams, mlb = typed_list(typed, 'teams', []), typed.get('mlb') == 'on'
    elif isinstance(old.get('teams'), list):
        teams, mlb = logic.team_names(old), logic.mlb_on(old)
    else:
        teams, mlb = list(logic.DEFAULT_TEAMS), True
    inner += ('<div class="pane q3"><p class="step">Step 3 of 4</p><h1>Your baseball teams</h1>'
              '<p>On game days the board shows their live scores. Change them if you like, one team in each box, '
              'or leave the boxes empty for none.</p>'
              '<label>Teams (up to ' + str(logic.MOST_TEAMS) + ')</label>' +
              line_boxes('team', teams, logic.MOST_TEAMS, 'Hartford Yard Goats') +
              '<label class="check"><input type="checkbox" name="mlb" value="on"' +
              (' checked' if mlb else '') + '>Major league teams too</label>'
              '<label class="go" for="w4">Next</label><label class="back" for="w2">Back</label></div>')
    inner += ('<div class="pane q4"><p class="step">Step 4 of 4</p><h1>All set</h1>'
              '<p class="big">Tap Save. The board restarts, joins your Wi-Fi and starts showing the planes near you. '
              'It takes about a minute.</p><button class="go" type="submit">Save and start</button>'
              '<label class="back" for="w3">Back</label></div></form>'
              '<p class="small"><a href="/all">All settings</a> (flights to follow, weather cities, apps and more)</p>')
    return page('Set up ' + APP_NAME, inner)


# On the home Wi-Fi the Saved page waits for the board to come back from its restart, then opens the settings again
# by itself (Chris, December 18: after Save there was no way back). It asks for the small app file every 3 seconds,
# from 10 seconds on, so it never mistakes the board's last moments before the restart for its return.
BACK_SCRIPT = ("<script>setTimeout(function t(){fetch('/manifest.webmanifest',{cache:'no-store'})"
               ".then(function(r){if(r.ok){location.replace('/')}else{setTimeout(t,3000)}})"
               ".catch(function(){setTimeout(t,3000)})},10000)</script>")


def done_page(ssid, home=False, wifi_changed=True, where=''):
    where = ('<p>' + logic.escape(where) + '</p>') if where else ''
    if home and not wifi_changed:
        return page('Saved', SPINNER + '<h1>Saved</h1><p class="big">Restarting with your settings, back in about '
                    'a minute.</p>' + where + '<p>This page goes back to the settings by itself once the board answers.</p>'
                    '<form action="/" method="get"><button type="submit">Back to settings</button></form>' +
                    BACK_SCRIPT)
    return page('Saved', SPINNER + '<h1>Saved</h1><p>The board is restarting and joining <b>' + logic.escape(ssid) +
                '</b>. Watch its screen. If it cannot join, it opens its setup network again by itself, and you can '
                'join ' + SETUP_NETWORK + ' to fix it.</p><p>Later, with your phone on ' + logic.escape(ssid) +
                ', open <b>http://' + NAME + '.local</b> or press button A on the board to come back here.</p>' + HOME_TIP)


def read_choice(fields, zip_lookup, old=None):
    """Check a submitted form. Returns (settings, error): the settings to save, or an error to show on the form. An
    empty password for the Wi-Fi network the board already has keeps its saved password, so changing the flights to
    follow does not mean typing the password again."""
    global error_tab
    error_tab = ''
    old = old if isinstance(old, dict) else {}
    ssid = (fields.get('ssid') or '').strip() or (fields.get('pick') or '').strip()
    password = fields.get('password') or ''
    if not password and ssid and ssid == old.get('ssid') and isinstance(old.get('password'), str):
        password = old['password']
    follow, follow_error = logic.follow_list(fields.get('follow'))
    zipcode = (fields.get('zip') or '').strip()
    cities, cities_error = logic.read_cities(fields.get('cities'), zip_lookup)
    antenna = logic.antenna_address(fields.get('antenna'))
    numbers, number_error = logic.read_settings(fields)
    if not ssid or len(ssid.encode('utf-8')) > 32:
        return None, 'Pick your Wi-Fi network or type its name (on the Wi-Fi tab).'
    if len(password.encode('utf-8')) > 63 or (password and len(password) < 8):
        return None, 'A Wi-Fi password is 8 to 63 characters. Leave it empty only for a network with no password.'
    place = zip_lookup(zipcode)
    if place is None:
        return None, 'That ZIP code is not one the board knows. Type the five digits of the ZIP where it hangs.'
    spot_kind, spot = logic.read_spot(fields.get('spot'))
    if spot_kind == 'bad':
        return None, spot
    moved = {}
    if spot_kind == 'latlon' and not logic.near_zip(spot, place):
        # the spot wins: the board moves to the ZIP code nearest it (Dec 18, Florida numbers with a Connecticut ZIP)
        near = zip_nearest(spot[0], spot[1]) if zip_nearest else ''
        near_place = zip_lookup(near) if near else None
        if near_place is None or not logic.near_zip(spot, near_place):
            return None, ('That latitude and longitude is more than %d miles from ZIP %s, and no ZIP code is near it. '
                          'Check it: in the US, longitude starts with a minus sign.' % (logic.SPOT_MILES, zipcode))
        moved = {'zip_was': zipcode, 'moved_to': 'ZIP ' + near}
        zipcode, place = near, near_place
    if antenna is None:
        return None, 'The antenna address should look like 192.168.1.20, on your home network.'
    if follow_error:
        return None, follow_error
    error_tab = 't4'          # the errors from here on are about the Apps tab: the page opens there to show them
    if cities_error:
        return None, cities_error
    if number_error:
        return None, number_error
    teams, teams_error = logic.read_teams(fields.get('teams'))
    if teams_error:
        return None, teams_error
    msgs, msgs_error = logic.read_messages(fields) if fields.get('msg_form') else (None, '')
    if msgs_error:
        return None, msgs_error
    topic, topic_error = logic.read_topic(fields.get('alert_topic')) if 'alert_topic' in fields else (None, '')
    if topic_error:
        return None, topic_error
    choice = {'ssid': ssid, 'password': password, 'zip': zipcode, 'lat': place[0], 'lon': place[1],
              'antenna': antenna, 'follow': follow, 'fresh': True}
    if 'routes' in fields:
        choice['routes'] = fields.get('routes') != 'off'
    elif isinstance(old.get('routes'), bool):
        choice['routes'] = old['routes']
    if 'flip' in fields:
        choice['flip'] = fields.get('flip') == 'on'
    elif isinstance(old.get('flip'), bool):
        choice['flip'] = old['flip']
    if 'wipes' in fields:
        choice['wipes'] = fields.get('wipes') != 'off'
    elif isinstance(old.get('wipes'), bool):
        choice['wipes'] = old['wipes']
    apps = logic.read_apps(fields)
    if apps is not None:
        choice['apps_off'], choice['stay'] = apps
    else:
        choice['apps_off'], choice['stay'] = logic.apps_off(old), logic.stay_app(old)
    choice['teams'] = teams if 'teams' in fields else logic.team_names(old)
    choice['mlb'] = ((fields.get('mlb') == 'on') if fields.get('apps_form') or fields.get('teams_form')
                     else logic.mlb_on(old))
    if logic.saved_teams(old) is not None and old.get('teams_for') == [choice['teams'], choice['mlb']]:
        for key in ('team_ids', 'teams_missed', 'teams_for'):     # found before: no need to look again
            if key in old:
                choice[key] = old[key]
    if topic is not None:
        choice['alert_topic'] = topic
    elif logic.alert_topic(old):
        choice['alert_topic'] = old['alert_topic']
    if choice.get('alert_topic') and old.get('alert_tested') == choice['alert_topic']:
        choice['alert_tested'] = old['alert_tested']          # its first alert went already
    if msgs is not None:
        choice['messages'] = msgs
    else:
        for key in ('messages', 'birthday', 'birthday_name'):     # the simple setup: the messages stay as they were
            if key in old:
                choice[key] = old[key]
    if 'cities' in fields:
        choice['cities'] = cities
    elif isinstance(old.get('cities'), list):
        choice['cities'] = old['cities']
    typed = ' '.join((fields.get('spot') or '').split())
    if spot_kind:
        choice['spot'] = typed
    if spot_kind == 'latlon':
        choice['lat'], choice['lon'], choice['exact'] = spot[0], spot[1], True
    elif spot_kind == 'address':
        if (typed == old.get('spot') and zipcode == old.get('zip') and old.get('exact')
                and isinstance(old.get('lat'), (int, float)) and isinstance(old.get('lon'), (int, float))):
            choice['lat'], choice['lon'], choice['exact'] = old['lat'], old['lon'], True   # found before: keep it
            if isinstance(old.get('spot_found'), str):
                choice['spot_found'] = old['spot_found']
        else:
            found = find_address(spot) if find_address else None
            if found is None:
                choice['look_up'] = spot     # no answer, or no internet yet: looked up at the next start (app.py)
            else:
                why = logic.take_address(choice, found, zip_lookup)
                if why == 'not found':
                    return None, ("The board couldn't find that address. Check the street number, street, town and "
                                  'state, or type latitude and longitude instead.')
                if why:
                    return None, ("That address is more than %d miles from ZIP %s, and the board couldn't tell its "
                                  'ZIP code. Type the ZIP code where the address is.' % (logic.SPOT_MILES, zipcode))
    choice.update(moved)
    choice.update(numbers)
    return choice, ''


def read_request(conn):
    """Read one request from a phone. Returns (method, path, body, host) or None for anything that is not a short,
    plain request. host is the Host header, lower case, without a port."""
    buf = bytearray(256)
    data = b''
    while b'\r\n\r\n' not in data:
        n = conn.recv_into(buf)
        if not n:
            return None
        data += bytes(buf[:n])
        if len(data) > MOST_HEADERS:
            return None
    head, body = data.split(b'\r\n\r\n', 1)
    lines = head.split(b'\r\n')
    first = lines[0].split(b' ')
    if len(first) < 2:
        return None
    try:
        method, path = first[0].decode(), first[1].decode()
    except UnicodeError:
        return None
    length, host = 0, ''
    for line in lines[1:]:
        try:
            kv = line.decode().split(':', 1)
        except UnicodeError:
            return None
        if len(kv) == 2 and kv[0].strip().lower() == 'host':
            host = kv[1].strip().lower().split(':')[0]
        if len(kv) == 2 and kv[0].strip().lower() == 'content-length':
            try:
                length = int(kv[1].strip())
            except ValueError:
                return None
    if length < 0 or length > MOST_BODY:
        return None
    while len(body) < length:
        n = conn.recv_into(buf)
        if not n:
            return None
        body += bytes(buf[:n])
    return method, path, body[:length], host


def send(conn, status, html):
    if isinstance(html, list):
        send_parts(conn, status, html)
        return
    send_bytes(conn, status, html.encode('utf-8'), 'text/html; charset=utf-8', 'no-store')


def send_parts(conn, status, parts):
    """A page sent piece by piece: each piece is turned into bytes only when it goes, so no copy of the whole page
    is ever held."""
    size = 0
    for p in parts:
        size += len(p.encode('utf-8'))
    head = ('HTTP/1.1 %s\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: %d\r\n'
            'Cache-Control: no-store\r\nConnection: close\r\n\r\n' % (status, size)).encode()
    for p in [head] + parts:
        view = memoryview(p if isinstance(p, bytes) else p.encode('utf-8'))
        while len(view):
            n = conn.send(view)
            if not n:
                return
            view = view[n:]


SHORT_PAGE = ('<h1>One moment</h1><p class="big">The board is short of memory just now. Try again in a minute; '
              'if it keeps happening, unplug the board for a few seconds and open this page as soon as it '
              'starts.</p><form action="/" method="get"><button type="submit">Try again</button></form>')


def send_bytes(conn, status, data, kind, cache='max-age=86400'):
    head = ('HTTP/1.1 %s\r\nContent-Type: %s\r\nContent-Length: %d\r\n'
            'Cache-Control: %s\r\nConnection: close\r\n\r\n' % (status, kind, len(data), cache)).encode()
    for part in (head, data):
        view = memoryview(part)
        while len(view):
            n = conn.send(view)
            if not n:
                return
            view = view[n:]


def home_hosts(address):
    """The names a phone on the home network may use for the board: its .local name and its address. A page asked
    for under any other name is refused, so a web site cannot reach the board through a name of its own."""
    return (NAME + '.local', NAME, address or '')


def settings_page(conn, networks, old, error, home, token):
    """Send the settings page in pieces; when even that does not fit in the memory left, a short page that says so,
    so the phone never just loses the connection (Dec 19: the page would not open)."""
    parts = None
    for attempt in (1, 2):
        gc.collect()
        try:
            parts = form_parts(networks, old, error, home, token)
            break
        except MemoryError:
            parts = None
            print('settings page: out of memory (try %d)' % attempt)   # shows in Thonny's Shell on USB
            if attempt == 1 and on_memory is not None:
                on_memory()       # give back the screen copies the transitions use, then try once more
    if parts is None:
        gc.collect()
        send(conn, '200 OK', page('One moment', SHORT_PAGE))
        return
    send(conn, '200 OK', parts)


def handle(conn, networks, old, zip_lookup, token='', home=False, hosts=()):
    """Answer one request. Returns the settings to save when the phone sent a good form, otherwise None. A save must
    carry this start's token, which only the page the board served has. On the home network (home True) only the
    names in hosts are answered."""
    req = read_request(conn)
    if req is None:
        send(conn, '400 Bad Request', page('Not understood', '<p>Not understood.</p>'))
        return None
    method, path, body, host = req
    if home and host not in hosts:
        send(conn, '403 Forbidden', page('Not here', '<p>Open http://' + NAME + '.local instead.</p>'))
        return None
    if method == 'GET' and path == '/icon.png':
        try:
            with open(ICON_FILE, 'rb') as f:
                send_bytes(conn, '200 OK', f.read(), 'image/png')
        except OSError:
            send(conn, '404 Not Found', page('Not here', '<p>No icon.</p>'))
        return None
    if method == 'GET' and path == '/manifest.webmanifest':
        send_bytes(conn, '200 OK', MANIFEST.encode(), 'application/manifest+json')
        return None
    wizard = not home and path != '/all'      # the board's own setup network: the four simple steps first
    if method == 'POST' and path == '/save':
        fields = zip_slots(logic.form_fields(body))
        join_lines(join_lines(fields, 'team', logic.MOST_TEAMS, 'teams'), 'city', logic.MOST_CITIES, 'cities')
        if fields.get('t') != token:
            settings_page(conn, networks, old, 'That page was from before the board restarted. Check the settings '
                          'and save again.', home, token)
            return None
        choice, error = read_choice(fields, zip_lookup, old)
        if choice is None:
            try:
                if fields.get('wizard'):
                    html = wizard_page(networks, old, error, token, fields)
                else:
                    gc.collect()
                    html = form_parts(networks, old, error, home, token, fields, error_tab)
            except MemoryError:
                # the whole page did not fit in the memory left (Dec 18: the phone said the connection was lost):
                # the reason alone, short, so the phone always hears why nothing was saved
                html = None
                gc.collect()
                html = page('Not saved', '<h1>Not saved</h1><p class="err">' + logic.escape(error) + '</p>'
                            '<form action="/" method="get"><button type="submit">Back to settings</button></form>')
            send(conn, '200 OK', html)
            return None
        choice['antenna_typed'] = (fields.get('antenna') or '').strip()
        changed = choice['ssid'] != old.get('ssid') or choice['password'] != old.get('password')
        if home and not changed:
            choice['fresh'] = False       # the same Wi-Fi: nothing new to try
        send(conn, '200 OK', done_page(choice['ssid'], home, changed,
                                       spot_note(choice) if choice.get('spot') else ''))
        return choice
    # every other address shows the form, so a phone that asks for anything lands on it
    global pages_shown
    pages_shown += 1
    if wizard:
        send(conn, '200 OK', wizard_page(networks, old, old.get('error', ''), token))
    else:
        settings_page(conn, networks, old, old.get('error', ''), home, token)
    return None


class Conn:
    """A phone's connection, with the two calls this file uses. MicroPython's sockets have no recv_into."""

    def __init__(self, sock):
        self.sock = sock

    def recv_into(self, buf):
        data = self.sock.recv(len(buf))
        n = len(data)
        buf[:n] = data
        return n

    def send(self, view):
        return self.sock.send(bytes(view))


def serve_one(server, networks, old, zip_lookup, token, home=False, hosts=(), wait=5):
    """Answer one phone if one is waiting on the listening socket server (which never waits), else return at once.
    Returns the settings to save, or None. A phone that connects and sends nothing (Safari opens a spare connection
    or two ahead of time) is given wait seconds."""
    global last_accepted
    try:
        sock, _ = server.accept()
    except OSError:
        last_accepted = False
        return None
    last_accepted = True
    try:
        sock.settimeout(wait)
        return handle(Conn(sock), networks, old, zip_lookup, token, home, hosts)
    except Exception as e:    # whatever it was, the board goes on; on USB the Shell shows what (Dec 19)
        print('settings page:', repr(e))
        return None
    finally:
        try:
            sock.close()
        except OSError:
            pass


def new_token(random_bytes):
    """A token for this start from random bytes: 16 hex letters."""
    return ''.join('%02x' % b for b in random_bytes[:8])


def dns_answer(query, address):
    """The board's answer to a phone's name lookup on the setup network: every name is the board, so a phone that
    joins opens the settings page by itself (as a hotel's Wi-Fi does). address is the board's, like '192.168.4.1'.
    Returns the answer bytes, or None for anything that is not a plain question."""
    if len(query) < 17 or query[2] & 0xf8 or query[4:6] != b'\x00\x01':
        return None                       # an answer, not a standard query, or not exactly one question
    i = 12
    while i < len(query) and query[i]:
        if query[i] & 0xc0:
            return None
        i += query[i] + 1
    end = i + 5                           # the name's closing zero, then its type and class
    if end > len(query):
        return None
    qtype = query[i + 1:i + 3]
    want_a = qtype == b'\x00\x01'
    head = query[:2] + b'\x81\x80\x00\x01' + (b'\x00\x01' if want_a else b'\x00\x00') + b'\x00\x00\x00\x00'
    out = head + query[12:end]
    if want_a:
        parts = [int(x) for x in address.split('.')]
        out += b'\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04' + bytes(parts)
    return out
