# Setup mode: the board makes its own Wi-Fi network, shows its name on the panels, and serves the setup page to the
# phone that joins it. It comes on the first time the board starts, when button A is held while it is plugged in, and
# by itself when the Wi-Fi it was given would not let it join.
import socket
import time

import machine
import network

from sky import store, web
from sky.screen import AMBER, GREY, WHITE

NETWORK = 'skypuppy3d-setup'
ADDRESS = '192.168.4.1'


class Conn:
    """The phone's connection, with the two calls web.py uses. MicroPython's sockets have no recv_into."""

    def __init__(self, sock):
        self.sock = sock

    def recv_into(self, buf):
        data = self.sock.recv(len(buf))
        n = len(data)
        buf[:n] = data
        return n

    def send(self, view):
        return self.sock.send(bytes(view))


def heard_networks():
    """The Wi-Fi networks the board can hear, strongest first, for the list on the setup page. The board's radio only
    hears 2.4 GHz networks."""
    names, seen = [], set()
    try:
        sta = network.WLAN(network.STA_IF)
        sta.active(True)
        found = sorted(sta.scan(), key=lambda n: -n[3])
    except (OSError, RuntimeError):
        return names
    for n in found:
        try:
            name = n[0].decode()
        except UnicodeError:
            continue
        if name and name not in seen and len(names) < 15:
            seen.add(name)
            names.append(name)
    return names


def start_network():
    try:
        network.WLAN(network.STA_IF).active(False)
    except OSError:
        pass
    ap = network.WLAN(network.AP_IF)
    try:
        ap.config(ssid=NETWORK, security=0)    # an open network, so a phone joins it with one tap
    except (TypeError, ValueError):
        ap.config(essid=NETWORK, security=0)
    ap.active(True)
    for _ in range(50):
        if ap.active():
            break
        time.sleep(0.1)
    try:
        return ap.ifconfig()[0] or ADDRESS
    except OSError:
        return ADDRESS


def run(screen, old, why=''):
    """Never returns: the board restarts once the phone has saved good settings."""
    old = dict(old or {})
    if why:
        old['error'] = why
    screen.show('Setting up', 'one moment')
    networks = heard_networks()
    address = start_network()
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(socket.getaddrinfo('0.0.0.0', 80)[0][-1])
    server.listen(2)
    server.settimeout(1)
    pages = [('Set me up', ['On your phone, join', 'the Wi-Fi network', NETWORK, 'then open ' + address], WHITE)]
    if why:
        pages.insert(0, ("Couldn't join Wi-Fi", [old.get('ssid', ''), 'Check the name and', 'password on your phone'],
                         AMBER))
    turn = 0
    screen.led(0, 0, 40)
    while True:
        top, lines, colour = pages[(turn // 5) % len(pages)]
        screen.page(top, lines, colour, GREY)
        turn += 1
        try:
            sock, _ = server.accept()
        except OSError:
            continue
        choice = None
        try:
            sock.settimeout(5)
            choice = web.handle(Conn(sock), networks, old, store.zip_place)
        except (OSError, RuntimeError, ValueError):
            pass
        finally:
            try:
                sock.close()
            except OSError:
                pass
        if choice is not None:
            try:
                store.save_config(choice)
            except OSError:
                screen.show("Can't save settings", 'Unplug and try again', AMBER)
                time.sleep(10)
                continue
            screen.show('Saved. Joining', choice['ssid'])
            time.sleep(3)
            machine.reset()
