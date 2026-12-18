"""Makes the clock's smooth lettering for the board: brand/clock_big.bin (the time's digits, also the weather's
temperature), brand/clock_small.bin (the date, AM and PM, and the game scores list, drawn crisp: each light fully on
or off) and brand/clock_mid.bin (capitals and digits for scoreboard mode, crisp too), from the Inter typeface (SIL Open Font License 1.1, https://rsms.me/inter/), drawn soft-edged
at the panel's own size so the clock reads smooth rather than blocky.

Run: python3 -I tools/board_clockfont.py [path to Inter fonts]  (needs Pillow)

Each file: the line height H, the number of letters N, then for each letter its character, its width W, how far the
next letter starts (its advance), and H rows of W brightness levels, 0 (dark) to 15 (full), one byte each."""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'board', 'i75w', 'brand')
FONTS = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/fonts/opentype/inter'

BIG = ('InterDisplay-SemiBold.otf', 26, '0123456789:')     # digits 26 lights tall
CRISP = 7      # a small letter's light is on where the letter covers about half of it or more (levels 0 to 15)
MID = ('Inter-SemiBold.otf', 12, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 &.\'-')   # capitals 12 tall
SMALL = ('Inter-SemiBold.otf', 8, 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 ,.:-!\'/&')   # capitals 8 tall


def font_for(name, cap):
    """The font at the size whose capitals (and digits) are cap lights tall."""
    size = cap
    while True:
        f = ImageFont.truetype(os.path.join(FONTS, name), size)
        top, bottom = f.getbbox('H')[1], f.getbbox('H')[3]
        if bottom - top >= cap:
            return f
        size += 1


def ink(f, ch, top, height):
    """The letter drawn on its own: (left edge of its ink from where it is drawn, ink width, picture)."""
    img = Image.new('L', (f.size * 3, height), 0)
    ImageDraw.Draw(img).text((f.size, -top), ch, font=f, fill=255)
    box = img.getbbox()
    if not box:
        return 0, 0, None
    return box[0] - f.size, box[2] - box[0], img.crop((box[0], 0, box[2], height))


def glyphs(name, cap, chars, tabular=False, crisp=False):
    f = font_for(name, cap)
    top = min(f.getbbox(c)[1] for c in chars if c != ' ')         # the highest ink, round tops included
    # the line: from there to the lowest ink (the descenders of g, y and comma, when there are any)
    height = max(f.getbbox(c)[3] for c in chars if c != ' ') - top
    cell = max(ink(f, d, top, height)[1] for d in '0123456789') if tabular else 0
    out = []
    for ch in chars:
        left, w, img = ink(f, ch, top, height)
        if img is None:                         # the space
            out.append((ch, 0, max(2, int(round(f.getlength(ch)))), b''))
            continue
        if tabular and ch.isdigit():            # every digit the same width, so the time does not jiggle
            pic = Image.new('L', (cell, height), 0)
            pic.paste(img, ((cell - w) // 2, 0))
            img, w, adv = pic, cell, cell + 2
        elif tabular and tabular != 'digits':
            adv = w + 2
        else:
            adv = max(int(round(f.getlength(ch))) - left, w + 1)
        rows = [bytes(min(15, (img.getpixel((x, y)) + 8) // 17) for x in range(w)) for y in range(height)]
        if crisp:       # small letters lit or dark, never half-lit: soft edges read as faded at this size
            rows = [bytes(15 if v >= CRISP else 0 for v in row) for row in rows]
        out.append((ch, w, adv, b''.join(rows)))
    return height, out


def write(path, height, items):
    data = bytearray([height, len(items)])
    for ch, w, adv, px in items:
        data += bytes([ord(ch), w, adv]) + px
    with open(path, 'wb') as f:
        f.write(data)
    return len(data)


def main():
    for (name, cap, chars), file, tab in ((BIG, 'clock_big.bin', True), (SMALL, 'clock_small.bin', False),
                                          (MID, 'clock_mid.bin', 'digits')):
        h, items = glyphs(name, cap, chars, tab, crisp=file != 'clock_big.bin')
        n = write(os.path.join(OUT, file), h, items)
        print('%s: %d letters, %d lights tall, %d bytes' % (file, len(items), h, n))


if __name__ == '__main__':
    main()
