"""Write the lists the LED boards read once an hour to see what changed: board/i75w/manifest.json for the Pimoroni
Interstate 75 W boards, and board/CIRCUITPY/manifest.json for the earlier Adafruit Matrix Portal version.

Every file under the board's folder is listed with its size and its SHA-256 (and SHA-1 for the Matrix Portal),
except the files a board never replaces (main.py, startup.py and sky/updater.py on the Interstate 75 W; boot.py and
code.py on the Matrix Portal), the owner's own settings (config.json, settings.toml), the Interstate 75 W's key and
signature files (update_key.txt, manifest.sig), the Interstate 75 W's logos folder (airline logos are trademarks,
loaded over USB only; see tools/board_logos.py) and anything whose name starts with a dot. The Interstate 75 W list
keeps the version number it has: tools/board_sign.py raises it when it signs the list. Run it after changing any
board file, and commit the new lists with the change:

    python3 -I tools/board_manifest.py          write the list
    python3 -I tools/board_manifest.py --check  fail if the list is out of date
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.normpath(os.path.join(HERE, '..', 'board'))
# folder: (files a board never replaces, whether to add SHA-1)
BOARDS = {
    'i75w': (('main.py', 'startup.py', 'sky/updater.py', 'manifest.json', 'manifest.refused', 'config.json',
              'config.json.tmp', 'update.todo', 'update.trial', 'update.swap', 'update_from.txt',
              'update_key.txt', 'manifest.sig', 'README.md'), False),
    'CIRCUITPY': (('boot.py', 'code.py', 'manifest.json', 'manifest.refused', 'config.json', 'config.json.tmp',
                   'settings.toml'), True),
}


def version_of(name):
    """The version number in a board's current list (0 when it has none), which tools/board_sign.py sets."""
    try:
        with open(os.path.join(BOARD, name, 'manifest.json'), encoding='utf-8') as f:
            v = json.load(f).get('version', 0)
    except (OSError, ValueError, AttributeError):
        return 0
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0


def release_of(root):
    """The board's version as people read it, from the one line RELEASE = '1.2.0' in sky/logic.py, or ''."""
    try:
        with open(os.path.join(root, 'sky', 'logic.py')) as f:
            for line in f:
                if line.startswith('RELEASE = '):
                    return line.split("'")[1]
    except (OSError, IndexError):
        pass
    return ''


def text_of(listing_):
    return json.dumps(listing_, indent=1, sort_keys=True) + '\n'


def listing(name, version=None):
    root = os.path.join(BOARD, name)
    SKIP, sha1 = BOARDS[name]
    files = {}
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d != '__pycache__' and
                         not (folder == root and d == 'logos'))   # airline logos stay on the boards only
        for n in sorted(names):
            path = os.path.relpath(os.path.join(folder, n), root).replace(os.sep, '/')
            if n.startswith('.') or path in SKIP or n.endswith('.pyc'):
                continue
            with open(os.path.join(folder, n), 'rb') as f:
                data = f.read()
            entry = {'sha': hashlib.sha256(data).hexdigest(), 'size': len(data)}
            if sha1:
                entry['sha1'] = hashlib.sha1(data).hexdigest()
            files[path] = entry
    out = {'board': 'skypuppy3d LED flight board', 'files': files}
    if name == 'i75w':
        out['board'] = 'skypuppy3d LED flight board, Interstate 75 W'
        v = version_of(name) if version is None else version
        if v:
            out['version'] = v          # the signing number: only ever goes up, so an old list is never taken back
        release = release_of(root)
        if release:
            out['release'] = release    # the version people read, such as 1.2.0 (RELEASE in sky/logic.py)
    return out


def main():
    stale = []
    for name in BOARDS:
        text = text_of(listing(name))
        out = os.path.join(BOARD, name, 'manifest.json')
        shown = 'board/%s/manifest.json' % name
        if '--check' in sys.argv:
            try:
                with open(out, encoding='utf-8') as f:
                    same = f.read() == text
            except OSError:
                same = False
            if same:
                print(shown + ' is up to date')
            else:
                stale.append(shown)
            continue
        with open(out, 'w', encoding='utf-8') as f:
            f.write(text)
        print('%s lists %d files' % (shown, len(json.loads(text)['files'])))
    if stale:
        sys.exit(' and '.join(stale) + ' out of date: run python3 -I tools/board_manifest.py')


if __name__ == '__main__':
    main()
