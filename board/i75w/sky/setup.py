# Setup mode: the board makes its own Wi-Fi network, shows its name and a code to scan on the panels, and serves the
# settings page to the phone that joins it. It answers every name lookup with itself, so a phone opens the page by
# itself once it joins, the way a hotel's Wi-Fi does. It comes on the first time the board starts, when button A is
# held while it is plugged in, and by itself when the Wi-Fi it was given would not let it join or cannot be found (a
# board that has moved house). Opened by itself for a saved Wi-Fi, it gives up after ten quiet minutes with no phone on
# it and the board tries that Wi-Fi again, so a router that was only off for a while does no harm.
import os
import socket
import time

import machine
import network

from sky import logic, store, web
from sky.screen import AMBER, GREY, WHITE

NETWORK = web.SETUP_NETWORK
ADDRESS = web.SETUP_ADDRESS
JOIN_CODE = 'WIFI:S:%s;;' % NETWORK   # a phone camera reads this and offers to join the open network (no T: means no
#                                      password, and the shorter code gets bigger squares)
PAGE_SECONDS = {'warn': 8, 'code': 30, 'text': 10}   # the setup screens take turns: the code to scan stays longest
Conn = web.Conn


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


def start_names():
    """A socket that answers name lookups (port 53) without waiting, or None if it cannot be opened."""
    try:
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        udp.bind(socket.getaddrinfo('0.0.0.0', 53)[0][-1])
        udp.settimeout(0)
        return udp
    except OSError:
        return None


def answer_names(udp, address):
    """Answer the name lookups waiting, a few at most. Returns how many were waiting (a phone is using the board)."""
    asked = 0
    for _ in range(4):
        try:
            query, sender = udp.recvfrom(512)
        except OSError:
            return asked
        asked += 1
        reply = web.dns_answer(query, address)
        if reply:
            try:
                udp.sendto(reply, sender)
            except OSError:
                pass
    return asked


def phone_on(ap):
    """Whether a phone (or anything) is on the setup network now. False when the radio cannot say."""
    try:
        return bool(ap.status('stations'))
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def run(screen, old, why='', heading="Couldn't join Wi-Fi", lines=None, retry_after=None):
    """Never returns: the board restarts once the phone has saved good settings, or, when retry_after is given (setup
    opened by itself for a saved Wi-Fi), after that many seconds with no phone on the setup network, to try it again.
    heading and lines are the board's own warning, shown in turn with the code to scan when why is given."""
    old = dict(old or {})
    if why:
        old['error'] = why
    screen.show('Setting up', 'one moment')
    networks = heard_networks()
    address = start_network()
    token = web.new_token(os.urandom(8))
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(socket.getaddrinfo('0.0.0.0', 80)[0][-1])
    server.listen(2)
    server.settimeout(0)
    udp = start_names()
    pages = [('code', ['Scan to join', 'skypuppy3d', '-setup', 'then open', address]),
             ('text', ['On your phone, join', 'the Wi-Fi network', NETWORK, 'then open ' + address])]
    if why:
        pages.insert(0, ('warn', lines or [old.get('ssid', ''), 'Check the name and', 'password on your phone']))
    screen.led(0, 0, 40)
    started = quiet_from = time.time()
    ap = network.WLAN(network.AP_IF)
    cycle = sum(PAGE_SECONDS[k] for k, _ in pages)
    while True:
        at = (time.time() - started) % cycle
        for kind, words in pages:
            if at < PAGE_SECONDS[kind]:
                break
            at -= PAGE_SECONDS[kind]
        if kind == 'code':
            screen.code_page(JOIN_CODE, words, 'Set me up')
        elif kind == 'warn':
            screen.page(heading, words, AMBER, GREY)
        else:
            screen.page('Set me up', words, WHITE, GREY)
        if udp is not None and answer_names(udp, address):
            quiet_from = time.time()
        elif retry_after and time.time() - quiet_from >= retry_after:
            if logic.setup_gives_up(retry_after, time.time() - quiet_from, phone_on(ap)):
                screen.show('Trying Wi-Fi', old.get('ssid', ''))
                time.sleep(2)
                machine.reset()
            quiet_from = time.time()     # a phone is on it: give it another full wait
        web.zip_nearest = store.zip_nearest
        choice = web.serve_one(server, networks, old, store.zip_place, token)
        if choice is None:
            time.sleep(0.05)
            continue
        try:
            store.save_config(choice)
        except OSError:
            screen.show("Can't save settings", 'Unplug and try again', AMBER)
            time.sleep(10)
            continue
        screen.show('Saved. Joining', choice['ssid'])
        time.sleep(3)
        machine.reset()
