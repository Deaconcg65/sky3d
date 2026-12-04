# skypuppy3d LED flight board: Interstate 75 W version

The same flight board as `board/CIRCUITPY`, moved to a Pimoroni Interstate 75 W (RP2350) running Pimoroni's own
MicroPython, with two Adafruit 64x64 panels (product 4732, 3 mm pitch) chained side by side: 128 by 64 lights.

A flight card puts the airline's logo, or a badge in its colour with its two-letter code, in the left third, and
three lines in the right two thirds. The card turns every 3 seconds between the airline page (flight number,
airline, aircraft) and the flight page (height with a climbing or descending mark, speed, distance). The route runs
along the bottom. Weather, the clock and messages use the whole width. A flight overhead, within 3 miles and below
12,000 feet, takes over the screen until it has passed.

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

Adafruit rates each 64x64 panel at up to 4 amps with every light fully white, 8 amps for two. The board program
caps every colour at 0.4 of full (MAX_LEVEL in sky/screen.py), so even an all-white screen asks 3.2 amps for the
panels, and with half an amp for the controller the worst case is 3.7 of the supply's 4 amps. The panel test uses
the same cap, and its all-white screen shows that worst case so the supply can be checked. Don't raise the cap.

To load files with Thonny, plug the Mac's USB-C cable into the controller. Pimoroni recommends keeping the panels'
supply connected while programming, so the panels don't draw from the Mac.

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

## The bottom line

A flight card's bottom line shows the towns its airports serve ("Orlando > Atlanta") when they fit, otherwise the
airport codes. On the flight page of a flight within 5 miles it shows which way the flight is going and its climb
rate instead ("Flying NE  +1,800 fpm").

## Buttons

- **A** held while plugging in: setup mode.
- **B** held while plugging in: nothing starts, for Thonny.
- **BOOT** held while tapping **RST**: the firmware drive (RP2350), for putting new firmware on.

## Setting it up where it hangs

1. Plug the board in. Its screen says to join the Wi-Fi network **skypuppy3d-setup** with a phone.
2. On the phone, join that network, then open Safari and go to **192.168.4.1**.
3. Pick the home Wi-Fi, type its password and the ZIP code, and tap **Save and restart**.

The board's radio only hears 2.4 GHz networks. If the password was wrong, the board comes back to setup by itself.
To change the Wi-Fi later, hold **A** while plugging the board in.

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
`BOARD_SIGNING_KEY`, and `.github/workflows/board-sign.yml` signs the list on every change to this folder on main or
board-i75w and commits `manifest.json`, `manifest.sig` and, the first time, `update_key.txt`. Keep a copy of the key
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
airplanes.live refused the board, so it is the last fallback; adsb.im, then ADSB.lol for routes; the National Weather Service for weather; the time from the
Date those servers send. A flight network that refuses the board (403) is left alone for six hours and one that
says it is busy (429) for two minutes, or as long as it asks up to an hour, while the next one answers. The order
is NETWORKS in `sky/net.py`, an updatable file, so changing it is an ordinary update.
