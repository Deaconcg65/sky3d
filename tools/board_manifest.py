"""Write the lists the LED boards read once an hour to see what changed: board/i75w/manifest.json for the Pimoroni
Interstate 75 W boards, and board/CIRCUITPY/manifest.json for the earlier Adafruit Matrix Portal version.

Every file under the board's folder is listed with its size and its SHA-256 (and SHA-1 for the Matrix Portal),
except the files a board never replaces (main.py, startup.py and sky/updater.py on the Interstate 75 W; boot.py and
code.py on the Matrix Portal), the owner's own settings (config.json, settings.toml) and anything whose name starts
with a dot. Run it after changing any board file, and commit the new lists with the change:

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
              'README.md'), False),
    'CIRCUITPY': (('boot.py', 'code.py', 'manifest.json', 'manifest.refused', 'config.json', 'config.json.tmp',
                   'settings.toml'), True),
}


def listing(name):
    root = os.path.join(BOARD, name)
    SKIP, sha1 = BOARDS[name]
    files = {}
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d != '__pycache__')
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
    return out


def main():
    stale = []
    for name in BOARDS:
        text = json.dumps(listing(name), indent=1, sort_keys=True) + '\n'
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
