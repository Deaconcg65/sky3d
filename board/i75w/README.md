# skypuppy3d LED flight board: Interstate 75 W version

The same flight board as `board/CIRCUITPY`, moved to a Pimoroni Interstate 75 W (RP2350) running Pimoroni's own
MicroPython, with two Adafruit 64x64 panels (product 4732, 3 mm pitch) chained side by side: 128 by 64 lights.

A flight card is laid out like the American, United and Southwest boards Chris picked: the airline's logo (40 by 40
lights), or a badge in its colour with its two-letter code, top left; three lines beside it that stay put (the flight
number, the route's airport codes such as "SFO-JFK", and the aircraft type such as "Boeing 737-800"); and two
full-width lines under it that take turns every 3 seconds (see "The two lines under the logo"). A flight overhead, within 3 miles
and below 12,000 feet, takes over the screen until it has passed and for at least the owner's overhead time.

When no flight is showing, the screens take turns: the weather now (a picture, the temperature, the words for it,
today's high and low), the next three days, weather in the cities the owner picks (ten big cities to start; three fit on the screen, and more scroll up slowly, once round the list), and a
big clock with the day and date, in smooth lettering (the Inter typeface, SIL Open Font License, drawn soft-edged at the panel's size by `tools/board_clockfont.py` into `brand/clock_big.bin` and `brand/clock_small.bin`; without those files the clock uses the panel's own font). How long each flight and each of these screens shows is set on the settings page.

This folder has run only on a computer so far (`tools/board_i75w_test.py`). Nothing here has run on the board yet.

## What is in here

Files that updates never change, because they are what start the board and bring it back:

- `main.py` runs at every start. With button B held it starts nothing, so Thonny always gets a quiet board.
  Otherwise it runs `startup.py`, then the board's program, and restarts the board if the program stops.
- `startup.py` finishes a downloaded update, or puts the earlier version back after three failed starts.
- `sky/updater.py` fetches updates. It imports nothing from the rest of the board, so a broken update can never
  stop the board from taking the next one.

Files that updates replace:

- `sky/app.py` is the board's program: flights, weather, the clock, night dimming and the hourly look for updates.
- `sky/logic.py` holds every decision: which flight is overhead, what the card says, the turns, the time zone, the
  ZIP lookup. `sky/web.py` is the setup page. Both run on a computer too, for the checks.
- `sky/net.py` asks the internet for flights, routes and weather, through `sky/http.py`, the board's own HTTP/1.1
  client. The firmware's requests module speaks HTTP/1.0, which the flight networks refuse (403 and 426 on the first
  board test). `sky/updater.py` keeps an identical copy of that client. `sky/screen.py` draws on the panels.
  `sky/setup.py` runs setup mode. `sky/store.py` reads and writes the board's settings.
- `zips.bin` is the ZIP code table, built by `tools/board_zips.py`.
- `manifest.json` lists every file updates may replace, with its size and SHA-256, built by
  `tools/board_manifest.py`, and a version number. `manifest.sig` is its signature and `update_key.txt` the public
  key boards check it with, both written by `tools/board_sign.py` (see Signing below).
- `logos/` is where airline logos go on a board, one file per airline named for its callsign prefix
  (`logos/dal.bin` for Delta), each a 40 by 40 picture stored as 4,800 bytes of red, green and blue, row by row.
  Without one the board draws the airline's coloured badge. See Airline logos below.
- `brand/puppy.bin` is Chris's SkyPuppy3D puppy for the waiting screen, 40 by 40, made from his artwork and stored
  the same way as a logo. Unlike airline logos it comes with updates. Without it the board shows its waits in words.

The board's own settings live only on the board, in `config.json`. That file is never in this repository.
`panel.txt`, written by `board/i75w_tests/sky_panel_test.py`, holds the panel chip and colour order (for example
`generic rgb`); without it the board uses generic panels, red-green-blue. Updates never touch either file.

`board/i75w_tests/` sits outside this folder on purpose, so updates never send the tests to a board:
`sky_wifi_test.py` (Wi-Fi and one flight fetch, no panels needed) and `sky_panel_test.py` (panel order, colours,
power and a sample card).

## Power

One 5 volt 4 amp supply (2.1 mm barrel plug, centre positive) per board, one plug in the wall, and nothing else.
The supply plugs into the barrel jack adapter with screw terminals. The panels' red (+) and black (-) power wires
go on its terminals, and a short red and black pair runs from the same terminals to the controller's + and - screw
terminals. Pimoroni's getting-started guide says the Interstate 75 and its panels can be powered through those
screw terminals, so the controller needs no USB power once it is built. The first time the board is plugged in with
no Mac attached, the controller starting up confirms it.

Wiring notes from the first board. The panels' power cables end in spade forks that don't fit the barrel jack
adapter's terminals, so cut the forks off and put the bare wire ends in the terminals. Lay the panels face down with
the arrows down the middle of the backs pointing from the panel the controller sits on toward the other panel (the
arrows along the sides point to the top of the picture); that way the short ribbon cable reaches between them.

Adafruit rates each 64x64 panel at up to 4 amps with every light fully white, 8 amps for two, but most screens
light only a small share of the lights. So the board program draws each screen at full brightness, adds up the
light it asks for as it draws, and if that comes to more than 3.5 amps with the controller (BUDGET_AMPS in
sky/screen.py), draws it again just dim enough to fit before it reaches the panels. Flight cards, the clock, words
and the puppy show at full brightness; an all-white screen drops to about 0.36 of full. At night everything is 0.6
of full, still inside the same budget. The panel test keeps every light at 0.4, so its all-white screen asks about
3.7 amps, the most it can, to check the supply holds steady. Don't raise the budget.

Never have the USB-C cable and the wall supply plugged in at the same time. The controller takes its power from the
screw terminals, so with both in, the wall supply and the Mac feed the same 5 volt line against each other. That
most likely damaged board 1's first controller (smoke and a hot USB-C corner, Dec 8). To load files with Thonny: pull
the wall plug first, then plug the Mac's USB-C cable into the controller. The panels stay dark while the Mac powers
the controller, which is fine. When the files are loaded, quit Thonny, pull the USB-C cable, and only then plug the
wall supply back in.

## Airline logos

Airline logos are trademarks, and this repository is public, so logos are never kept here and never travel in an
update. `tools/board_logos.py` turns pictures on the Mac into logo files:

    python3 -I tools/board_logos.py ~/skypuppy3d-logos/pictures ~/skypuppy3d-logos

Name each picture for its airline (`DL.png`, `Delta.png` or `dal.png`). A see-through or black background looks
best, because black lights stay off. It writes `~/skypuppy3d-logos/logos/dal.bin` and so on; upload that `logos`
folder to the board with Thonny. Git ignores `board/i75w/logos/` and the update list leaves it out, so updates
neither carry logos nor remove them.

## Following flights

The setup page takes up to three flights to follow, such as `DL1234, UA 455`. The board turns each flight number
into the callsign the plane sends (DL1234 becomes DAL1234) and asks the same free networks for it every 30 seconds,
one flight in turn, sending only the callsign. While a followed flight is in the air it opens every round of cards,
with its number in amber and how far and which way it is from the board ("412 mi NW"). A flight run by a regional
airline often flies under that airline's callsign (Delta 5012 as EDV5012), so the box takes callsigns too. On the
setup page an empty Wi-Fi password keeps the saved one, so changing the flights needs no password.

## Who gets which picture

- An airline: its logo file (`logos/dal.bin`, named for its callsign prefix). A regional airline that flies for
  one big airline (Endeavor, Envoy, PSA, Piedmont, Air Wisconsin, Mesa, GoJet, CommuteAir, Horizon) shows that
  airline's logo and colour and its brand ("Delta Connection", "American Eagle", "United Express") with its own
  flight number. Republic and SkyWest fly for several airlines and the flight data does not say which, so they
  keep their own.
- The U.S. military: the roundel (`logos/mil.bin`). An aircraft counts when its address is in the block the U.S.
  gives its military, or the network's database marks it military (the `dbFlags` field, military when
  `dbFlags & 1`, from readsb, which adsb.lol and the others run) and its address is American. Another country's
  military says "Military" with no roundel. No route is asked for military flights.
- Anything else: a helicopter, business jet or small plane picture (`logos/gen_heli.bin`, `gen_jet.bin`,
  `gen_prop.bin`), from the aircraft type or the size category the plane sends, and "Helicopter", "Private jet" or
  "Private" on the second line.
- With no file for it, the board draws the code on a block of the colour.

## The two lines under the logo

They take turns, a pair every 3 seconds: the two airports by name ("San Francisco Intl" and "John F Kennedy Intl"; a
name too long for the line gives the town); "Departed ~4 hr ago" and "Arriving in ~1.5 hr"; the height with its
climbing or descending mark and which way it flies how fast ("Flying NE at 251 kt"); the airline's full name and how
far and which way it is from the board ("2.3 mi NW of you"). Routes are asked of adsb.im, and a flight it does not know is asked of ADSB.lol; each answer is kept half an hour. The credit screen, every tenth round, shows how the last route ask went ("adsb.im 4/5", or a refusal's code, or "no answer"), so a board that shows no routes says why. With no route known, the airline takes the second line
beside the logo and the airport and time turns are skipped. The card time defaults to 12 seconds so all four show.

The aircraft type comes from the free flight networks (adsb.lol and the others send the type code, such as B738).
None of the free networks or route services send departure or arrival times, so the departed and arriving lines are
estimates (the ~ says so) worked out from how far the plane is from each airport and its speed now. They show only
when the route service sends the airports' positions, the plane is on the route and moving faster than 80 knots.
For a stopping flight the card shows the leg it is flying now. Real scheduled and actual times need a paid feed
such as FlightAware's.

## Weather

All from the National Weather Service, which needs no account. The board's own forecast and nearest station are
looked up from its spot (the ZIP code, or the exact spot below); the reading and forecast are asked every 15 minutes.
The weather cities are typed on the settings page, in order: any of the names in `logic.CITIES` (each with its
airport station) or a ZIP code for any town, whose nearest station is looked up once. Up to 10, or none. They are
asked in turn, every few seconds at the start until each has answered, then one a minute.

## Apps

Each kind of screen is an app (`logic.APPS`): Flights nearby, Weather here, Weather cities, Clock and Holiday scenes.
The Apps tab on the settings page turns each one on or off, and "Show" picks between taking turns through the apps that
are on or staying on one. "Each app shows" sets how long each turn lasts, 5 to 60 seconds (30 to start). A flight
overhead always takes the screen, whatever is picked, and when nothing that is on has anything to show the clock does.
An app turned off stops at once, not at the end of its turn. "Changing screens" is on the Apps tab too.

## Baseball scores

The Baseball scores app shows today's games for up to six teams typed on the Apps tab (by full name, nickname or
abbreviation, like Hartford Yard Goats, Yard Goats or HFD). Minor league teams always count; "Major league teams too"
adds the majors. The board finds the teams by name once when it restarts and the Apps tab then says which it found and
which it didn't. Each game shows the visiting team over the home team with their runs, and the inning (amber while it
is being played), the start time, Final, or why it isn't being played (Ppd, Delay). More than three games scroll like
the weather cities. Scores are asked every minute while a game is on and every five minutes otherwise. On a day with
no game, or in the off-season, the app has nothing to show and skips its turn.

Scores come from MLB's free stats service (statsapi.mlb.com), which needs no key and allows individual,
non-commercial use. It has no published documentation; the fields used were checked against the open-source
MLB-StatsAPI client, not a live answer, so the first game day is the real test.

## Changing screens

A new screen comes in with a transition picked at random (`sky/wipe.py`): a slide to the left, a push up, a curtain
opening from the middle, a dissolve, or a plain swap, each half a second. The new screen is drawn out of sight first and
each frame is copied from the two screens a row at a time, so nothing is drawn twice. A flight that has just come
overhead cuts straight in. The power budget holds: a frame is only lights from the two screens, and when both together
would be over the budget the board swaps instead. A transition the board can't keep up with ends at once and is left
out from then on. "Changing screens" on the Apps tab turns them off (plain swaps only).

## Holidays

On a holiday the board plays a short scene between the other screens, 12 seconds at most four times an hour
(`logic.HOLIDAYS`); flights still come first. Christmas (December 24 and 25, by the board's own date) is snow falling
past a lit tree with a twinkling star, Santa's sleigh and reindeer (Rudolph in front) flying over it every eight
seconds or so, and "Merry Christmas". On Christmas Eve from 6 PM until midnight, Santa's own flight card follows the
scene: SANTA1, North Pole to your house, with his sleigh where the airline logo goes.

New Year's: in the last ten seconds of December 31 the board counts down from 10 in big gold digits, whatever else is
on the screen, then pops a bottle of champagne under falling confetti with "Happy New Year" and the new year, for a
minute. For 45 seconds before the countdown it asks nothing of the internet, so a slow answer can't hold the count
up. The New Year scene then takes its turns all through January 1. The time comes from the web servers the board
talks to, so the count can be a second or two off the TV.

The rest of the year (`logic.holidays_today`): Valentine's Day (a beating heart, little hearts floating up),
St. Patrick's Day (a shamrock with gold sparkles), Easter (the sun rising behind a cross on a hill, eggs in the grass,
"He is Risen"), the Fourth of July (fireworks, more of them after 8 PM), Halloween (a glowing jack-o'-lantern, a moon
and bats), Thanksgiving (a turkey and falling leaves) and Hanukkah (a menorah with one more candle each night, from a
table of dates in `logic.HANUKKAH` through 2036). Easter and Thanksgiving are reckoned for any year. When two fall on
the same day (Hanukkah and Christmas in 2027 and 2035) their scenes take turns. More holidays come in later updates. "Holiday scenes" on
the Apps tab turns them off. Each scene is mostly dark, inside the power budget.

## Exact spot

The ZIP code puts the board at the middle of its ZIP. For a closer centre for "flights near me", the settings page
takes an exact spot: latitude and longitude (41.3012, -73.3834, or with N and W), used as typed, or a street
address, which the board looks up once with the US Census Bureau's free geocoder the next time it starts on the home
Wi-Fi. Until then, or if the address isn't found within 50 miles of the ZIP, the board uses the ZIP's middle and the
page says so. Only the spot it found is used after that; the address stays in the board's own settings. The pictures are drawn
in code from the Weather Service's words (`logic.sky_kind`): sun or moon, partly cloudy, cloudy, rain, storm, snow,
fog, wind.

## Waiting screen

Any time the board waits (starting, joining the Wi-Fi, waiting for the time, restarting after a save or an update)
it shows the SkyPuppy3D puppy with a line or two beside it, and the white ball goes round the puppy's orange collar
about once a second. Round the back it hides behind his head and comes out the other side. Each step redraws only
the ball. The phone's page after a save shows the same puppy as a spinner.

## Buttons

- **A** pressed (held a second) while it runs: shows the settings page's address and a code to scan, for 30 seconds.
- **A** held while plugging in: setup mode.
- **B** held while plugging in: nothing starts, for Thonny.
- **BOOT** held while tapping **RST**: the firmware drive (RP2350), for putting new firmware on.

## Setting it up where it hangs

1. Plug the board in. Its screen shows a code and says to join the Wi-Fi network **skypuppy3d-setup**.
2. Point the phone's camera at the code and tap **Join**, or join that network in Settings > Wi-Fi. The settings page
   should open by itself (the board answers every name lookup with itself, the way a hotel's Wi-Fi does). If it does
   not, open Safari and go to **192.168.4.1**.
3. On the **Wi-Fi** tab pick the home Wi-Fi and type its password; on the **Flights** tab type the ZIP code. Tap
   **Save and restart**.

The board's radio only hears 2.4 GHz networks. If the password was wrong, the board comes back to setup by itself.
To move it to another Wi-Fi, hold **A** while plugging the board in.

A board taken to a new house needs no button. When the Wi-Fi it was given can't be found (or its password has
changed), it tries for about four minutes, showing "Can't join Wi-Fi", then opens **skypuppy3d-setup** by itself with
"Can't find Wi-Fi" and the code to scan, so a phone can give it the new Wi-Fi. If no phone joins for ten minutes it
restarts and tries the saved Wi-Fi again, so a router that was only off for a while does no harm.

## The settings page on the home Wi-Fi

Once the board is on the home Wi-Fi it serves the same page there, so nobody has to join the setup network again.
On a phone on the same Wi-Fi, open **http://skypuppy3d.local**. Or press button **A**: the board shows its address
and a code for 30 seconds, then the words for 15 (and the code for 45 seconds each time it starts); point the camera at the code and tap the link.

- **Flights** tab: ZIP code, an exact spot (optional), how far out to show flights (2 to 25 miles, 10 to start), how many flights to show
  (the nearest 1 to 10, 5 to start), how long a flight overhead
  stays (5 to 120 seconds, 20 to start), how long each flight card shows (5 to 30, 12 to start), how long the clock and
  each weather screen shows (5 to 30, 8 to start), the weather cities, flights to follow, and a house antenna.
- **Wi-Fi** tab: the network and its password. Leave the password empty to keep it.
  The board keeps only those nearest flights while it reads the flight list, one aircraft at a time, so a busy
  sky (100 or more aircraft within 25 miles near New York) never has to fit in its memory at once.
- **Help** tab: how to get back to the page, and how to move the board to a new Wi-Fi.

Saving restarts the board with the new settings. The page only answers when it is asked for as skypuppy3d.local or
by the board's own address, and a save must carry a secret the page was served with that changes each time the
board starts, so a web site open on another computer in the house cannot change the board's settings.

Two boards on the same Wi-Fi both call themselves skypuppy3d.local; while both are at one house, use the address
each board shows when A is pressed.

## Updates

A merge to main is the release. Two minutes after it starts, and once an hour after that, the board reads
`board/i75w/manifest.json` from this repository's main branch on GitHub. When a file's checksum has changed, it
downloads that file beside the old one, checks its size and checksum, and restarts; `startup.py` swaps the new
files in before anything else runs and keeps the old ones aside. When the new version has run for ten minutes, the
old files are cleared away. When it stops three starts in a row before that, `startup.py` puts the old version
back and remembers that list, so the board does not fetch it again; the next change merged to main is tried as
usual. A new app is a new file under `sky/` plus a change to `sky/app.py`, and it arrives the same way.

When the boards should move off GitHub (to skypuppy3d.com through Cloudflare), add `"moved_to":
"https://<address>/"` to the list on main. Every board follows it from its next look. Only this repository on
GitHub and addresses on skypuppy3d.com are ever followed.

Nothing ever connects in to the board, so the home router needs no change and no account is needed. Anything
merged to main reaches every board within the hour, so every change to this folder goes through review first.
`main.py`, `startup.py` and `sky/updater.py` only change over USB.

### Signing

The board holds no certificate list, so its secure connections cannot tell GitHub from an impostor on the way.
So every update list is signed. `manifest.sig` is an RSA signature (3072-bit key, PKCS #1 v1.5, SHA-256) over
`manifest.json` exactly as served, and the board checks it against `update_key.txt`, which goes on the board over
USB and which updates can never replace. The board takes no update at all when:

- it has no `update_key.txt`,
- the signature is missing or doesn't check out,
- or the list's version isn't higher than the one it has.

Every file's checksum is in the signed list, so no file can be swapped on the way either. A `moved_to` counts
only in a signed list, and the new address has to serve lists signed with the same key.

The private key is made once, with openssl, and never goes in this repository. It lives in the repository secret
`BOARD_SIGNING_KEY`, and `.github/workflows/board-sign.yml` signs the list on every change to this folder on main,
board-i75w or board-features and commits `manifest.json`, `manifest.sig` and, the first time, `update_key.txt`. Keep a copy of the key
somewhere safe. A lost key means every board has to be given a new `update_key.txt` over USB.

To sign on a computer instead: `python3 -I tools/board_sign.py --key PATH_TO_KEY.pem`.

`board/i75w_tests/sky_sign_test.py` times one signature check on a board that has its files.

### After changing files

After changing any file in this folder, run these and commit the new list with the change:

    python3 -I tools/board_manifest.py
    python3 -I tools/board_i75w_test.py

## Putting the files on a board by hand

In Thonny, with the board connected (MicroPython (Raspberry Pi Pico) in the bottom right corner), open View, then
Files. In the top half, go to this folder on the computer. Upload each item on its own: Control-click it and choose
"Upload to /", and wait for the progress window to close before the next. On the first board, selecting several items
at once uploaded only `zips.bin`. The items are `main.py`, `startup.py`, `manifest.json`, `zips.bin`, the `sky`
folder and, once signing is set up, `update_key.txt` (without it the board never takes an update). Leave out
`README.md`. Unplug the board and plug it in again to start.

## Where its data comes from

ADSB.lol, then adsb.fi, then airplanes.live for flights (or the house's own antenna first). On the first board test
airplanes.live refused the board, so it is the last fallback; adsb.im, then ADSB.lol for routes; the National Weather Service for weather; MLB's stats service for baseball scores; the time from the
Date those servers send. A flight network that refuses the board (403) is left alone for six hours and one that
says it is busy (429) for two minutes, or as long as it asks up to an hour, while the next one answers. The order
is NETWORKS in `sky/net.py`, an updatable file, so changing it is an ordinary update.
