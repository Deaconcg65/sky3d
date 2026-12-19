"""Sign the Interstate 75 W boards' update list, so a board takes an update only from the owner of the signing key.

    python3 -I tools/board_sign.py --key PATH_TO_PRIVATE_KEY.pem

It writes the list again (board/i75w/manifest.json, as tools/board_manifest.py does) with a higher version number,
signs it with the private key, and writes the signature beside it as board/i75w/manifest.sig. The first time, it
also writes board/i75w/update_key.txt, the public half of the key, which goes on each board over USB; after that it
refuses a key that does not match that file, because the boards would refuse its lists. When the files have not
changed and the list is already signed with this key, it changes nothing.

The private key is made once with openssl (see board/i75w/README.md) and is never committed to this repository.
In GitHub it is the repository secret BOARD_SIGNING_KEY, which .github/workflows/board-sign.yml uses to sign the list
on every change to board/i75w. Signing needs openssl and nothing else; the board checks the signature with the same
code this script uses to check its own work (sky/updater.py, signed).
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True   # leave no compiled files in board/i75w

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', 'board', 'i75w'))
KEY_FILE = os.path.join(ROOT, 'update_key.txt')
SIG_FILE = os.path.join(ROOT, 'manifest.sig')
MAN_FILE = os.path.join(ROOT, 'manifest.json')


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


board_manifest = load('board_manifest', os.path.join(HERE, 'board_manifest.py'))
updater = load('board_updater', os.path.join(ROOT, 'sky', 'updater.py'))


def openssl(*args, data=None):
    res = subprocess.run(('openssl',) + args, input=data, capture_output=True)
    if res.returncode != 0:
        sys.exit('openssl %s failed: %s' % (args[0], res.stderr.decode(errors='replace').strip()))
    return res.stdout


def public_key_text(pem):
    """The text of update_key.txt for a private key file: rsa3072-sha256, the modulus and the exponent in hex."""
    out = openssl('rsa', '-in', pem, '-noout', '-modulus').decode().strip()
    if not out.startswith('Modulus='):
        sys.exit('openssl did not give the key\'s modulus')
    n = out[len('Modulus='):].strip().lower()
    text = openssl('rsa', '-in', pem, '-noout', '-text').decode()
    if 'publicExponent: 65537 ' not in text:
        sys.exit('the key must use the exponent 65537 (openssl genrsa makes one that does)')
    if len(n) != 2 * updater.KEY_BYTES or int(n, 16) >> (8 * updater.KEY_BYTES - 1) != 1:
        sys.exit('the key must be 3072 bits: make it with  openssl genrsa -out update_key.pem 3072')
    return '%s\n%s\n10001\n' % (updater.KEY_KIND, n)


def sign(pem, data):
    """The hex signature on data (RSA, PKCS #1 v1.5, SHA-256), as the board reads it from manifest.sig."""
    return openssl('dgst', '-sha256', '-sign', pem, data=data).hex()


def key_from_text(text):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'update_key.txt')
        with open(p, 'w') as f:
            f.write(text)
        return updater.load_key(p)


def read(path, mode='r'):
    try:
        with open(path, mode) as f:
            return f.read()
    except OSError:
        return None


def main():
    args = sys.argv[1:]
    if len(args) != 2 or args[0] != '--key':
        sys.exit(__doc__.split('\n\n')[1])
    pem = args[1]
    if not os.path.isfile(pem):
        sys.exit('no key file at ' + pem)
    key_text = public_key_text(pem)
    key = key_from_text(key_text)
    on_boards = read(KEY_FILE)
    if on_boards is not None and on_boards != key_text:
        sys.exit('this key does not match board/i75w/update_key.txt, the key the boards hold, so they would refuse '
                 'its lists')
    if on_boards is None:
        with open(KEY_FILE, 'w') as f:
            f.write(key_text)
        print('wrote board/i75w/update_key.txt (the public key; it goes on each board over USB)')

    old_text = read(MAN_FILE, 'rb')
    old_sig = read(SIG_FILE)
    old_version = board_manifest.version_of('i75w')
    current = board_manifest.text_of(board_manifest.listing('i75w', old_version)).encode()
    if old_text == current and old_version and updater.signed(key, current, old_sig or ''):
        print('board/i75w/manifest.json is already signed and up to date (version %d)' % old_version)
        return
    version = max(old_version + 1, int(time.time()))
    text = board_manifest.text_of(board_manifest.listing('i75w', version)).encode()
    signature = sign(pem, text)
    if not updater.signed(key, text, signature):
        sys.exit('the new signature does not check out against the key, so nothing was written')
    with open(MAN_FILE, 'wb') as f:
        f.write(text)
    with open(SIG_FILE, 'w') as f:
        f.write(signature + '\n')
    print('signed board/i75w/manifest.json, version %d, and wrote board/i75w/manifest.sig' % version)


if __name__ == '__main__':
    main()
