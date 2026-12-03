# sky_panel_test.py
# skypuppy3d board, panel test: run it from Thonny once the two 64x64 panels are wired to the controller and the
# 5 volt power supply is plugged in. Press button A on the controller to go to the next screen.
#
#   Screen 1: which panel is which. LEFT 1 in red should be on the left, RIGHT 2 in green on the right, both the
#             right way up, with a white frame all the way round.
#   Screen 2: colour bars. They should read red, green, blue, white, yellow, cyan, magenta from left to right.
#   Screen 3: every light white at half the board's brightness cap, to check the power supply holds steady. Half,
#             because two panels fully white at the full cap could ask more than the 5 volt 4 amp supply gives; the
#             board program never lights more than a small part of the screen.
#   Screen 4: a sample flight card, laid out the way the board will show flights.
#
# If the panels stay dark or show noise, change PANEL_TYPE below to "fm6126a" and run it again.
# If red and blue (or other colours) are swapped on screen 2, change COLOUR_ORDER below and run it again.
# If LEFT 1 shows on the right, swap the two panels' places (the cables stay as they are).
# Every run saves PANEL_TYPE and COLOUR_ORDER on the board in panel.txt, which the board program reads, so the last
# run that looked right is what the board uses.

PANEL_TYPE = "generic"      # "generic" or "fm6126a"
COLOUR_ORDER = "rgb"        # "rgb", "rbg", "grb", "gbr", "brg" or "bgr"
BRIGHT = 0.6                # the same cap the board program uses
ALL_WHITE = 0.3             # screen 3, every light at once: kept well inside one 5 volt 4 amp supply

import time
from interstate75 import Interstate75, SWITCH_A

with open("/panel.txt", "w") as f:
    f.write(PANEL_TYPE + " " + COLOUR_ORDER + "\n")

i75 = Interstate75(
    display=Interstate75.DISPLAY_INTERSTATE75_128X64,
    panel_type=Interstate75.PANEL_FM6126A if PANEL_TYPE == "fm6126a" else Interstate75.PANEL_GENERIC,
    color_order=getattr(Interstate75, "COLOR_ORDER_" + COLOUR_ORDER.upper()),
)
g = i75.display
W, H = i75.width, i75.height
print("Panels:", W, "by", H, "lights.", "Panel type:", PANEL_TYPE, "Colour order:", COLOUR_ORDER)


def pen(r, g_, b, level=BRIGHT):
    return g.create_pen(int(r * level), int(g_ * level), int(b * level))


BLACK = g.create_pen(0, 0, 0)
WHITE = pen(255, 255, 255)


def frame():
    g.set_pen(WHITE)
    g.rectangle(0, 0, W, 1)
    g.rectangle(0, H - 1, W, 1)
    g.rectangle(0, 0, 1, H)
    g.rectangle(W - 1, 0, 1, H)


def screen_panels():
    g.set_pen(BLACK)
    g.clear()
    frame()
    g.set_font("bitmap8")
    g.set_pen(pen(255, 0, 0))
    g.text("LEFT", 8, 12, -1, 2)
    g.text("1", 24, 34, -1, 3)
    g.set_pen(pen(0, 255, 0))
    g.text("RIGHT", 66, 12, -1, 2)
    g.text("2", 88, 34, -1, 3)
    g.set_pen(WHITE)
    g.text("TOP", 54, 2, -1, 1)
    # an arrow pointing up on each panel, to show which way up it is
    for x in (52, 116):
        g.triangle(x, 30, x + 8, 30, x + 4, 22)
        g.rectangle(x + 3, 30, 3, 8)
    print("Screen 1: LEFT 1 (red) on the left, RIGHT 2 (green) on the right, both upright, white frame all round.")


def screen_colours():
    g.set_pen(BLACK)
    g.clear()
    bars = ((255, 0, 0, "R"), (0, 255, 0, "G"), (0, 0, 255, "B"), (255, 255, 255, "W"), (255, 255, 0, "Y"),
            (0, 255, 255, "C"), (255, 0, 255, "M"))
    width = W // len(bars)
    g.set_font("bitmap8")
    for i, (r, gg, b, name) in enumerate(bars):
        g.set_pen(pen(r, gg, b))
        g.rectangle(i * width, 0, width, H - 12)
        g.set_pen(WHITE)
        g.text(name, i * width + width // 2 - 3, H - 10, -1, 1)
    print("Screen 2: bars read red, green, blue, white, yellow, cyan, magenta from left to right.")


def screen_white():
    g.set_pen(pen(255, 255, 255, ALL_WHITE))
    g.clear()
    print("Screen 3: every light white at half the brightness cap. It should stay steady, with no flicker or dimming.")


def screen_card():
    g.set_pen(BLACK)
    g.clear()
    g.set_pen(pen(200, 16, 46))
    g.rectangle(1, 2, 40, 40)
    g.set_pen(BLACK)
    g.set_font("bitmap8")
    g.text("DL", 9, 14, -1, 2)
    g.set_pen(pen(200, 16, 46))
    g.text("DL1234", 44, 2, -1, 1)
    g.set_pen(WHITE)
    g.text("Delta", 44, 16, -1, 1)
    g.text("737-800", 44, 30, -1, 1)
    g.set_pen(pen(48, 56, 64, 1))
    g.rectangle(0, 48, W, 1)
    g.set_pen(pen(154, 164, 176))
    g.text("MCO > ATL", 2, 52, -1, 1)
    print("Screen 4: a sample flight card: logo in the left third, flight in the right two thirds, route below.")


screens = (screen_panels, screen_colours, screen_white, screen_card)
i75.set_led(0, 0, 40)
print("Press button A on the controller for the next screen. Click Stop in Thonny to end the test.")
n = 0
while True:
    screens[n % len(screens)]()
    i75.update(g)
    while not i75.switch_pressed(SWITCH_A):
        time.sleep(0.05)
    while i75.switch_pressed(SWITCH_A):
        time.sleep(0.05)
    n += 1
    if n % len(screens) == 0:
        print("That was every screen. Starting again.")
