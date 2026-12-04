"""Turn airline logo pictures into the 40 by 40 logo files the Interstate 75 W boards show in the left third of a
flight card.

    python3 -I tools/board_logos.py PICTURES_FOLDER OUTPUT_FOLDER

Put one picture per airline in PICTURES_FOLDER, named for the airline: its callsign prefix (dal.png), its two-letter
code (DL.png) or its short name as the board knows it (Delta.png). PNG, JPEG, GIF, TIFF and BMP all work on a Mac,
which does the reading and shrinking with its own sips command; on another computer only BMP pictures work. A
picture with a see-through or black background looks best, because black lights stay off; a white background shows
as a lit white square.

It writes OUTPUT_FOLDER/logos/dal.bin and so on: 40 by 40 lights, 3 bytes each (red, green, blue), row by row, the
picture shrunk to fit and centred on black. Copy the logos folder onto the board with Thonny ("Upload to /"). The
board shows its coloured badge for any airline without a file.

Airline logos are trademarks. Keep the pictures and the logo files for the boards only: never put them in this
repository, which is public. The board's folder ignores a logos folder (see .gitignore), and the update list never
includes one, so updates neither carry logos nor remove them.
"""
import importlib.util
import os
import shutil
import struct
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
SIZE = 40
PICTURES = ('.png', '.jpg', '.jpeg', '.gif', '.tif', '.tiff', '.bmp', '.heic')


def load_logic():
    path = os.path.join(HERE, '..', 'board', 'i75w', 'sky', 'logic.py')
    spec = importlib.util.spec_from_file_location('board_logic', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def prefix_for(stem, airlines):
    """The callsign prefix a picture's name stands for: dal, DL or Delta all give 'dal'. None when it is none."""
    s = stem.strip().lower()
    for prefix, (code, name, _) in airlines.items():
        if s == prefix.lower() or (code and s == code.lower()) or s == name.lower() or s == name.lower().replace(' ', ''):
            return prefix.lower()
    return None


def read_bmp(data):
    """(width, height, rows of (r, g, b, a)) from an uncompressed 24 or 32 bit BMP, top row first."""
    if data[:2] != b'BM' or len(data) < 54:
        raise ValueError('not a BMP picture')
    offset = struct.unpack_from('<I', data, 10)[0]
    header = struct.unpack_from('<I', data, 14)[0]
    width, height = struct.unpack_from('<ii', data, 18)
    bits = struct.unpack_from('<H', data, 28)[0]
    compression = struct.unpack_from('<I', data, 30)[0]
    if bits not in (24, 32) or compression not in (0, 3) or width <= 0 or height == 0:
        raise ValueError('a BMP with %d bits a light (compression %d), which this tool does not read' % (bits, compression))
    masks = None
    if compression == 3:
        if header >= 56:
            masks = struct.unpack_from('<IIII', data, 54)
        else:
            masks = struct.unpack_from('<III', data, 54) + (0,)
    elif bits == 32:
        masks = (0x00ff0000, 0x0000ff00, 0x000000ff, 0xff000000 if header >= 56 else 0)
    top_down = height < 0
    height = abs(height)
    stride = ((bits * width + 31) // 32) * 4
    rows = []
    for y in range(height):
        start = offset + y * stride
        row = []
        for x in range(width):
            if bits == 24:
                b, g, r = data[start + 3 * x:start + 3 * x + 3]
                row.append((r, g, b, 255))
            else:
                v = struct.unpack_from('<I', data, start + 4 * x)[0]
                row.append(tuple(_channel(v, m) if m else 255 for m in masks))
        rows.append(row)
    if not top_down:
        rows.reverse()
    # a 32 bit picture whose alpha is all zero has no real transparency
    if bits == 32 and all(px[3] == 0 for row in rows for px in row):
        rows = [[(r, g, b, 255) for r, g, b, _ in row] for row in rows]
    return width, height, rows


def _channel(v, mask):
    shift = (mask & -mask).bit_length() - 1
    top = mask >> shift
    return ((v & mask) >> shift) * 255 // top if top else 0


def shrink(width, height, rows, size=SIZE):
    """The picture fitted inside size by size (keeping its shape), averaged, on black, as size*size*3 bytes."""
    scale = max(width, height) / float(size)
    w, h = max(1, int(round(width / scale))), max(1, int(round(height / scale)))
    left, top = (size - w) // 2, (size - h) // 2
    out = bytearray(size * size * 3)
    for y in range(h):
        y0, y1 = int(y * scale), max(int(y * scale) + 1, int((y + 1) * scale))
        for x in range(w):
            x0, x1 = int(x * scale), max(int(x * scale) + 1, int((x + 1) * scale))
            tr = tg = tb = n = 0
            for yy in range(y0, min(y1, height)):
                for xx in range(x0, min(x1, width)):
                    r, g, b, a = rows[yy][xx]
                    tr += r * a
                    tg += g * a
                    tb += b * a
                    n += 255
            if n:
                i = ((top + y) * size + left + x) * 3
                out[i:i + 3] = bytes((tr // n, tg // n, tb // n))
    return bytes(out)


def picture_as_bmp(path, work):
    """The picture as BMP bytes: as it is for a BMP, through the Mac's sips command for anything else."""
    if path.lower().endswith('.bmp'):
        with open(path, 'rb') as f:
            return f.read()
    sips = shutil.which('sips')
    if not sips:
        raise ValueError('only BMP pictures can be read on a computer without the Mac\'s sips command')
    out = os.path.join(work, 'picture.bmp')
    res = subprocess.run([sips, '-s', 'format', 'bmp', '-Z', '160', path, '--out', out], capture_output=True)
    if res.returncode != 0 or not os.path.isfile(out):
        raise ValueError('sips could not read it')
    with open(out, 'rb') as f:
        return f.read()


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__.split('\n\n')[1])
    source, target = argv
    if not os.path.isdir(source):
        sys.exit('no folder at ' + source)
    logic = load_logic()
    folder = os.path.join(target, 'logos')
    os.makedirs(folder, exist_ok=True)
    made, skipped = [], []
    with tempfile.TemporaryDirectory() as work:
        for name in sorted(os.listdir(source)):
            stem, ext = os.path.splitext(name)
            if ext.lower() not in PICTURES or name.startswith('.'):
                continue
            prefix = prefix_for(stem, logic.AIRLINES)
            if prefix is None:
                skipped.append('%s: not an airline the board knows (name it like dal.png, DL.png or Delta.png)' % name)
                continue
            try:
                width, height, rows = read_bmp(picture_as_bmp(os.path.join(source, name), work))
            except (ValueError, struct.error, OSError) as e:
                skipped.append('%s: %s' % (name, e))
                continue
            data = shrink(width, height, rows)
            with open(os.path.join(folder, prefix + '.bin'), 'wb') as f:
                f.write(data)
            made.append('%s -> logos/%s.bin' % (name, prefix))
    for line in made:
        print('made   ' + line)
    for line in skipped:
        print('skipped ' + line)
    print('%d logo files in %s' % (len(made), folder))
    return 0 if made or not skipped else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
