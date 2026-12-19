# Transitions between screens (Chris, December 8: "wipes or slides or ???", and "just a swap" too). The board draws
# each new screen out of sight, in the drawing buffer, while the panels still show the old one; a transition then
# shows a few frames made from the two. Nothing is drawn again: each frame is copied a row at a time from the old
# screen and the new one, so it is quick on the board.
#
#   slide     the new screen pushes the old one off to the left
#   up        the new screen pushes the old one up
#   curtain   the new screen opens from the middle out over the old one
#   dissolve  the new screen's lights replace the old ones a few at a time, in a scattered order
#   swap      a plain cut, at once
#
# The power budget holds through a transition: a frame is made only of lights from the two screens, so it never asks
# more than both together. When both together would be over the budget, the board just swaps.

KINDS = ('slide', 'up', 'curtain', 'dissolve', 'swap')
SECONDS = 0.5           # how long a transition takes
STEPS = 10              # frames in it, at most
LIGHTS = 8192           # the dissolve's scattered order covers a 128 by 64 screen


def light(buf):
    """The red, green and blue of a whole screen added up, as the power budget counts it. The fourth byte of each
    light, where there is one, is never lit and adds nothing; if it ever held something, the sum is only higher."""
    return sum(buf)


def frame(kind, fb, old, new, step, steps, width, height, bpp):
    """Make frame step (1 to steps) of a transition in fb, from the old screen and the new one (all the same size,
    bpp bytes a light, a row after another). The last step is the new screen whole. Returns False for a kind that
    is not made row by row (dissolve, swap)."""
    row = width * bpp
    if step >= steps:
        fb[:] = new
        return True
    if kind == 'slide':
        s = width * step // steps * bpp
        for y in range(height):
            a = y * row
            fb[a:a + row - s] = old[a + s:a + row]
            fb[a + row - s:a + row] = new[a:a + s]
        return True
    if kind == 'up':
        # a row at a time, so no copy near a whole screen is made (Codex, Dec 19: on a broken-up heap that copy
        # could fail after the two screen buffers were already found)
        shift = height * step // steps
        for y in range(height):
            a, src = y * row, y + shift
            b = (src if src < height else src - height) * row
            fb[a:a + row] = (old if src < height else new)[b:b + row]
        return True
    if kind == 'curtain':
        half = width // 2 * step // steps
        lo, hi = (width // 2 - half) * bpp, (width // 2 + half) * bpp
        fb[:] = old
        for y in range(height):
            a = y * row
            fb[a + lo:a + hi] = new[a + lo:a + hi]
        return True
    return False


def scattered():
    """Every light of the 128 by 64 screen once (0 to 8191), in a scattered order that needs no list: a 13-bit shift
    register runs through 1 to 8191, each spread further by an odd multiplier, and light 0 comes last."""
    n = 1
    for _ in range(LIGHTS - 1):
        yield (n * 1597) & (LIGHTS - 1)
        lsb = n & 1
        n >>= 1
        if lsb:
            n ^= 0x1C80
    yield 0


def dissolve_parts(count, steps):
    """How many lights change at each step of a dissolve, so the steps share them out evenly."""
    return [count * (k + 1) // steps - count * k // steps for k in range(steps)]
