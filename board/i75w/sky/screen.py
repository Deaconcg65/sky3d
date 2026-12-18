# The LED panels: two Adafruit 64x64 panels (product 4732) chained side by side, 128 by 64 lights, driven by the
# Interstate 75 W through Pimoroni's PicoGraphics. A flight card puts the airline's logo, or a coloured badge with its
# code, in the left third and three short lines in the right two thirds, with the route along the bottom. Weather,
# the clock and messages use the whole width.
import math
import gc
import time

from interstate75 import Interstate75, SWITCH_A, SWITCH_B

from sky import logic, wipe

try:
    import qrcode        # Pimoroni's firmware has it; without it the pages that show a code show words only
except ImportError:
    qrcode = None

WHITE = 0xffffff
GREY = 0x9aa4b0
AMBER = 0xffb000
GREEN = 0x40d060
SUN = 0xffc400
MOON = 0xe8e0b0
CLOUD = 0xb8c0cc
RAIN = 0x3b82f6
BOLT = 0xffe000
TREE = 0x1c7a32           # the Christmas scene's tree, trunk, lights and words
TRUNK = 0x6b3a1e
TREE_COLOURS = (0xff3030, 0xffc400, 0x3b82f6, 0xffffff, 0xff7ad9)
TREE_LIGHTS = ((28, 12), (35, 17), (24, 21), (31, 26), (38, 30), (21, 33), (27, 38), (36, 41), (44, 45), (17, 46),
               (31, 47), (24, 43), (40, 36))
XMAS_RED = 0xe23b3b
XMAS_GREEN = 0x3fcf5f
# Santa's sleigh and reindeer, flying left, one character a light: B reindeer, n Rudolph's nose, Y gold (antlers,
# runners, harness), R red, W white, S face, K the sack of presents
REINDEER = (('Y.Y.....', '.YB.....', 'nBBBBBB.', '..BBBBB.', '..B...B.'),
            ('Y.Y.....', '.YB.....', 'nBBBBBB.', '..BBBBB.', '...B.B..'))
SLEIGH = ('.......RRRW.....', '......RRRR......', '......WWWW......', '......SSSS......', '.....WWWWW.KKK..',
          '....RRRRRRRKKKK.', 'YRRRRRRRRRRRRRRR', '.RRRRRRRRRRRRRR.', 'Y..............Y', '.YYYYYYYYYYYYYYY')
CONFETTI = (0xff4d6d, 0xffd24a, 0x4dabf7, 0x51cf66, 0xcc5de8, 0xffffff)   # New Year's confetti, by logic.confetti
GOLD = 0xffd24a
BOTTLE = 0x1f6b40
FOIL = 0xd4a017
LABEL = 0xe8dcc0
SANTA_COLOURS = {'P': 0xff8fab, 'B': 0x8a5a2b, 'n': 0xff2020, 'Y': 0xd4a017, 'R': XMAS_RED, 'W': 0xffffff, 'S': 0xf1c27d,
                 'K': 0x6b3a1e}

# Power. Each board runs from one 5 volt 4 amp supply that feeds the controller and both panels. Adafruit rates one
# 64x64 panel (product 4732) at up to 4 amps with every light fully white, so two panels could ask 8 amps, but most
# screens light only a small share of the lights: a flight card, the clock or a page of words is mostly black. So each
# screen is drawn at full brightness and the board adds up the light it asks for as it draws (each light's red, green
# and blue, over all the lights). If that comes to more than BUDGET_AMPS, the screen is drawn again dimmer, just
# enough to fit, before it reaches the panels. A mostly dark screen shows at full brightness; an all-white screen
# drops to about 0.36 of full. Nothing that goes past the budget is ever shown.
SUPPLY_AMPS = 4.0        # the board's one power supply
PANEL_AMPS = 4.0         # Adafruit's figure for one 64x64 panel, every light white at full brightness
PANELS = 2
CONTROLLER_AMPS = 0.5    # the Interstate 75 W with Wi-Fi on, with room to spare
BUDGET_AMPS = 3.5        # the most any screen may ask, controller included: half an amp inside the supply
CODE_LIGHT = 0x787878     # the lit part of a code to scan: a steady mid grey, so it does not bleed on the panel
CODE_BORDER = 4           # the light border round a code, in code squares, where it fits

BRIGHT = 1.0             # by day: as bright as the budget lets each screen be
NIGHT = 0.6              # late at night: this share of full, still inside the budget


def screen_amps(light):
    """What a screen asks of the supply: light is its lights' red, green and blue added up (0 to 255 each), so an
    all-white screen at full is 128 x 64 x 765."""
    return PANELS * PANEL_AMPS * light / (WIDTH * HEIGHT * 765) + CONTROLLER_AMPS


def fit_level(level, light):
    """The level to draw a screen at so it fits the budget, if it was drawn at level and asked light; None if it fits."""
    amps = screen_amps(light)
    if amps <= BUDGET_AMPS:
        return None
    return level * (BUDGET_AMPS - CONTROLLER_AMPS) / (amps - CONTROLLER_AMPS) * 0.98


# The panel chip and colour order this board's panels need, saved in /panel.txt by board/i75w_tests/sky_panel_test.py
# once its screens look right (for example "generic rgb"). Without that file: generic panels, red-green-blue. The file
# is never in the update list, so updates never change it.
PANEL_FILE = '/panel.txt'
ORDERS = ('rgb', 'rbg', 'grb', 'gbr', 'brg', 'bgr')

WIDTH, HEIGHT = 128, 64
LEFT = 42                 # the left third, for the logo or badge
LOGO = 40                 # logos are 40 by 40 (see logic.LOGO_SIZE)
LINE_Y = (3, 17, 31)      # the three card lines beside the logo
UNDER_Y = (44, 55)        # the two full-width lines under the logo

# Chris's SkyPuppy3D puppy for the waiting screen, from a file the update list carries (made from his artwork, kept
# with it outside the repo): 40 by 40, raw red-green-blue.
BRAND_DIR = '/brand/'
PUPPY_FILE = 'puppy.bin'
PUPPY = 40
PUPPY_AT = (4, 12)        # where the puppy sits on the waiting screen
BALL = 0xf6f1e7           # the collar's white ball
SHOWS_BEHIND = (0x000000, 0x16304f, 0xff7a45, 0xc4562e)   # puppy colours the ball shows over round the back
# The clock's smooth lettering (tools/board_clockfont.py, from the Inter typeface): big digits for the time, small
# letters for the date and AM or PM. Without the files the clock uses the panel's own blocky font.
CLOCK_BIG, CLOCK_SMALL = 'clock_big.bin', 'clock_small.bin'
# Capitals and digits in the same lettering, 12 lights tall, for scoreboard mode's team names and scores. Read only while
# a scoreboard is drawn and not kept, so it takes no memory the rest of the time.
CLOCK_MID = 'clock_mid.bin'
CLOCK_TOP = 10            # where the time's digits start
# The flip clock (an Apps tab choice): grey cards with a dark hinge across the middle, the falling half a shade lighter.
FLIP_CARD, FLIP_FLAP, FLIP_HINGE = 0x22262c, 0x343a42, 0x000000
FLIP_STEPS, FLIP_FRAME = 8, 60    # a flip: 8 pictures 60 thousandths of a second apart


def soft(colour, level):
    r, g, b = (colour >> 16) & 255, (colour >> 8) & 255, colour & 255
    # lift dark airline colours so they still read on black, then scale to the screen's level
    most = max(r, g, b, 1)
    if most < 160:
        lift = 160 / most
        r, g, b = min(255, int(r * lift)), min(255, int(g * lift)), min(255, int(b * lift))
    return (int(r * level) << 16) | (int(g * level) << 8) | int(b * level)


def panel_settings(path=PANEL_FILE):
    """(panel chip, colour order) from /panel.txt: ('generic' or 'fm6126a', one of ORDERS)."""
    chip, order = 'generic', 'rgb'
    try:
        with open(path) as f:
            words = f.read().lower().split()
    except (OSError, ValueError):
        words = []
    if words and words[0] in ('generic', 'fm6126a'):
        chip = words[0]
    if len(words) > 1 and words[1] in ORDERS:
        order = words[1]
    return chip, order


def _ms():
    if hasattr(time, 'ticks_ms'):
        return time.ticks_ms()
    return int(time.time() * 1000)


def _pace(start, due, total):
    """Wait until due thousandths of a second after start, for an even transition. False when the board has fallen
    so far behind that the rest should be skipped."""
    if hasattr(time, 'ticks_diff'):
        late = time.ticks_diff(_ms(), start) - due
    else:
        late = _ms() - start - due
    if late < 0:
        if hasattr(time, 'sleep_ms'):
            time.sleep_ms(-late)
        else:
            time.sleep(-late / 1000)
    return late < total // 2


def _random(n):
    """A number from 0 to n - 1, from the board's own random source."""
    try:
        import random
        return random.getrandbits(16) % n
    except (ImportError, AttributeError):
        return _ms() % n


class Lights:
    """Stands in front of PicoGraphics: everything is drawn as asked, and the light each screen asks for is added up
    (PicoGraphics can't be read back). Shapes count their whole box and words half of theirs, so the sum is never
    less than what lights."""

    def __init__(self, g):
        self.g = g
        self.light = 0
        self.weight = 0

    def __getattr__(self, name):
        return getattr(self.g, name)

    def create_pen(self, r, g, b):
        return (self.g.create_pen(r, g, b), r + g + b)

    def set_pen(self, pen):
        self.g.set_pen(pen[0])
        self.weight = pen[1]

    def clear(self):
        self.g.clear()
        self.light = WIDTH * HEIGHT * self.weight

    def _box(self, w, h):
        if w > 0 and h > 0:
            self.light += min(w, WIDTH) * min(h, HEIGHT) * self.weight

    def rectangle(self, x, y, w, h):
        self.g.rectangle(x, y, w, h)
        self._box(w, h)

    def pixel(self, x, y):
        self.g.pixel(x, y)
        self.light += self.weight

    def circle(self, x, y, r):
        self.g.circle(x, y, r)
        self._box(2 * r + 1, 2 * r + 1)

    def triangle(self, x1, y1, x2, y2, x3, y3):
        self.g.triangle(x1, y1, x2, y2, x3, y3)
        self._box(max(x1, x2, x3) - min(x1, x2, x3) + 1, max(y1, y2, y3) - min(y1, y2, y3) + 1)

    def text(self, text, x, y, wrap=-1, scale=1):
        self.g.text(text, x, y, wrap, scale)
        self._box(self.g.measure_text(text, scale), 4 * scale)   # half the 8-tall row: letters light well under half


def budget(draw):
    """Wraps each screen: if the screen came to more light than the budget, draw it again at the level that fits."""
    def run(self, *a, **k):
        self.redo = None
        for _ in range(4):
            draw(self, *a, **k)
            if self.redo is None:
                break
            self.dim, self.redo = self.redo, None
            self.shown = None
        self.dim = None
    return run


class Screen:
    def __init__(self, i75=None):
        """i75 is the panels' driver when sky/app.py has already made it (app.early_panels); otherwise it is made
        here, from /panel.txt."""
        if i75 is None:
            chip, order = panel_settings()
            i75 = Interstate75(
                display=Interstate75.DISPLAY_INTERSTATE75_128X64,
                panel_type=Interstate75.PANEL_FM6126A if chip == 'fm6126a' else Interstate75.PANEL_GENERIC,
                color_order=getattr(Interstate75, 'COLOR_ORDER_' + order.upper()))
        self.i75 = i75
        self.real = self.i75.display
        self.g = Lights(self.real)
        self.level = BRIGHT       # day or night
        self.drawn = BRIGHT       # the level the screen showing now was drawn at, after the budget
        self.dim, self.redo = None, None
        self.shown = None
        self.logo_name, self.logo = None, None
        self.puppy, self.puppy_tried, self.face = None, False, None
        self.fonts = {}           # the clock's smooth lettering, read from the brand folder when first wanted
        self.flip_was = None      # what the flip clock showed last, so a change can flip
        self.allow_buffers = True  # sky/app.py holds the transitions back until the internet has answered
        self.wipes = True         # transitions between screens (the owner can turn them off)
        self.pending = None       # the transition the next screen shows with (change)
        self.fb, self.last, self.nxt, self.bpp = None, None, None, 0
        self.no_buffers = False
        self.wipe_shown = None    # the last transition shown, for the checks
        self.slow = set()         # transitions this board could not keep up with: left out from then on
        self.step, self.ball = 0, None

    # ---------- small helpers ----------

    def night(self, on):
        level = NIGHT if on else BRIGHT
        if level != self.level:
            self.level = level
            self.shown = None    # draw again at the new brightness

    def pen(self, colour, lift=True):
        level = self.drawn
        if lift:
            colour = soft(colour, level)
        else:
            colour = (int(((colour >> 16) & 255) * level) << 16 | int(((colour >> 8) & 255) * level) << 8
                      | int((colour & 255) * level))
        self.g.set_pen(self.g.create_pen((colour >> 16) & 255, (colour >> 8) & 255, colour & 255))

    def _fits(self, text, width, font='bitmap8', scale=1):
        self.g.set_font(font)
        return self.g.measure_text(text, scale) <= width

    def line(self, text, x, y, width, colour, scale=1):
        """One line of text that never runs past its space: the normal font, then a smaller one, then cut short."""
        if not text:
            return
        self.pen(colour)
        if scale > 1 and not self._fits(text, width, 'bitmap8', scale):
            scale = 1
        if self._fits(text, width, 'bitmap8', scale):
            self.g.text(text, x, y, -1, scale)
            return
        if self._fits(text, width, 'bitmap6'):
            self.g.text(text, x, y + 1, -1, 1)
            return
        while len(text) > 1 and not self._fits(text, width, 'bitmap6'):
            text = text[:-1]
        self.g.text(text, x, y + 1, -1, 1)

    def _start(self, key):
        if key == self.shown:
            return False
        self.shown = key
        self.drawn = self.dim if self.dim is not None else self.level
        self.g.set_pen(self.g.create_pen(0, 0, 0))
        self.g.clear()
        return True

    def _finish(self, check=True):
        if check:
            self.redo = fit_level(self.drawn, self.g.light)
            if self.redo is not None:
                return           # too bright for the supply: budget draws it again dimmer, and this never shows
        kind, self.pending = self.pending, None
        if kind and kind != 'swap' and self._buffers():
            self._transition(kind)
        else:
            self.i75.update(self.real)
        if self.fb is not None:
            self.last[:] = self.fb       # what the panels show now: the next transition starts from it

    # ---------- transitions between screens (sky/wipe.py) ----------

    def change(self, cut=False):
        """The next screen drawn is a new one: show it with a transition, picked at random, or a plain swap when cut
        (a flight that has just come overhead goes up at once) or when transitions are off."""
        kinds = [k for k in wipe.KINDS if k not in self.slow]
        if cut or not self.wipes:
            self.pending = 'swap'
        else:
            self.pending = kinds[_random(len(kinds))]

    def _buffers(self):
        """The panels' drawing buffer and two copies of a screen, made once; False where the firmware does not let
        the buffer be read, or memory is short, and then every change is a plain swap."""
        if self.fb is None and not self.no_buffers:
            if not self.allow_buffers:
                return False      # not yet: the board's first asks of the internet need the memory more
            self.no_buffers = True
            try:
                fb = memoryview(self.real)
                size = len(fb)
                if size in (WIDTH * HEIGHT * 3, WIDTH * HEIGHT * 4):
                    self.last, self.nxt = bytearray(size), bytearray(size)
                    self.last[:] = fb
                    self.fb, self.bpp, self.no_buffers = fb, size // (WIDTH * HEIGHT), False
            except (TypeError, ValueError, MemoryError, AttributeError):
                self.fb, self.last, self.nxt = None, None, None
        return self.fb is not None

    def drop_buffers(self):
        """Give back the two screen copies the transitions use (two thirds of a screen's memory or more each), for
        good: after this every change is a plain swap. Called when the internet could not be reached for lack of
        memory, since a secure connection needs a big piece of it."""
        self.fb, self.last, self.nxt, self.no_buffers = None, None, None, True
        if self.pending and self.pending != 'swap':
            self.pending = 'swap'
        gc.collect()

    def _transition(self, kind):
        """Show the new screen, now in the drawing buffer, coming in over the old one, in wipe.STEPS frames over
        wipe.SECONDS. A plain swap instead when the two screens together would be over the power budget. A board
        too slow to keep up shows fewer frames, never a slower transition."""
        fb, old, new = self.fb, self.last, self.nxt
        new[:] = fb
        if screen_amps(wipe.light(old) + wipe.light(new)) > BUDGET_AMPS:
            self.wipe_shown = 'swap'
            self.i75.update(self.real)
            return
        self.wipe_shown = kind
        steps, start = wipe.STEPS, _ms()
        total = int(wipe.SECONDS * 1000)
        whole = False
        if kind == 'dissolve':
            fb[:] = old
            order, parts, bpp = wipe.scattered(), wipe.dissolve_parts(wipe.LIGHTS, steps), self.bpp
            for k in range(steps):
                for _ in range(parts[k]):
                    i = next(order) * bpp
                    fb[i:i + bpp] = new[i:i + bpp]
                self.i75.update(self.real)
                whole = k == steps - 1
                if not _pace(start, (k + 1) * total // steps, total):
                    break
        else:
            for k in range(1, steps + 1):
                wipe.frame(kind, fb, old, new, k, steps, WIDTH, HEIGHT, self.bpp)
                self.i75.update(self.real)
                whole = k == steps
                if not _pace(start, k * total // steps, total):
                    break
        if not whole:                    # it fell behind: straight to the new screen, and not this one again
            fb[:] = new
            self.i75.update(self.real)
            self.slow.add(kind)

    def _load_logo(self, name):
        if name == self.logo_name:
            return self.logo
        self.logo_name, self.logo = name, None
        if name:
            try:
                with open('/' + name, 'rb') as f:
                    data = f.read(LOGO * LOGO * 3 + 1)
                if len(data) == LOGO * LOGO * 3:
                    self.logo = data
            except (OSError, MemoryError):
                pass
        return self.logo

    def _badge(self, text, colour, logo_name):
        if logo_name == '@sleigh':
            self._sleigh_badge()
            return
        logo = self._load_logo(logo_name)
        if logo is not None:
            i = 0
            for y in range(LOGO):
                for x in range(LOGO):
                    r, g, b = logo[i], logo[i + 1], logo[i + 2]
                    i += 3
                    if r or g or b:
                        self.pen((r << 16) | (g << 8) | b, lift=False)
                        self.g.pixel(1 + x, 2 + y)
            return
        # no logo file: a block in the airline's colour with its code in black on it
        self.pen(colour)
        self.g.rectangle(1, 2, LOGO, LOGO)
        self.g.set_pen(self.g.create_pen(0, 0, 0))
        self.g.set_font('bitmap8')
        scale = 2 if self.g.measure_text(text, 2) <= LOGO - 4 else 1
        if self.g.measure_text(text, scale) > LOGO - 2:
            self.g.set_font('bitmap6')
            scale = 1
        w = self.g.measure_text(text, scale)
        h = 8 * scale
        self.g.text(text, 1 + (LOGO - w) // 2, 2 + (LOGO - h) // 2, -1, scale)

    def _climb_mark(self, climb, x, y):
        if climb > 0:
            self.pen(GREEN)
            self.g.triangle(x, y + 6, x + 6, y + 6, x + 3, y)
        elif climb < 0:
            self.pen(AMBER)
            self.g.triangle(x, y, x + 6, y, x + 3, y + 6)

    # ---------- what the apps show ----------

    @budget
    def flight(self, badge, lines, under, climb=0, colour=WHITE, flash=False):
        """A flight card, laid out like the boards Chris picked: the badge or logo top left, three lines beside it
        (the flight number in colour, the route codes, the aircraft type) and two full-width lines under it, from
        logic.card. climb puts the climb mark after the first line under the logo (the height turn). flash outlines
        the card in white for a flight that has just come overhead."""
        under = tuple(under) + ('', '')
        key = ('f', badge, tuple(lines), under[:2], climb, colour, flash)
        if not self._start(key):
            return
        self._badge(badge[0], badge[1], badge[2])
        x = LEFT + 2
        width = WIDTH - x - 1
        for i, text in enumerate(lines[:3]):
            self.line(text, x, LINE_Y[i], width, colour if i == 0 else (WHITE if i == 1 else GREY))
        labels = [t[0] for t in under[:2] if isinstance(t, tuple)]
        if labels:
            # a labelled pair, like From Boston / To Washington: small grey labels, the names in white, lined up
            self.g.set_font('bitmap8')
            at = 2 + max(self.g.measure_text(t, 1) for t in labels) + 4
            for i, pair in enumerate(under[:2]):
                if isinstance(pair, tuple) and pair[1]:
                    self.line(pair[0], 2, UNDER_Y[i], at - 4, GREY)
                    self.line(pair[1], at, UNDER_Y[i], WIDTH - at - 1, WHITE)
            under = ('', '')
        for i, text in enumerate(under[:2]):
            w = WIDTH - 4 - (9 if (i == 0 and climb) else 0)
            self.line(text, 2, UNDER_Y[i], w, WHITE if i == 0 else GREY)
            if i == 0 and climb and text:
                self.g.set_font('bitmap8')
                tw = min(self.g.measure_text(text, 1), w)
                self._climb_mark(climb, 2 + tw + 2, UNDER_Y[i] + 1)
        if flash:
            self.pen(WHITE)
            self.g.rectangle(0, 0, WIDTH, 1)
            self.g.rectangle(0, HEIGHT - 1, WIDTH, 1)
            self.g.rectangle(0, 0, 1, HEIGHT)
            self.g.rectangle(WIDTH - 1, 0, 1, HEIGHT)
        self._finish()

    @budget
    def page(self, top, lines, top_colour=WHITE, colour=GREY):
        """A full-width page: a heading, then up to four lines under it (weather, messages, setup steps)."""
        key = ('p', top, tuple(lines), top_colour, colour)
        if not self._start(key):
            return
        self.line(top, 2, 3, WIDTH - 4, top_colour)
        for i, text in enumerate(lines[:4]):
            self.line(text, 2, 18 + 12 * i, WIDTH - 4, colour)
        self._finish()

    # ---------- smooth lettering ----------

    def _font(self, name, keep=True):
        """(height, {character: (width, advance, start in the data)}, data) for one of the clock's lettering files,
        or None when it is missing or does not read right. keep False reads it without keeping it."""
        if not keep and name not in self.fonts:
            font = self._font(name)
            del self.fonts[name]
            return font
        if name not in self.fonts:
            font = None
            try:
                with open(BRAND_DIR + name, 'rb') as f:
                    data = f.read()
                h, n, i, letters = data[0], data[1], 2, {}
                for _ in range(n):
                    ch, w, adv = chr(data[i]), data[i + 1], data[i + 2]
                    letters[ch] = (w, adv, i + 3)
                    i += 3 + w * h
                if i == len(data) and h:
                    font = (h, letters, data)
            except (OSError, MemoryError, IndexError):
                pass
            self.fonts[name] = font
        return self.fonts[name]

    def soft_width(self, font, text):
        h, letters, _ = font
        w = 0
        for i, ch in enumerate(text):
            g = letters.get(ch)
            if g:
                w += g[0] if i == len(text) - 1 else g[1]
        return w

    def soft_has(self, font, text):
        """True when the lettering has every letter of text (a name with a letter it lacks uses the panel's font)."""
        return bool(font) and all(ch in font[1] for ch in text)

    def soft_fit(self, font, text, width):
        """text, cut short until it fits in width."""
        while text and self.soft_width(font, text) > width:
            text = text[:-1].rstrip()
        return text

    def soft_text(self, font, text, x, y, colour, rows=None):
        """Words in smooth lettering: each light at its own brightness, so the edges are soft rather than stepped.
        Each row of a letter goes out as runs of one brightness. rows, when given, is (row of the lettering, where
        on the screen) pairs: only those rows are drawn, there (the flip clock squeezes a falling card this way)."""
        h, letters, data = font
        r, g, b = (colour >> 16) & 255, (colour >> 8) & 255, colour & 255
        level = self.drawn
        pens = [None] + [self.g.create_pen(int(r * level * k / 15), int(g * level * k / 15), int(b * level * k / 15))
                         for k in range(1, 16)]
        if rows is None:
            rows = [(row, y + row) for row in range(h)]
        for ch in text:
            gl = letters.get(ch)
            if not gl:
                continue
            w, adv, start = gl
            for row, at in rows:
                if not 0 <= row < h:
                    continue
                i = start + row * w
                col = 0
                while col < w:
                    k = data[i + col]
                    run = 1
                    while col + run < w and data[i + col + run] == k:
                        run += 1
                    if k:
                        self.g.set_pen(pens[k])
                        self.g.rectangle(x + col, at, run, 1)
                    col += run
            x += adv

    @budget
    def clock(self, time_text, date_text, note=''):
        """The time, AM or PM, and the date. note, when there is one, says in small amber letters under the date
        why the internet is not answering."""
        key = ('c', time_text, date_text, note)
        if not self._start(key):
            return
        big, small = self._font(CLOCK_BIG), self._font(CLOCK_SMALL)
        if big and small:
            self._smooth_clock(big, small, time_text, date_text, note)
        else:
            self.g.set_font('bitmap8')
            scale = 3 if self.g.measure_text(time_text, 3) <= WIDTH - 4 else 2
            w = self.g.measure_text(time_text, scale)
            self.pen(WHITE)
            self.g.text(time_text, (WIDTH - w) // 2, 10 - (4 if note else 0), -1, scale)
            self.line(date_text, 2, 46 - (6 if note else 0), WIDTH - 4, WHITE)
            if note:
                self.line(note, 2, 54, WIDTH - 4, AMBER)
        self._finish()

    def _smooth_clock(self, big, small, time_text, date_text, note=''):
        """The time in big smooth digits with AM or PM small beside it, and the date under it in crisp full-bright
        letters, shortened until it fits ("Wednesday, September 30", then "Wednesday, Sep 30", then "Wed, Sep 30")."""
        top = CLOCK_TOP - (4 if note else 0)
        digits, _, ampm = time_text.partition(' ')
        tw = self.soft_width(big, digits)
        aw = self.soft_width(small, ampm) + 3 if ampm else 0
        x = (WIDTH - tw - aw) // 2
        self.soft_text(big, digits, x, top, WHITE)
        if ampm:
            self.soft_text(small, ampm, x + tw + 3, top, WHITE)
        self._fit_small(small, self._date_forms(date_text), top + big[0] + 8, WHITE)
        if note:
            self._fit_small(small, (note,), 53, AMBER)

    def _date_forms(self, date_text):
        day, _, rest = date_text.partition(', ')
        month, _, num = rest.partition(' ')
        if not rest:
            return (date_text,)
        return (date_text, '%s, %s %s' % (day, month[:3], num), '%s, %s %s' % (day[:3], month[:3], num))

    def _fit_small(self, small, forms, y, colour):
        """The first of forms that fits across the screen, centred (the last one, cut short, if none does)."""
        for d in forms:
            w = self.soft_width(small, d)
            if w <= WIDTH - 4 or d == forms[-1]:
                while w > WIDTH - 4 and len(d) > 1:
                    d = d[:-1]
                    w = self.soft_width(small, d)
                self.soft_text(small, d, max(2, (WIDTH - w) // 2), y, colour)
                return

    # ---------- flip clock ----------

    def flip_clock(self, time_text, date_text, note=''):
        """The time on cards, like a flip clock: hours, minutes and AM or PM on big cards, the day and the date on
        small ones under them. When a card's words change while the flip clock is showing, its top half falls
        over the hinge and the new bottom half drops into place, in about half a second."""
        now = (time_text, date_text, note)
        was, self.flip_was = self.flip_was, now
        if was is not None and was != now and self.shown and self.shown[0] == 'f' and self.shown[-1] is None:
            for k in range(1, FLIP_STEPS):
                start = _ms()
                self._flip(time_text, date_text, note, was, k / FLIP_STEPS)
                _pace(start, FLIP_FRAME, FLIP_FRAME)
        self._flip(time_text, date_text, note, None, None)

    def _flip_cards(self, time_text, date_text, note):
        """(x, y, width, height, words, colour, big) for each card."""
        digits, _, ampm = time_text.partition(' ')
        hours, _, mins = digits.partition(':')
        if ampm:
            cards = [(1, 0, 50, 41, hours, WHITE, True), (54, 0, 50, 41, mins, WHITE, True),
                     (107, 0, 20, 41, ampm, WHITE, False)]
        else:
            cards = [(1, 0, 61, 41, hours, WHITE, True), (66, 0, 61, 41, mins, WHITE, True)]
        if note:
            cards.append((1, 44, 126, 20, note, AMBER, False))
        else:
            day, _, rest = date_text.partition(', ')
            month, _, num = rest.partition(' ')
            cards += [(1, 44, 40, 20, day[:3].upper(), WHITE, False),
                      (44, 44, 83, 20, ('%s %s' % (month[:3], num)).upper() if rest else date_text.upper(), WHITE,
                       False)]
        return cards

    @budget
    def _flip(self, time_text, date_text, note, was, t):
        if not self._start(('f', time_text, date_text, note, t)):
            return
        big, small = self._font(CLOCK_BIG), self._font(CLOCK_SMALL)
        new = self._flip_cards(time_text, date_text, note)
        old = self._flip_cards(*was) if was is not None else new
        for i, card in enumerate(new):
            gone = old[i] if i < len(old) and old[i][:4] == card[:4] else card
            font = (big if card[6] else small) or None
            self._card(card, gone[4], font, t if gone[4] != card[4] else None)
        self._finish()

    def _card(self, card, old_words, font, t):
        x, y, w, h, words, colour, _ = card
        half = h // 2
        self.pen(FLIP_CARD, lift=False)
        self.g.rectangle(x, y, w, h)
        self.pen(FLIP_HINGE, lift=False)
        self.g.rectangle(x, y + half, w, 1)          # the hinge, under the words on a small card
        if font is None:                            # no lettering file: the panel's own font, no flip
            self.g.set_font('bitmap8')
            tw = self.g.measure_text(words, 1)
            self.pen(colour)
            self.g.text(words, x + max(0, (w - tw) // 2), y + (h - 8) // 2, -1, 1)
        else:
            tall = font[0] if font[0] > 16 else 8    # the digits fill their lettering; capitals are 8 lights tall
            top = (h - tall) // 2

            def place(words):
                return x + max(0, (w - self.soft_width(font, words)) // 2)

            def rows(card_rows, squeeze=None):
                # card row -> lettering row; squeeze maps where each row shows to the card row it shows
                out = []
                for at in card_rows:
                    src = squeeze(at) if squeeze else at
                    out.append((src - top, y + at))
                return out

            new_top, new_bottom = range(0, half), range(half + 1, h)
            if t is None:
                self.soft_text(font, words, place(words), 0, colour, rows(range(h)))
            elif t < 0.5:
                # the new top half waits behind; the old top falls toward the hinge; the old bottom still shows
                self.soft_text(font, words, place(words), 0, colour, rows(new_top))
                self.soft_text(font, old_words, place(old_words), 0, colour, rows(new_bottom))
                fall = max(1, int(round(half * (1 - t * 2))))
                self.pen(FLIP_FLAP, lift=False)
                self.g.rectangle(x, y + half - fall, w, fall)
                self.soft_text(font, old_words, place(old_words), 0, colour,
                               rows(range(half - fall, half), lambda at: (at - half + fall) * half // fall))
            else:
                # the new bottom half drops from the hinge over the old one
                below = h - half - 1
                drop = max(1, int(round(below * (t * 2 - 1))))
                self.soft_text(font, words, place(words), 0, colour, rows(new_top))
                self.soft_text(font, old_words, place(old_words), 0, colour, rows(new_bottom))
                self.pen(FLIP_FLAP, lift=False)
                self.g.rectangle(x, y + half + 1, w, drop)
                self.soft_text(font, words, place(words), 0, colour,
                               rows(range(half + 1, half + 1 + drop),
                                    lambda at: half + 1 + (at - half - 1) * below // drop))
        if font is not None and font[0] > 16:
            self.pen(FLIP_HINGE, lift=False)
            self.g.rectangle(x, y + half, w, 1)      # the hinge cuts through the big digits, as on a real one
        self.pen(0, lift=False)
        for cx, cy in ((x, y), (x + w - 1, y), (x, y + h - 1), (x + w - 1, y + h - 1)):
            self.g.pixel(cx, cy)                     # rounded corners

    # ---------- weather ----------

    def _cloud(self, x, y, s, colour=CLOUD):
        self.pen(colour)
        self.g.circle(x + s * 35 // 100, y + s * 50 // 100, max(2, s * 20 // 100))
        self.g.circle(x + s * 60 // 100, y + s * 42 // 100, max(2, s * 25 // 100))
        self.g.rectangle(x + s * 15 // 100, y + s * 50 // 100, s * 70 // 100, max(2, s * 22 // 100))

    def icon(self, kind, x, y, s):
        """A little weather picture, s lights square, from logic.sky_kind: sun, moon, partly, partlymoon, cloud,
        rain, storm, snow, fog or wind."""
        c, r = s // 2, max(2, s * 28 // 100)
        if kind in ('sun', 'partly'):
            rr = r if kind == 'sun' else max(2, s * 20 // 100)
            ray = max(1, s // 10)
            gap = rr + max(1, s // 14)
            edge = gap + ray * 2              # the rays' reach from the middle, kept inside the square
            cx, cy = (x + c, y + c) if kind == 'sun' else (x + edge, y + edge)
            self.pen(SUN)
            self.g.circle(cx, cy, rr)
            self.g.rectangle(cx - ray // 2, cy - gap - ray * 2, ray, ray * 2)
            self.g.rectangle(cx - ray // 2, cy + gap, ray, ray * 2)
            self.g.rectangle(cx - gap - ray * 2, cy - ray // 2, ray * 2, ray)
            self.g.rectangle(cx + gap, cy - ray // 2, ray * 2, ray)
            if kind == 'partly':
                self._cloud(x + s // 6, y + s // 4, s * 5 // 6)
        elif kind in ('moon', 'partlymoon'):
            cx, cy = (x + c, y + c) if kind == 'moon' else (x + s * 35 // 100, y + s * 35 // 100)
            rr = r if kind == 'moon' else max(2, s * 22 // 100)
            self.pen(MOON)
            self.g.circle(cx, cy, rr)
            self.g.set_pen(self.g.create_pen(0, 0, 0))
            self.g.circle(cx + rr // 2 + 1, cy - rr // 3, rr)
            if kind == 'partlymoon':
                self._cloud(x + s // 6, y + s // 4, s * 5 // 6)
        elif kind == 'fog' or kind == 'wind':
            self.pen(CLOUD)
            h = max(1, s // 10)
            for i, (left, long_) in enumerate(((1, 8), (0, 10), (2, 7))):
                self.g.rectangle(x + s * left // 10, y + s * (3 + 2 * i) // 10, s * long_ // 10, h)
        elif kind in ('cloud', 'rain', 'storm', 'snow'):
            self._cloud(x, y - (s // 8 if kind != 'cloud' else 0), s)
            bottom = y + s * 78 // 100
            if kind == 'rain':
                self.pen(RAIN)
                for i in range(3):
                    self.g.rectangle(x + s * (3 + 2 * i) // 10, bottom, max(1, s // 14), max(2, s // 6))
            elif kind == 'snow':
                self.pen(WHITE)
                for i in range(3):
                    self.g.rectangle(x + s * (3 + 2 * i) // 10, bottom + (i % 2), max(1, s // 12), max(1, s // 12))
            elif kind == 'storm':
                self.pen(BOLT)
                mx = x + s // 2
                self.g.triangle(mx, bottom - 2, mx - s // 6, bottom + s // 8, mx + 1, bottom + s // 8)
                self.g.triangle(mx - 1, bottom + s // 8, mx + s // 6, bottom + s // 8, mx - 2, bottom + s // 4)

    @budget
    def weather_now(self, info):
        """The weather now: its picture, the temperature, the words for it, and today's high and low (logic.
        weather_info and logic.high_low_text)."""
        from sky import logic
        hl = logic.high_low_text(info)
        town = info.get('town') or ''
        key = ('w', info.get('kind'), info.get('temp'), info.get('words'), hl, town)
        if not self._start(key):
            return
        if info.get('kind'):
            self.icon(info['kind'], 3, 3, 28)
        big, small = self._font(CLOCK_BIG), self._font(CLOCK_SMALL)
        if info.get('temp') is not None and big and small:
            self._big_temp(big, small, info['temp'], 1 if town else 5)
        elif info.get('temp') is not None:
            t = '%dF' % info['temp']
            self.g.set_font('bitmap8')
            scale = 3 if self.g.measure_text(t, 3) <= WIDTH - 40 else 2
            w = self.g.measure_text(t, scale)
            self.pen(WHITE)
            self.g.text(t, 36 + (WIDTH - 38 - w) // 2, 2 if town else 6, -1, scale)
        if town:                                  # the town under the temperature, such as Redding, CT
            self.g.set_font('bitmap8')
            tw = min(self.g.measure_text(town, 1), WIDTH - 38)
            self.line(town, 36 + (WIDTH - 38 - tw) // 2, 29, WIDTH - 38, GREY)
        self.line(info.get('words', ''), 2, 40 if town else 36, WIDTH - 4, WHITE)
        self.line(hl, 2, 52, WIDTH - 4, GREY)
        self._finish()

    def _big_temp(self, big, small, temp, y):
        """The temperature in the clock's big digits, centred right of the picture, with an F half their height
        raised beside them, level with their tops. Below zero, a minus bar goes in front."""
        f = self._font(CLOCK_MID, keep=False)
        if not self.soft_has(f, 'F'):
            f = small
        small = f
        digits = str(abs(temp))
        dw = self.soft_width(big, digits)
        minus = 9 if temp < 0 else 0
        fw = self.soft_width(small, 'F')
        w = minus + dw + 3 + fw
        x = 36 + (WIDTH - 38 - w) // 2
        if minus:
            self.pen(WHITE)
            self.g.rectangle(x, y + big[0] // 2 - 1, 7, 3)
        self.soft_text(big, digits, x + minus, y, WHITE)
        self.soft_text(small, 'F', x + minus + dw + 3, y + 1, WHITE)

    @budget
    def forecast(self, days):
        """The next five days in columns: the day, its picture, the high and the low. days from logic.weather_info.
        Fewer days (a short forecast) get wider columns."""
        key = ('d', tuple(days))
        if not self._start(key):
            return
        days = days[:logic.FORECAST_DAYS]
        col = WIDTH // max(3, len(days))
        left = (WIDTH - col * max(3, len(days))) // 2
        size = 18 if col >= 24 else 16
        self.g.set_font('bitmap8')
        for i, (name, hi, lo, kind) in enumerate(days):
            x = left + i * col
            self.pen(WHITE)
            self.g.text(name, x + (col - self.g.measure_text(name, 1)) // 2, 2, -1, 1)
            if kind:
                self.icon(kind, x + (col - size) // 2, 13, size)
            hi_t = '%d' % hi
            self.pen(WHITE)
            self.g.text(hi_t, x + (col - self.g.measure_text(hi_t, 1)) // 2, 37, -1, 1)
            if lo is not None:
                lo_t = '%d' % lo
                self.pen(GREY)
                self.g.text(lo_t, x + (col - self.g.measure_text(lo_t, 1)) // 2, 50, -1, 1)
        self._finish()

    @budget
    def cities(self, rows, offset=0):
        """Weather around the country: each city a picture, its name and its temperature, three to the screen. With
        more, offset (logic.city_scroll) is how far the list has scrolled up; the first city follows the last."""
        key = ('u', tuple(rows), offset)
        if not self._start(key):
            return
        n = len(rows)
        spots = [(i, 1 + i * logic.CITY_ROW - offset) for i in range(n)]
        if n > logic.CITIES_SHOWN:
            spots += [(i, y + n * logic.CITY_ROW) for i, y in spots]
        self.g.set_font('bitmap8')
        for i, y in spots:
            if y <= -logic.CITY_ROW or y >= HEIGHT:
                continue
            name, temp, kind, words = (tuple(rows[i]) + ('',))[:4]
            if kind:
                self.icon(kind, 2, y + 2, 16)
            t = '%dF' % temp
            self.g.set_font('bitmap8')
            tw = self.g.measure_text(t, 1)
            top = y + 2 if words else y + 6       # the name and temperature, with the sky in words under them
            self.pen(WHITE)
            self.g.text(t, WIDTH - 2 - tw, top, -1, 1)
            self.line(name, 22, top, WIDTH - 26 - tw, WHITE)
            if words:
                self.line(words, 22, y + 11, WIDTH - 24, GREY)
        self._finish()

    def _say(self, font, text, x, y, width, colour, right=False):
        """One line of words in smooth lettering, cut to width, against x or, with right, ending at x. Without the
        lettering, or for a word with a letter it lacks, the panel's own font (placed as the old screens placed it,
        one light lower)."""
        if self.soft_has(font, text):
            text = self.soft_fit(font, text, width)
            self.soft_text(font, text, x - self.soft_width(font, text) if right else x, y, colour)
            return
        self.g.set_font('bitmap8')
        w = min(self.g.measure_text(text, 1), width)
        self.line(text, x - w if right else x, y + 1, width, colour)

    def _wide(self, font, text):
        """How wide text is in the lettering, or in the panel's font when the lettering lacks a letter of it."""
        if self.soft_has(font, text):
            return self.soft_width(font, text)
        self.g.set_font('bitmap8')
        return self.g.measure_text(text, 1)

    @budget
    def scores(self, rows, offset=0):
        """The owner's games today, three to the screen like the weather cities: the visiting team over the home
        team, each with its score, and the inning, quarter, start time or Final beside them (amber while it is being
        played), with the sport over it. All in the clock's lettering. With more than three, offset
        (logic.city_scroll) is how far the list has scrolled up."""
        key = ('s', tuple(rows), offset)
        if not self._start(key):
            return
        small = self._font(CLOCK_SMALL)
        n = len(rows)
        spots = [(i, 1 + i * logic.CITY_ROW - offset) for i in range(n)]
        if n > logic.CITIES_SHOWN:
            spots += [(i, y + n * logic.CITY_ROW) for i, y in spots]
        for i, y in spots:
            if y <= -logic.CITY_ROW or y >= HEIGHT:
                continue
            away, away_runs, home, home_runs, state, live = rows[i][:6]
            tag = logic.row_parts(rows[i])[0]
            played = away_runs is not None or home_runs is not None
            # the state ("P2 11:04") takes the right side, the scores end just left of it, and the names get the rest;
            # a game not yet started has no scores, so its start ("Mon 1:00PM") may use their room too
            room = 46 if played else min(68, self._wide(small, state) + 2)
            right = WIDTH - 6 - room
            runs_w = max(self._wide(small, str(r)) for r in (away_runs, home_runs)) if played else 0
            for name, runs, line_y in ((away, away_runs, y - 1), (home, home_runs, y + 9)):
                self._say(small, name, 2, line_y, right - runs_w - (4 if played else 0) - 2, WHITE)
                if runs is not None:
                    self._say(small, str(runs), right, line_y, 20, WHITE, right=True)
            if tag:
                self._say(small, tag, WIDTH - 2, y - 1, room, GREY, right=True)
                self._say(small, state, WIDTH - 2, y + 9, room, AMBER if live else GREY, right=True)
            else:
                self._say(small, state, WIDTH - 2, y + 4, room, AMBER if live else GREY, right=True)
        self._finish()

    @budget
    def scoreboard(self, row):
        """One live game of the owner's teams, big, for scoreboard mode: each team's name in capitals with its score
        in large figures, all in the clock's lettering, then the inning, quarter or period and its clock in amber,
        the sport, and a line such as "2 out" or "3rd & 7"."""
        away, a, home, b, state, live = row[:6]
        tag, mine, extra = logic.row_parts(row)
        key = ('sb', tuple(row))
        if not self._start(key):
            return
        mid, small = self._font(CLOCK_MID, keep=False), self._font(CLOCK_SMALL)
        for name, score, y in ((away, a, 3), (home, b, 23)):
            t = '' if score is None else str(score)
            if self.soft_has(mid, t) and self.soft_has(small, name):
                sw = self.soft_width(mid, t) if t else 0
                if t:
                    self.soft_text(mid, t, WIDTH - 2 - sw, y, WHITE)
                big = name.upper()
                if self.soft_has(mid, big) and self.soft_width(mid, big) <= WIDTH - 10 - sw:
                    self.soft_text(mid, big, 2, y, WHITE)
                else:           # a long name such as Buccaneers: the smaller letters, in the middle of its row
                    self._say(small, name, 2, y + 2, WIDTH - 10 - sw, WHITE)
                continue
            self.g.set_font('bitmap8')
            sw = self.g.measure_text(t, 2) if t else 0
            if t:
                self.pen(WHITE)
                self.g.text(t, WIDTH - 2 - sw, y, -1, 2)
            self.line(name, 2, y, WIDTH - 8 - sw, WHITE, 2)
        mid = None
        self.pen(GREY)
        self.g.rectangle(2, 42, WIDTH - 4, 1)
        self._say(small, state, 2, 44, 80, AMBER if live else WHITE)
        if tag:
            self._say(small, tag, WIDTH - 2, 44, 40, GREY, right=True)
        if extra:
            self._say(small, extra, 2, 53, WIDTH - 4, GREY)
        self._finish()

    # ---------- holiday scenes ----------

    def holiday(self, scene, ms, info=0):
        """One frame of a holiday scene, ms thousandths of a second in (logic.holidays_today). info is what
        logic.holiday_info gives: the new year, the night of Hanukkah, or whether it is dark on the Fourth."""
        draw = {'christmas': self.christmas, 'valentine': self.valentine, 'stpatrick': self.st_patrick,
                'easter': self.easter, 'halloween': self.halloween, 'thanksgiving': self.thanksgiving}.get(scene)
        if draw:
            draw(ms)
        elif scene == 'newyear':
            self.new_year(ms, info)
        elif scene == 'hanukkah':
            self.hanukkah(ms, info)
        elif scene == 'july4':
            self.july4(ms, info)
        elif scene == 'birthday':
            age, name = info if isinstance(info, tuple) else (0, '')
            self.birthday(ms, age, name)

    def _words(self, words, x0):
        """A scene's words, each centred between x0 and the right edge: (text, colour, top) in the smooth lettering,
        or the plain font when the lettering file is missing."""
        small = self._font(CLOCK_SMALL)
        for word, colour, y in words:
            if small:
                w = self.soft_width(small, word)
                self.soft_text(small, word, x0 + max(0, (WIDTH - x0 - w) // 2), y, colour)
            else:
                self.g.set_font('bitmap8')
                w = min(self.g.measure_text(word, 1), WIDTH - x0)
                self.line(word, x0 + (WIDTH - x0 - w) // 2, y + 2, WIDTH - x0, colour)

    def _heart(self, cx, cy, r, colour):
        """A heart r lights across each lobe, its lobes' middle at (cx, cy)."""
        self.pen(colour, lift=False)
        self.g.circle(cx - r, cy, r)
        self.g.circle(cx + r, cy, r)
        self.g.triangle(cx - 2 * r, cy + 1, cx + 2 * r, cy + 1, cx, cy + 2 * r + 2)

    def _twinkles(self, ms, spots):
        for k, (x, y) in enumerate(spots):
            if (ms // 300 + k) % 3:
                self.pen(0xfff2a0 if k % 2 else GREY, lift=False)
                self.g.pixel(x, y)

    @budget
    def hanukkah(self, ms, night=1):
        """Hanukkah: a menorah with the helper candle and one more candle each night, flames flickering."""
        if not self._start(('hanukkah', ms // 60, night)):
            return
        g = self.g
        night = max(1, min(8, night or 1))
        self._twinkles(ms, ((4, 4), (60, 8), (14, 12), (50, 2), (40, 60)))
        self.pen(FOIL, lift=False)
        g.rectangle(6, 44, 53, 2)                  # the arms' bar, the stem and the foot
        g.rectangle(31, 44, 3, 12)
        g.rectangle(24, 56, 17, 3)
        order = (8, 7, 6, 5, 3, 2, 1, 0)           # candles go in from the right, one more each night
        lit = set(order[:night]) | {4}
        for k in range(9):
            x = 8 + k * 6
            top = 22 if k == 4 else 28             # the helper candle stands taller, in the middle
            g.rectangle(x - 1, 42, 4, 2)           # the cup
            if k not in lit:
                continue
            self.pen(0x9ec5fe if k != 4 else WHITE, lift=False)
            g.rectangle(x, top, 2, 42 - top)
            flick = (ms // 110 + k * 3) % 3
            self.pen(0xffc400, lift=False)
            g.rectangle(x, top - 4 + (flick == 2), 2, 3)
            self.pen(0xff7a1a if flick else 0xfff2a0, lift=False)
            g.pixel(x + (flick == 1), top - 5 + (flick == 2))
            self.pen(FOIL, lift=False)
        self._words((('Happy', WHITE, 6), ('Hanukkah', 0x4dabf7, 22), ('Night %d' % night, GREY, 40)), 62)
        self._finish()

    @budget
    def valentine(self, ms):
        """Valentine's Day: a big heart beating and little hearts floating up."""
        if not self._start(('valentine', ms // 60)):
            return
        for i in range(10):                        # little hearts rising, swaying
            x, y, _, _ = logic.confetti(i * 3 + 1, ms // 3)
            y = HEIGHT - 4 - y
            if -4 < y < HEIGHT:
                self._sprite(('.R.R.', 'RRRRR', '.RRR.', '..R..'), x, y, 1, {'R': 'P'} if i % 2 else None)
        beat = (ms % 1000) < 140 or 260 < (ms % 1000) < 400
        self._heart(28, 24, 9 if beat else 8, XMAS_RED)
        self._words((('Happy', 0xff8fab, 6), ("Valentine's", XMAS_RED, 22), ('Day', 0xff8fab, 40)), 58)
        self._finish()

    @budget
    def st_patrick(self, ms):
        """St. Patrick's Day: a big shamrock and gold sparkling round it."""
        if not self._start(('patrick', ms // 60)):
            return
        g = self.g
        self.pen(0x2f9e44, lift=False)
        leaves = (((23, 9), (33, 9), (18, 10, 38, 10, 28, 25)), ((13, 22), (13, 32), (12, 17, 12, 37, 27, 27)),
                  ((43, 22), (43, 32), (44, 17, 44, 37, 29, 27)))
        for one, two, tri in leaves:               # each leaf a heart pointing in to the middle
            g.circle(one[0], one[1], 5)
            g.circle(two[0], two[1], 5)
            g.triangle(*tri)
        for k in range(26):                        # the stem, curving down
            y = 27 + k
            g.rectangle(28 + (k * k) // 120, y, 2, 1)
        self.pen(0x51cf66, lift=False)
        for cx, cy in ((22, 8), (11, 21), (41, 21)):
            g.pixel(cx, cy)
            g.pixel(cx + 1, cy)
        for k in range(8):                         # gold sparkles coming and going
            x, y, _, _ = logic.confetti(k * 5 + 2, ms // 4)
            if (ms // 200 + k) % 3 and y < HEIGHT:
                self.pen(GOLD if k % 2 else 0xfff2a0, lift=False)
                g.pixel(x, y)
        self._words((('Happy', GOLD, 6), ("St. Patrick's", 0x51cf66, 22), ('Day', GOLD, 40)), 54)
        self._finish()

    @budget
    def easter(self, ms):
        """Easter: the sun rising behind a cross on a green hill, with painted eggs in the grass."""
        if not self._start(('easter', ms // 80)):
            return
        g = self.g
        rise = min(ms // 120, 12)                  # the sun comes up over the first second and a half
        self.pen(0xffd24a, lift=False)
        g.circle(14, 50 - rise, 8)
        self.pen(0xffe8a0, lift=False)
        for k in range(8):                         # its rays turn slowly
            a = ms / 2000 + k * 0.785
            g.pixel(14 + int(13 * math.cos(a)), 50 - rise + int(13 * math.sin(a)))
        self.pen(0x2b8a3e, lift=False)
        g.circle(36, 80, 30)                       # the hill
        g.rectangle(0, 56, 62, 8)
        self.pen(WHITE, lift=False)
        g.rectangle(36, 22, 3, 30)                 # the cross on the hill
        g.rectangle(30, 28, 15, 3)
        for x, colour in ((8, 0xff8fab), (46, 0x74c0fc), (54, 0xffe066)):
            self.pen(colour, lift=False)
            g.rectangle(x, 56, 4, 6)
            g.rectangle(x - 1, 57, 6, 4)
            self.pen(WHITE, lift=False)
            g.rectangle(x - 1, 59, 6, 1)
        self._words((('Happy', 0xcc99ff, 6), ('Easter', 0xffe066, 22), ('He is Risen', WHITE, 40)), 62)
        self._finish()

    @budget
    def july4(self, ms, dark=0):
        """The Fourth of July: fireworks bursting in red, white, blue and gold, more of them after dark."""
        if not self._start(('july4', ms // 50, dark)):
            return
        g = self.g
        shells = 5 if dark else 3
        for k in range(shells):
            period = 2100 + k * 370
            t = (ms + k * 900) % period
            lap = (ms + k * 900) // period
            bx = 14 + ((lap * 37 + k * 53) % 100)
            by = 10 + ((lap * 17 + k * 29) % 24)
            colour = (XMAS_RED, WHITE, 0x4dabf7, GOLD)[(lap + k) % 4]
            if t < 500:                            # the shell going up
                self.pen(0xffe8a0, lift=False)
                g.pixel(bx, HEIGHT - 1 - (HEIGHT - 1 - by) * t // 500)
                continue
            age = t - 500
            if age > 1300:
                continue
            fade = max(0.2, 1 - (age / 1300) ** 2)
            c = (int(((colour >> 16) & 255) * fade) << 16 | int(((colour >> 8) & 255) * fade) << 8 |
                 int((colour & 255) * fade))
            self.pen(c, lift=False)
            r = 2 + age * 15 // 1000
            drop = age * age // 200000             # the sparks start to fall
            for n in range(20):
                a = n * 0.31416
                g.pixel(bx + int(r * math.cos(a)), by + int(r * math.sin(a)) + drop)
            if age < 700:                          # a bright heart to each burst at first
                self.pen(WHITE if colour != WHITE else GOLD, lift=False)
                for n in range(8):
                    a = n * 0.785 + 0.39
                    g.pixel(bx + int(r * 0.5 * math.cos(a)), by + int(r * 0.5 * math.sin(a)) + drop)
        self._words((('Happy 4th of July', WHITE, 50),), 0)
        self._finish()

    @budget
    def halloween(self, ms):
        """Halloween: a glowing jack-o'-lantern under a moon, with bats flapping by."""
        if not self._start(('halloween', ms // 60)):
            return
        g = self.g
        self.pen(0xfff3bf, lift=False)
        g.circle(50, 9, 5)                         # the moon
        self.pen(0x000000, lift=False)
        g.circle(53, 7, 5)
        self.pen(0xf76707, lift=False)
        g.circle(19, 44, 12)                       # the pumpkin
        g.circle(33, 44, 12)
        g.circle(26, 44, 13)
        self.pen(0x2f9e44, lift=False)
        g.rectangle(25, 28, 3, 4)
        glow = 0xffd43b if (ms // 130) % 4 else 0xffa94d
        self.pen(glow, lift=False)
        g.triangle(16, 42, 22, 42, 19, 36)         # the eyes, the nose and the grin
        g.triangle(30, 42, 36, 42, 33, 36)
        g.triangle(24, 47, 28, 47, 26, 43)
        g.rectangle(15, 50, 23, 3)
        self.pen(0xf76707, lift=False)
        g.rectangle(20, 50, 2, 2)
        g.rectangle(30, 50, 2, 2)
        bats = (('B...B', 'BBBBB', '.B.B.'), ('.....', 'BBBBB', 'B.B.B'))
        for k in range(2):
            x = WIDTH - ((ms * (22 + 9 * k) // 1000 + k * 70) % (WIDTH + 20))
            y = 4 + 10 * k + int(2 * math.sin(ms / 300 + k))
            for r, row in enumerate(bats[(ms // 160 + k) % 2]):
                for c, ch in enumerate(row):
                    if ch == 'B' and 0 <= x + c < WIDTH:
                        self.pen(0x9775fa, lift=False)
                        g.pixel(x + c, y + r)
        self._words((('Happy', 0xff922b, 14), ('Halloween', 0xb197fc, 32)), 60)
        self._finish()

    @budget
    def thanksgiving(self, ms):
        """Thanksgiving: a turkey with its tail fanned out, and autumn leaves falling."""
        if not self._start(('thanks', ms // 60)):
            return
        g = self.g
        for k in range(14):                        # leaves falling and swinging
            x, y, c, upright = logic.confetti(k * 2 + 3, ms // 2)
            if -2 < y < HEIGHT:
                self.pen((0xe8590c, 0xc92a2a, 0xfab005, 0x8a5a2b)[c % 4], lift=False)
                g.rectangle(x, y, 2, 2 if upright else 1)
        for k, colour in enumerate((0xc92a2a, 0xe8590c, 0xfab005, 0xe8590c, 0xc92a2a)):
            a = 3.6 + k * 0.55                     # the tail, fanned out behind
            self.pen(colour, lift=False)
            g.circle(24 + int(15 * math.cos(a)), 34 + int(15 * math.sin(a)), 6)
        self.pen(0x8a5a2b, lift=False)
        g.circle(24, 38, 10)                       # the body and the head
        g.circle(30, 26, 4)
        self.pen(0xfab005, lift=False)
        g.triangle(34, 25, 37, 26, 34, 27)         # the beak, the feet
        g.rectangle(20, 48, 2, 6)
        g.rectangle(27, 48, 2, 6)
        self.pen(XMAS_RED, lift=False)
        g.rectangle(33, 28, 2, 4)                  # the wattle
        self.pen(WHITE, lift=False)
        g.pixel(31, 25)
        self._words((('Happy', 0xff922b, 14), ('Thanksgiving', 0xfab005, 32)), 46)
        self._finish()

    def _confetti(self, ms, pieces=40):
        for i in range(pieces):
            x, y, c, upright = logic.confetti(i, ms)
            if -2 < y < HEIGHT:
                self.pen(CONFETTI[c], lift=False)
                self.g.rectangle(x, y, 1 if upright else 2, 2 if upright else 1)

    def _bottle(self, ms, x=10):
        """A bottle of champagne at x. The cork pops a little after the scene starts and flies off with a spray;
        then bubbles keep rising from the neck."""
        g = self.g
        self.pen(BOTTLE, lift=False)
        g.rectangle(x, 34, 13, 24)                 # the body
        g.rectangle(x + 1, 31, 11, 3)              # the shoulders
        g.rectangle(x + 3, 28, 7, 3)
        g.rectangle(x + 4, 20, 5, 8)               # the neck
        self.pen(LABEL, lift=False)
        g.rectangle(x + 1, 41, 11, 8)
        self.pen(FOIL, lift=False)
        g.rectangle(x + 4, 18, 5, 5)               # the foil
        g.rectangle(x + 2, 44, 9, 2)               # a gold band on the label
        neck = x + 6
        if ms < 500:                               # the cork, about to go
            self.pen(0xc8a36b, lift=False)
            g.rectangle(neck - 1, 15 - (ms // 250), 3, 3)
            return
        t = ms - 500
        if t < 900:                                # the cork flies up and away, with a spray of champagne
            self.pen(0xc8a36b, lift=False)
            g.rectangle(neck - 1 + t // 60, 15 - t // 25, 3, 3)
            for k in range(10):
                dx = (k - 4) * t // 220
                dy = -t // 30 + (t * t) // 40000 + (k % 3)
                self.pen(GOLD if k % 2 else WHITE, lift=False)
                g.pixel(neck + dx, 16 + dy)
        for k in range(5):                         # bubbles rising from the neck
            by = 16 - ((ms // 40 + k * 7) % 16)
            bx = neck + ((k * 3 + ms // 300) % 3) - 1
            self.pen(0xfff2a0 if k % 2 else WHITE, lift=False)
            g.pixel(bx, by)

    def _cake(self, ms, lit=5):
        """A birthday cake on the left: two layers with pink frosting and sprinkles, five candles on top, the first
        lit of them flickering."""
        g = self.g
        self.pen(0x8a5a2b, lift=False)
        g.rectangle(4, 46, 28, 12)                 # the bottom layer
        self.pen(0xf3d9b1, lift=False)
        g.rectangle(7, 35, 22, 11)                 # the top layer
        self.pen(0xff8fb1, lift=False)
        g.rectangle(4, 45, 28, 3)                  # the frosting, dripping a little
        g.rectangle(7, 34, 22, 3)
        for x in (6, 13, 21, 28):
            g.rectangle(x, 48, 2, 2)
        for x in (9, 17, 24):
            g.rectangle(x, 37, 2, 2)
        self.pen(0x5c3d1e, lift=False)
        g.rectangle(2, 58, 32, 2)                  # the plate
        for k, x in enumerate((8, 12, 17, 22, 26)):
            self.pen(CONFETTI[k % 4], lift=False)
            g.rectangle(x, 27, 2, 7)               # a candle
            if k < lit:
                up = (ms // 120 + k) % 3 == 0
                self.pen(0xffa94d, lift=False)
                g.rectangle(x, 23 - up, 2, 3)     # its flame
                self.pen(0xfff3bf, lift=False)
                g.pixel(x, 24 - up)

    @budget
    def birthday(self, ms, age=0, name='', burst=False):
        """A birthday: confetti falling, a cake with candles, and Happy Birthday with the age (26 today!), taking
        turns with the name when there is one. burst is the midnight moment: the candles light one by one and the
        confetti is thicker."""
        third = logic.birthday_words(age, name, ms)[2]
        if not self._start(('bd', ms, third, burst)):
            return
        self._confetti(ms, 60 if burst else 30)
        self._cake(ms, min(5, 1 + ms // 400) if burst else 5)
        words = (('Happy', GOLD, 4), ('Birthday!', WHITE, 22)) + (((third, 0xff8fb1, 40),) if third else ())
        self._words(words, 36)
        self._finish()

    @budget
    def new_year(self, ms, year=0):
        """New Year's: confetti falling, a bottle of champagne popping, and "Happy New Year" with the new year."""
        if not self._start(('ny', ms, year)):
            return
        self._confetti(ms)
        self._bottle(ms)
        small = self._font(CLOCK_SMALL)
        words = (('Happy', GOLD, 6), ('New Year!', WHITE, 22)) + (((str(year), GOLD, 40),) if year else ())
        for word, colour, y in words:
            if small:
                w = self.soft_width(small, word)
                self.soft_text(small, word, 34 + (94 - w) // 2, y, colour)
            else:
                self.g.set_font('bitmap8')
                w = self.g.measure_text(word, 1)
                self.pen(colour)
                self.g.text(word, 34 + (94 - w) // 2, y + 2, -1, 1)
        self._finish()

    @budget
    def countdown(self, n, ms=0):
        """The last ten seconds of the year: the number in big smooth digits, and a row of ten lights going out."""
        if not self._start(('count', n, ms // 250)):
            return
        big, small = self._font(CLOCK_BIG), self._font(CLOCK_SMALL)
        text = str(n)
        if big:
            w = self.soft_width(big, text)
            self.soft_text(big, text, (WIDTH - w) // 2, 20, GOLD)
        else:
            self.g.set_font('bitmap8')
            w = self.g.measure_text(text, 3)
            self.pen(GOLD)
            self.g.text(text, (WIDTH - w) // 2, 22, -1, 3)
        top = 'New Year in'
        if small:
            w = self.soft_width(small, top)
            self.soft_text(small, top, (WIDTH - w) // 2, 3, WHITE)
        else:
            self.line(top, 2, 4, WIDTH - 4, WHITE)
        for k in range(logic.COUNTDOWN):
            self.pen(GOLD if k < n else 0x30343a, lift=False)
            self.g.rectangle(19 + k * 9, 56, 5, 3)
        if (ms // 250) % 2 and n <= 3:                 # the last three blink a sparkle round the number
            self.pen(WHITE, lift=False)
            for sx, sy in ((40, 22), (88, 26), (44, 44), (84, 46)):
                self.g.pixel(sx, sy)
        self._finish()

    def _sprite(self, rows, x, y, scale=1, swap=None):
        """Draw a little picture given as rows of letters (SANTA_COLOURS), scale lights to a letter; '.' is
        nothing. swap changes one letter's colour for another's (Rudolph's nose on the other reindeer)."""
        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                if ch == '.':
                    continue
                if swap and ch in swap:
                    ch = swap[ch]
                px, py = x + c * scale, y + r * scale
                if px + scale <= 0 or px >= WIDTH or py + scale <= 0 or py >= HEIGHT:
                    continue
                self.pen(SANTA_COLOURS[ch], lift=False)
                self.g.rectangle(px, py, scale, scale)

    def _sleigh(self, x, y, ms):
        """Santa's sleigh and three reindeer, Rudolph in front, at (x, y), galloping, with a twinkle behind."""
        legs = (ms // 180) % 2
        for i in range(3):
            self._sprite(REINDEER[(legs + i) % 2], x + 9 * i, y + 4, 1, None if i == 0 else {'n': 'B'})
        self.pen(SANTA_COLOURS['Y'], lift=False)
        for hx in range(x + 7, x + 28):              # the harness, from Rudolph back to the sleigh
            if 0 <= hx < WIDTH and (hx - x) % 9 in (6, 7, 8):
                self.g.pixel(hx, y + 7)
        self._sprite(SLEIGH, x + 28, y, 1)
        for k in range(3):                           # a little trail of sparkles behind
            sx, sy = x + 46 + 4 * k + (ms // 120 + k) % 2, y + 3 + (k * 3 + ms // 200) % 4
            if 0 <= sx < WIDTH and ((ms // 150) + k) % 3:
                self.pen(0xfff2a0 if k == 0 else GREY, lift=False)
                self.g.pixel(sx, sy)

    def _sleigh_badge(self):
        """Santa's flight card has his sleigh where an airline's logo goes."""
        self._sprite(SLEIGH, 5, 12, 2)
        self.pen(0xfff2a0, lift=False)
        for sx, sy in ((5, 5), (32, 8), (20, 3), (37, 36), (3, 36)):
            self.g.pixel(sx, sy)

    @budget
    def christmas(self, ms):
        """Christmas: snow falling past a lit tree with a twinkling star, Santa's sleigh and reindeer flying over it,
        "Merry Christmas" beside it. Mostly dark, so it asks little of the supply."""
        if not self._start(('xmas', ms)):
            return
        g = self.g
        self.pen(0xdfe6ee, lift=False)                     # snow on the ground
        g.rectangle(0, 58, WIDTH, 6)
        self.pen(TRUNK, lift=False)
        g.rectangle(29, 51, 7, 7)
        self.pen(TREE, lift=False)
        for apex, base, half in ((7, 23, 10), (14, 36, 15), (24, 51, 20)):
            g.triangle(32, apex, 32 - half, base, 32 + half, base)
        for i in range(36):                                 # the snow, behind the words
            x, y, bright = logic.snowflake(i, ms)
            if 0 <= y < 58:
                self.pen(WHITE if bright else GREY, lift=False)
                g.pixel(x, y)
        step = ms // 350
        for i, (x, y) in enumerate(TREE_LIGHTS):            # the lights take turns to twinkle
            if (step + i) % 4:
                self.pen(TREE_COLOURS[(i + step // 4) % len(TREE_COLOURS)], lift=False)
                g.rectangle(x, y, 2, 1)
        star = SUN if (ms // 250) % 2 else 0xfff2a0
        self.pen(star, lift=False)
        g.rectangle(31, 2, 3, 5)
        g.rectangle(29, 4, 7, 1)
        sx, sy = logic.sleigh_spot(ms)                       # Santa, flying over the tree
        if sx < WIDTH:
            self._sleigh(sx, sy, ms)
        small = self._font(CLOCK_SMALL)
        for word, colour, y in (('Merry', XMAS_RED, 16), ('Christmas', XMAS_GREEN, 32)):
            if small:
                w = self.soft_width(small, word)
                self.soft_text(small, word, 64 + (64 - w) // 2, y, colour)
            else:
                self.g.set_font('bitmap8')
                w = self.g.measure_text(word, 1)
                self.pen(colour)
                self.g.text(word, 64 + (64 - w) // 2, y + 2, -1, 1)
        self._finish()

    # ---------- codes to scan ----------

    def _code(self, text, x, y, most):
        """A code a phone camera reads (a QR code) for text, drawn dark on a lit square inside most by most lights
        at (x, y). Each square of the code is as many whole lights across as fit with a light border at least three
        squares wide round it (four where there is room): a camera needs that border, and squares of two or three
        lights read far better than single lights on a panel. The light is a steady mid grey, not full white, so the
        lit lights do not bleed into the dark squares. Returns its width, or 0 when the firmware has no QR code
        module or the code does not fit."""
        if qrcode is None:
            return 0
        try:
            code = qrcode.QRCode()
            code.set_text(text)
            size, _ = code.get_size()
        except Exception:   # the module's own errors
            return 0
        scale = border = 0
        for s in (3, 2, 1):
            b = min(CODE_BORDER, (most // s - size) // 2)
            if b >= 3 or (s == 1 and b >= 1):
                scale, border = s, b
                break
        if not scale:
            return 0
        full = (size + 2 * border) * scale
        self.pen(CODE_LIGHT, lift=False)
        self.g.rectangle(x, y, full, full)
        self.g.set_pen(self.g.create_pen(0, 0, 0))
        for my in range(size):
            run = None
            for mx in range(size + 1):
                dark = mx < size and code.get_module(mx, my)
                if dark and run is None:
                    run = mx
                elif not dark and run is not None:
                    self.g.rectangle(x + (run + border) * scale, y + (my + border) * scale, (mx - run) * scale, scale)
                    run = None
        return full

    @budget
    def code_page(self, text, lines, heading=''):
        """A code to scan on the left, words on the right. Without the QR code module: the heading and the words
        across the page."""
        key = ('q', text, tuple(lines), heading)
        if not self._start(key):
            return
        w = self._code(text, 0, 0, HEIGHT)
        if w:
            x = w + 3
            for i, t in enumerate(lines[:5]):
                self.line(t, x, 4 + 12 * i, WIDTH - x - 1, WHITE if i < len(lines) - 1 else GREY)
        else:
            self.line(heading, 2, 3, WIDTH - 4, WHITE)
            for i, t in enumerate(lines[:4]):
                self.line(t, 2, 18 + 12 * i, WIDTH - 4, GREY)
        self._finish()

    # ---------- the waiting puppy ----------

    def _runs(self, data, width, x0, y0, rows):
        """Draw a raw picture a row at a time, each run of one colour as one rectangle; black is left dark."""
        for y in range(rows):
            base = y * width * 3
            x = 0
            while x < width:
                i = base + x * 3
                r, g, b = data[i], data[i + 1], data[i + 2]
                end = x + 1
                while end < width and data[base + end * 3] == r and data[base + end * 3 + 1] == g and \
                        data[base + end * 3 + 2] == b:
                    end += 1
                if r or g or b:
                    self.pen((r << 16) | (g << 8) | b, lift=False)
                    self.g.rectangle(x0 + x, y0 + y, end - x, 1)
                x = end

    def _load_puppy(self):
        if not self.puppy_tried:
            self.puppy_tried = True
            try:
                with open(BRAND_DIR + PUPPY_FILE, 'rb') as f:
                    data = f.read(PUPPY * PUPPY * 3 + 1)
                if len(data) == PUPPY * PUPPY * 3:
                    self.puppy = data
                    self.face = logic.face_spans(data, PUPPY)
            except (OSError, MemoryError):
                pass
        return self.puppy

    def _puppy_at(self, x, y):
        i = (y * PUPPY + x) * 3
        d = self.puppy
        return (d[i] << 16) | (d[i + 1] << 8) | d[i + 2]

    def _hidden(self, x, y, under):
        """Whether the ball, round the back of the collar, is out of sight here: behind his head (anywhere across his
        face on that row, so the nose never lights up) or behind his ears."""
        span = self.face[y]
        return under not in SHOWS_BEHIND or (span is not None and span[0] <= x <= span[1])

    def _ball(self, draw):
        """Draw the collar's ball where it is now (draw True), or put back the puppy under it (draw False)."""
        if self.ball is None:
            return
        bx, by, behind = self.ball
        for y in range(by - 1, by + 2):
            for x in range(bx - 1, bx + 2):
                if not (0 <= x < PUPPY and 0 <= y < PUPPY):
                    continue
                under = self._puppy_at(x, y)
                colour = under
                if draw and not (behind and self._hidden(x, y, under)):
                    colour = BALL
                if colour:
                    self.pen(colour, lift=False)
                else:
                    self.g.set_pen(self.g.create_pen(0, 0, 0))
                self.g.pixel(PUPPY_AT[0] + x, PUPPY_AT[1] + y)

    @budget
    def waiting(self, top, bottom='', colour=WHITE):
        """A waiting screen (starting up, joining the Wi-Fi, updating, restarting): Chris's puppy, whose collar ball
        goes round each time spin is called, with two lines beside it. Without the puppy's file, a plain message."""
        if self._load_puppy() is None:
            self.show(top, bottom, colour)
            return
        if not self._start(('wait', top, bottom, colour)):
            return
        self._runs(self.puppy, PUPPY, PUPPY_AT[0], PUPPY_AT[1], PUPPY)
        x = PUPPY_AT[0] + PUPPY + 6
        self.line(top, x, 22, WIDTH - x - 1, colour)
        self.line(bottom, x, 34, WIDTH - x - 1, GREY)
        self.ball = logic.ball_spot(self.step)
        self._ball(True)
        self._finish()

    def spin(self):
        """Move the ball one step round the collar, if the waiting screen is showing."""
        if not self.shown or self.shown[0] != 'wait' or self.puppy is None:
            return
        self._ball(False)
        self.step += 1
        self.ball = logic.ball_spot(self.step)
        self._ball(True)
        self._finish(check=False)    # nine lights moving round: the screen's light hardly changes

    def spin_for(self, seconds, every=0.1):
        """Keep the ball going round for this long, instead of a plain wait."""
        steps = max(1, int(seconds / every))
        for _ in range(steps):
            self.spin()
            time.sleep(every)

    def show(self, top, bottom='', top_colour=WHITE, bottom_colour=GREY):
        """Two lines, the way the 64 tall board shows a message: kept so every message reads the same."""
        self.page(top, [bottom] if bottom else [], top_colour, bottom_colour)

    def button(self, which):
        """Whether button A or B on the board is held now."""
        return self.i75.switch_pressed(SWITCH_A if which == 'A' else SWITCH_B)

    def led(self, r, g, b):
        try:
            self.i75.set_led(r, g, b)
        except Exception:   # an older firmware with no light on the board
            pass
