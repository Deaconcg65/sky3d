# A small HTTP/1.1 client for the board. The requests module in Pimoroni's firmware speaks HTTP/1.0, and the flight
# networks turn that away (airplanes.live answered 403 and ADSB.lol 426 Upgrade Required on the first board test,
# December 1). This one sends HTTP/1.1 with Host and Connection: close, and reads answers sent with Content-Length,
# in chunks (Transfer-Encoding: chunked), or until the server closes.
#
# sky/updater.py keeps its own copy of this code, because it imports nothing from the rest of the board; the checks
# in tools/board_i75w_test.py run both copies on the same answers.
import json
import socket

try:
    import tls as _tls          # MicroPython 1.23 and later
except ImportError:
    try:
        import ssl as _tls
    except ImportError:
        _tls = None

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
