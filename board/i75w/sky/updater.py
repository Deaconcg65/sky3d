# The board's updater. Once an hour the board asks where its software lives for the list of its files (manifest.json,
# with each file's size and SHA-256 checksum). Files whose checksum changed are downloaded beside the old ones with
# ".new" on their names and checked, then listed in update.todo; the board restarts and startup.py swaps them in
# before anything else runs. When the new version has run for ten minutes, the earlier files are cleared away. When
# it stops three starts in a row before that, startup.py puts the earlier version back and keeps the failed list as
# manifest.refused, so the board does not fetch it again.
#
# Every update list is signed. The board holds no certificate list, so its TLS connections cannot tell the real
# GitHub from an impostor on the way; instead the list (manifest.json) comes with manifest.sig, an RSA signature made
# with a key only the owner holds, and the board checks it against the public half, update_key.txt, which goes on
# the board over USB and is never changed by an update. A list that is not signed, or is older than the one the board
# has, is not used, and every file's checksum is in the signed list, so no file can be changed on the way either.
#
# Like main.py and startup.py, this file is never changed by an update: it only changes over USB, so a broken update
# can never stop the board from taking the next one. It imports nothing from the rest of the board for that reason.
# Every request goes out from the board; nothing ever connects in, so the home router needs no change.
import json
import os
import socket

try:
    import hashlib
except ImportError:
    hashlib = None

try:
    import tls as _tls          # MicroPython 1.23 and later
except ImportError:
    try:
        import ssl as _tls
    except ImportError:
        _tls = None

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
                 'manifest.json', 'manifest.refused', 'update.todo', 'update.trial', 'update.swap', 'update_from.txt',
                 'update_key.txt', 'manifest.sig')

# The signature on the update list: RSA with a 3072-bit key, PKCS #1 v1.5 padding and SHA-256 (RFC 8017), which any
# openssl can make (tools/board_sign.py). Checking one takes one SHA-256 and seventeen big-number multiplications.
KEY_FILE = '/update_key.txt'
SIGNATURE = 'manifest.sig'
KEY_KIND = 'rsa3072-sha256'
KEY_BYTES = 384
SHA256_PREFIX = '3031300d060960864801650304020105000420'   # the DigestInfo for SHA-256, RFC 8017 section 9.2
HEX = '0123456789abcdef'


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


# ---------- the signature on the update list ----------

def _hex(text, length):
    return isinstance(text, str) and len(text) == length and all(c in HEX for c in text)


def load_key(path=KEY_FILE):
    """The public key the board checks update lists with, from update_key.txt: the line rsa3072-sha256, then the
    modulus and the exponent in hex. None when the file is missing or is not such a key; then no update is taken."""
    try:
        with open(path) as f:
            words = f.read().lower().split()
    except (OSError, ValueError):
        return None
    if len(words) != 3 or words[0] != KEY_KIND or not _hex(words[1], 2 * KEY_BYTES) or words[2] != '10001':
        return None
    n = int(words[1], 16)
    if n >> (8 * KEY_BYTES - 1) != 1 or n % 2 == 0:
        return None               # not a full 3072-bit modulus
    return n, 0x10001


def _power(b, e, m):
    """b to the power e, modulo m, by squaring (not every MicroPython build has pow with three numbers)."""
    r = 1
    b %= m
    while e:
        if e & 1:
            r = r * b % m
        e >>= 1
        if e:
            b = b * b % m
    return r


def signed(key, data, signature):
    """Whether signature (the hex text of manifest.sig) is the key owner's signature on data (the bytes of
    manifest.json, exactly as served)."""
    if key is None or hashlib is None or not isinstance(data, bytes) or not isinstance(signature, str):
        return False
    signature = signature.strip().lower()
    if not _hex(signature, 2 * KEY_BYTES):
        return False
    n, e = key
    s = int(signature, 16)
    if not 0 < s < n:
        return False
    digest = hex_of(hashlib.sha256(data).digest())
    block = '0001' + 'ff' * (KEY_BYTES - 3 - 19 - 32) + '00' + SHA256_PREFIX + digest
    return _power(s, e, n) == int(block, 16)


def _whole(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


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


def update_started():
    """The new version has run its first ten minutes: from here startup.py no longer counts every start, only the
    restarts the board makes itself for memory (count_restart), for the rest of its first day. The line is
    "day N T": N such restarts so far, T the time (seconds since 1970) its first day began, 0 until known."""
    lines = read_list(TRIAL)
    if lines and lines[0] and lines[0][0] not in ('day', 'worked'):
        write_list(TRIAL, ['day 0 0'] + ['%s %s' % (t[0], t[1]) for t in lines[1:] if len(t) == 2])


def trial_day(utc):
    """For an update on its first day: True once the day is over (then call update_worked), else False. Sets the
    day's start the first time the time of day is known."""
    lines = read_list(TRIAL)
    if not lines or not lines[0] or lines[0][0] != 'day' or utc is None:
        return False
    try:
        n, began = (lines[0][1].split() + ['0'])[:2]
        n, began = int(n), int(began)
    except (ValueError, IndexError):
        return False
    if not began:
        write_list(TRIAL, ['day %d %d' % (n, utc)] + ['%s %s' % (t[0], t[1]) for t in lines[1:] if len(t) == 2])
        return False
    return utc - began >= 86400


def count_restart(utc=None):
    """Count a restart the board makes itself for memory while an update is on its first day (startup.py takes the
    update back at the third). A first day already over (the board was off through its end) is finished instead,
    so a restart the next day is never counted against it (Codex, December 19)."""
    try:
        if trial_day(utc):
            update_worked()
            return
        lines = read_list(TRIAL)
        if lines and lines[0] and lines[0][0] == 'day':
            n, began = (lines[0][1].split() + ['0'])[:2]
            write_list(TRIAL, ['day %d %s' % (int(n) + 1, began)] +
                       ['%s %s' % (t[0], t[1]) for t in lines[1:] if len(t) == 2])
    except (OSError, ValueError, IndexError, MemoryError):
        pass


def update_on_trial():
    return there(TRIAL) or there(TRIAL + '.new')


# ---------- the HTTP/1.1 client ----------
# A copy of sky/http.py from LINE_MOST to the end, kept here because this file imports nothing from the rest of the
# board. The firmware's requests speaks HTTP/1.0, which some servers refuse. tools/board_i75w_test.py checks that the
# two copies match.

LINE_MOST = 2048                # the longest header line the board reads
BODY_MOST = 256 * 1024          # the largest answer read whole (json); streamed reads have no limit here


class HTTPError(OSError):
    pass


def _split(url):
    if url.startswith('https://'):
        rest, port, secure = url[8:], 443, True
    elif url.startswith('http://'):
        rest, port, secure = url[7:], 80, False
    else:
        raise HTTPError('not a web address')
    host, path = (rest.split('/', 1) + [''])[:2]
    if ':' in host:
        host, p = host.split(':', 1)
        port = int(p)
    if not host:
        raise HTTPError('no host')
    return host, port, '/' + path, secure


def _wrap(sock, host):
    if _tls is None:
        raise HTTPError('no TLS on this board')
    if hasattr(_tls, 'SSLContext'):
        ctx = _tls.SSLContext(_tls.PROTOCOL_TLS_CLIENT)
        try:
            ctx.check_hostname = False
        except AttributeError:
            pass
        ctx.verify_mode = _tls.CERT_NONE    # as the firmware's requests does: the board holds no certificate list
        return ctx.wrap_socket(sock, server_hostname=host)
    return _tls.wrap_socket(sock, server_hostname=host)


def _connect(host, port, secure, timeout):
    addr = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)[0][-1]
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.settimeout(timeout)
        sock.connect(addr)
        if secure:
            sock = _wrap(sock, host)
    except Exception:
        sock.close()
        raise
    return sock


class Response:
    def __init__(self, sock):
        self.sock = sock
        self._recv = sock.read if hasattr(sock, 'read') else sock.recv
        self._buf = b''
        self._done = False
        self.status_code = 0
        self.headers = {}
        self._left = None       # body bytes left: a number with Content-Length, None until the server closes
        self._chunked = False
        self._chunk_left = 0

    # ---------- reading the raw stream ----------

    def _fill(self, n=1024):
        data = self._recv(n)
        if not data:
            return False
        self._buf += data
        return True

    def _line(self):
        while b'\n' not in self._buf:
            if len(self._buf) > LINE_MOST or not self._fill():
                raise HTTPError('answer cut short')
        line, self._buf = self._buf.split(b'\n', 1)
        return line.rstrip(b'\r')

    def _take(self, n):
        """Up to n bytes of the raw stream, from what is buffered first."""
        if not self._buf and not self._fill(max(n, 64)):
            return b''
        data, self._buf = self._buf[:n], self._buf[n:]
        return data

    def _head(self):
        first = self._line().split(b' ', 2)
        if len(first) < 2 or not first[0].startswith(b'HTTP/'):
            raise HTTPError('not an HTTP answer')
        self.status_code = int(first[1].decode())
        while True:
            line = self._line()
            if not line:
                break
            kv = line.split(b':', 1)
            if len(kv) == 2:
                self.headers[kv[0].strip().decode().lower()] = kv[1].strip().decode()
        if 'chunked' in self.headers.get('transfer-encoding', '').lower():
            self._chunked = True
        elif 'content-length' in self.headers:
            self._left = int(self.headers['content-length'])
            if self._left < 0:
                raise HTTPError('bad length')

    # ---------- the body ----------

    def read(self, n=1024):
        """Up to n bytes of the body; b'' at its end."""
        if self._done:
            return b''
        if self._chunked:
            if self._chunk_left == 0:
                size = self._line().split(b';', 1)[0].strip().decode()
                self._chunk_left = int(size, 16)
                if self._chunk_left == 0:
                    while self._line():     # the trailer, then the empty line that ends the answer
                        pass
                    self._done = True
                    return b''
            data = self._take(min(n, self._chunk_left))
            if not data:
                raise HTTPError('answer cut short')
            self._chunk_left -= len(data)
            if self._chunk_left == 0:
                self._line()                # the line end after each chunk
            return data
        if self._left is not None:
            if self._left == 0:
                self._done = True
                return b''
            data = self._take(min(n, self._left))
            if not data:
                raise HTTPError('answer cut short')
            self._left -= len(data)
            return data
        data = self._take(n)
        if not data:
            self._done = True
        return data

    @property
    def raw(self):
        return self     # so code written for requests (r.raw.read(n)) reads the decoded body

    @property
    def content(self):
        parts, size = [], 0
        while True:
            data = self.read(2048)
            if not data:
                break
            size += len(data)
            if size > BODY_MOST:
                raise HTTPError('answer too large')
            parts.append(data)
        return b''.join(parts)

    def json(self):
        return json.loads(self.content)

    def close(self):
        try:
            self.sock.close()
        except Exception:   # it is already gone
            pass


def request(method, url, data=None, headers=None, timeout=10, redirects=3):
    """Ask one web address. Returns a Response whose status_code, headers (names in lower case), read(), json() and
    close() work as in requests. Follows up to three redirects to https addresses."""
    host, port, path, secure = _split(url)
    head = ['%s %s HTTP/1.1' % (method, path), 'Host: ' + (host if port in (80, 443) else '%s:%d' % (host, port)),
            'Connection: close', 'Accept-Encoding: identity']
    for k, v in (headers or {}).items():
        head.append('%s: %s' % (k, v))
    if isinstance(data, str):
        data = data.encode()
    if data is not None:
        head.append('Content-Length: %d' % len(data))
    sock = _connect(host, port, secure, timeout)
    try:
        send = sock.write if hasattr(sock, 'write') else sock.sendall
        send(('\r\n'.join(head) + '\r\n\r\n').encode())
        if data:
            send(data)
        r = Response(sock)
        r._head()
    except Exception:
        sock.close()
        raise
    # 307 and 308 keep the method and body, so a POST follows them too; the others only for GET
    if redirects > 0 and (r.status_code in (307, 308) or (r.status_code in (301, 302, 303) and method == 'GET')):
        where = r.headers.get('location', '')
        r.close()
        if where.startswith('/'):
            where = ('https://' if secure else 'http://') + host + where
        if not where.startswith('https://'):
            raise HTTPError('redirect not followed')
        return request(method, where, data, headers, timeout, redirects - 1)
    return r


def get(url, headers=None, timeout=10):
    return request('GET', url, None, headers, timeout)


# ---------- asking the source ----------

def _get(url, timeout):
    # no redirects: the board takes its files only from the address in source()
    return request('GET', url, None, {'User-Agent': AGENT}, timeout, 0)


def _close(r):
    if r is not None:
        try:
            r.close()
        except Exception:   # the connection is already gone
            pass


def _get_bytes(url, most):
    """The whole answer from one address, or None when it did not answer 200 or sent more than most bytes."""
    r = None
    try:
        r = _get(url, 10)
        if r.status_code != 200:
            return None
        parts, size = [], 0
        while True:
            chunk = r.read(1024)
            if not chunk:
                break
            size += len(chunk)
            if size > most:
                return None
            parts.append(chunk)
        return b''.join(parts)
    except (OSError, ValueError, MemoryError, IndexError):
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
    except (OSError, ValueError, MemoryError, IndexError):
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
    key = load_key()
    if key is None:
        return False             # no key was put on the board over USB, so no list can be trusted
    base = source()
    raw = _get_bytes(base + 'manifest.json', 64 * 1024)
    signature = _get_bytes(base + SIGNATURE, 2048) if raw is not None else None
    if signature is None:
        return False             # no list, or a list with no signature beside it
    try:
        if not signed(key, raw, signature.decode()):
            return False         # not signed with the owner's key: changed on the way, or not from the owner
        remote = json.loads(raw.decode())
    except (ValueError, MemoryError):
        return False
    if not isinstance(remote, dict):
        return False
    local = load_manifest()
    have = local.get('version', 0)
    if not _whole(remote.get('version')) or remote['version'] <= (have if _whole(have) else 0):
        return False             # not newer than the list the board has: an old signed list sent again
    moved = remote.get('moved_to')
    if moved and moved != base and allowed_source(moved):
        try:
            with open(SOURCE_FILE + '.new', 'w') as f:
                f.write(moved)
            remove(SOURCE_FILE)
            os.rename(SOURCE_FILE + '.new', SOURCE_FILE)
        except OSError:
            pass
        return False             # the next hourly look asks the new address, whose lists are signed the same way
    plan = plan_update(local, remote, load_manifest(REFUSED))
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
    with open(MANIFEST + '.new', 'wb') as f:
        f.write(raw)             # the signed list exactly as it came, so its version is the one the board keeps
    write_list(TODO, ['put ' + p for p in done] + ['del ' + p for p in gone] + ['put manifest.json'])
    return True
