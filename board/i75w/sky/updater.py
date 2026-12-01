# The board's updater. Once an hour the board asks where its software lives for the list of its files (manifest.json,
# with each file's size and SHA-256 checksum). Files whose checksum changed are downloaded beside the old ones with
# ".new" on their names and checked, then listed in update.todo; the board restarts and startup.py swaps them in
# before anything else runs. When the new version has run for ten minutes, the earlier files are cleared away. When
# it stops three starts in a row before that, startup.py puts the earlier version back and keeps the failed list as
# manifest.refused, so the board does not fetch it again.
#
# Like main.py and startup.py, this file is never changed by an update: it only changes over USB, so a broken update
# can never stop the board from taking the next one. It imports nothing from the rest of the board for that reason.
# Every request goes out from the board; nothing ever connects in, so the home router needs no change.
import json
import os

try:
    import hashlib
except ImportError:
    hashlib = None

AGENT = 'skypuppy3d-board/2 (+https://github.com/Deaconcg65/sky3d)'

# Where the board's files live. Today that is this repository's main branch on GitHub, so a merge to main is the
# release. When the Cloudflare Worker that will serve the boards is ready, the list on main names its address as
# "moved_to" and every board follows it from then on. Only these two kinds of address are ever followed.
DEFAULT_SOURCE = 'https://raw.githubusercontent.com/Deaconcg65/sky3d/main/board/i75w/'
SOURCE_FILE = '/update_from.txt'
GITHUB = 'raw.githubusercontent.com'
GITHUB_PATH = '/Deaconcg65/sky3d/'
OWN_DOMAIN = 'skypuppy3d.com'

MANIFEST = '/manifest.json'
REFUSED = '/manifest.refused'
TRIAL = '/update.trial'
TODO = '/update.todo'

NAME = 'abcdefghijklmnopqrstuvwxyz0123456789_'
EXTENSIONS = ('py', 'mpy', 'json', 'bin', 'txt')
NEVER_UPDATED = ('main.py', 'startup.py', 'sky/updater.py', 'boot.py', 'code.py', 'config.json', 'config.json.tmp',
                 'manifest.json', 'manifest.refused', 'update.todo', 'update.trial', 'update.swap', 'update_from.txt')


# ---------- the rules for what an update may write ----------

def safe_path(path):
    """Whether a file named in the update list may be written. Only plain names below the board's own folders, never
    a file that holds the owner's settings, never main.py, startup.py or this file (which start the board, bring
    back the earlier version and fetch the next one), never boot.py (which MicroPython would run before main.py),
    and nothing that climbs out of the folder."""
    if not isinstance(path, str) or not 0 < len(path) <= 80:
        return False
    # a narrow shape, so no name can stand for another or for the update's own working files (".new", ".old",
    # ".tmp"): up to two folders of lower-case letters, digits and _, then a file of the same with one dot and one of
    # the extensions the board uses
    parts = path.split('/')
    if len(parts) > 3 or any(not p or any(c not in NAME for c in p) for p in parts[:-1]):
        return False
    bits = parts[-1].split('.')
    if len(bits) != 2 or not bits[0] or any(c not in NAME for c in bits[0]) or bits[1] not in EXTENSIONS:
        return False
    return path not in NEVER_UPDATED


def folders_of(paths):
    """Every folder that the given paths sit in: sky/a/b.py sits in sky and sky/a."""
    out = set()
    for p in paths:
        parts = p.split('/')[:-1]
        for i in range(1, len(parts) + 1):
            out.add('/'.join(parts[:i]))
    return out


def plan_update(local, remote, refused=None):
    """Compare the update list on the board with the one at the source. Returns (fetch, remove): the files to
    download, as (path, sha, size), and the files the board had from an earlier list that the new list dropped.
    Returns None when the new list is not one to trust, or is the very list that startup.py had to take back."""
    if not isinstance(remote, dict) or not isinstance(remote.get('files'), dict):
        return None
    if isinstance(refused, dict) and refused.get('files') == remote['files']:
        return None
    have = local.get('files') if isinstance(local, dict) and isinstance(local.get('files'), dict) else {}
    fetch = []
    total = 0
    names = [p.lower() for p in remote['files'] if isinstance(p, str)]
    if len(set(names)) != len(remote['files']):
        return None   # two names for one file
    if set(names) & folders_of(names + [p.lower() for p in have if isinstance(p, str)]):
        return None   # a file named like a folder another file lives in
    for path, f in remote['files'].items():
        if not safe_path(path) or not isinstance(f, dict):
            return None
        sha, size = f.get('sha'), f.get('size')
        if not (isinstance(sha, str) and len(sha) == 64 and all(c in '0123456789abcdef' for c in sha)):
            return None
        if not (isinstance(size, int) and not isinstance(size, bool) and 0 <= size <= 1024 * 1024):
            return None
        total += size
        old = have.get(path)
        if not (isinstance(old, dict) and old.get('sha') == sha):
            fetch.append((path, sha, size))
    if total > 2 * 1024 * 1024 or 'sky/app.py' not in remote['files']:
        return None
    remove = [p for p in have if p.lower() not in names and safe_path(p)]
    fetch.sort()
    remove.sort()
    return fetch, remove


def allowed_source(url):
    """Only this repository on GitHub, or an address on skypuppy3d.com, may serve the board its files."""
    if not isinstance(url, str) or not url.startswith('https://') or not url.endswith('/') or len(url) > 200:
        return False
    if any(not (c.isalpha() or c.isdigit() or c in '-._/:') for c in url) or '..' in url:
        return False
    rest = url[8:]
    host, path = rest.split('/', 1)[0], '/' + rest.split('/', 1)[1]
    if host == GITHUB:
        return path.startswith(GITHUB_PATH)
    return host == OWN_DOMAIN or host.endswith('.' + OWN_DOMAIN)


def hex_of(digest):
    return ''.join('%02x' % b for b in digest)


# ---------- the board's own files ----------

def remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def there(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def make_folders(path):
    parts = path.split('/')[:-1]
    here = ''
    for p in parts:
        here += '/' + p
        try:
            os.mkdir(here)
        except OSError:
            pass   # it is already there


def free_bytes():
    try:
        s = os.statvfs('/')
        return s[0] * s[3]
    except (OSError, AttributeError):
        return 0


def load_manifest(path=MANIFEST):
    try:
        with open(path) as f:
            m = json.load(f)
        return m if isinstance(m, dict) else {}
    except (OSError, ValueError):
        return {}


def source():
    try:
        with open(SOURCE_FILE) as f:
            url = f.read().strip()
        if allowed_source(url):
            return url
    except OSError:
        pass
    return DEFAULT_SOURCE


def read_list(path):
    """Read one of the update lists, which end with a line "end" so a half-written one is never trusted (startup.py
    reads them the same way). When the power went between clearing a list and putting its new copy in place, the
    copy beside it with ".new" on its name is the list."""
    for p in (path, path + '.new'):
        try:
            with open(p) as f:
                lines = [line.strip().split(' ', 1) for line in f if line.strip()]
        except (OSError, ValueError):
            continue
        if lines and lines[-1] == ['end']:
            if p != path:
                # put that whole copy in its place first, so the next write beside it cannot spoil the only copy
                remove(path)
                os.rename(p, path)
            return lines[:-1]
    return []


def write_list(path, lines):
    """Write an update list whole beside its place, then put it there."""
    with open(path + '.new', 'w') as f:
        for line in lines:
            f.write(line + '\n')
        f.write('end\n')
    remove(path)
    os.rename(path + '.new', path)


def update_worked():
    """The new version has run long enough: forget the earlier one that startup.py kept in case it had to come back.
    The trial list is first marked "worked", before any earlier file goes, so a power cut part way through never
    leads startup.py to take back an update that is already half cleared away; startup.py finishes the clearing."""
    lines = read_list(TRIAL)
    if not lines:
        return
    if lines[0] != ['worked']:
        write_list(TRIAL, ['worked'] + ['%s %s' % (t[0], t[1]) for t in lines[1:] if len(t) == 2])
    for t in lines[1:]:
        if len(t) == 2 and (t[1] == 'manifest.json' or safe_path(t[1])):
            remove('/' + t[1] + '.old')
    remove(TRIAL)
    remove(TRIAL + '.new')


def update_on_trial():
    return there(TRIAL) or there(TRIAL + '.new')


# ---------- asking the source ----------

def _get(url, timeout):
    import requests   # the firmware's own copy; imported here so the checks on a computer need no network code
    headers = {'User-Agent': AGENT}
    try:
        return requests.get(url, headers=headers, timeout=timeout)
    except TypeError:   # an older requests with no timeout
        return requests.get(url, headers=headers)


def _close(r):
    if r is not None:
        try:
            r.close()
        except Exception:   # the connection is already gone
            pass


def _get_json(url):
    r = None
    try:
        r = _get(url, 10)
        if r.status_code != 200:
            return None
        return r.json()
    except (OSError, ValueError, MemoryError):
        return None
    finally:
        _close(r)


def _download(base, path, sha, size):
    make_folders(path)
    r = None
    h = hashlib.sha256() if hashlib is not None else None
    got = 0
    try:
        r = _get(base + path, 15)
        if r.status_code != 200:
            return False
        with open('/' + path + '.new', 'wb') as f:
            while True:
                chunk = r.raw.read(1024)
                if not chunk:
                    break
                got += len(chunk)
                if got > size:
                    return False
                if h is not None:
                    h.update(chunk)
                f.write(chunk)
    except (OSError, ValueError, MemoryError):
        return False
    finally:
        _close(r)
    return got == size and h is not None and hex_of(h.digest()) == sha


def check():
    """Look for a new version of the board's files. Downloads the files that changed beside the old ones, then lists
    them in update.todo for startup.py to swap in on the next start. Returns True when an update is ready and the
    board should restart."""
    if update_on_trial() or hashlib is None:
        return False             # the last update has not proved itself yet, or files could not be checked
    base = source()
    remote = _get_json(base + 'manifest.json')
    if isinstance(remote, dict):
        moved = remote.get('moved_to')
        if moved and moved != base and allowed_source(moved):
            try:
                with open(SOURCE_FILE + '.new', 'w') as f:
                    f.write(moved)
                remove(SOURCE_FILE)
                os.rename(SOURCE_FILE + '.new', SOURCE_FILE)
            except OSError:
                pass
            return False         # the next hourly look asks the new address
    plan = plan_update(load_manifest(), remote, load_manifest(REFUSED))
    if not plan or not (plan[0] or plan[1]):
        return False
    fetch, gone = plan
    if sum(f[2] for f in fetch) + 64 * 1024 > free_bytes():
        return False
    done = []
    for path, sha, size in fetch:
        if not _download(base, path, sha, size):
            for p in done + [path]:
                remove('/' + p + '.new')
            return False
        done.append(path)
    with open(MANIFEST + '.new', 'w') as f:
        json.dump(remote, f)
    write_list(TODO, ['put ' + p for p in done] + ['del ' + p for p in gone] + ['put manifest.json'])
    return True
