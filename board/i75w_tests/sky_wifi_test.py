# sky_wifi_test.py
# skypuppy3d board, first test with no panels attached:
# joins Wi-Fi, then asks each of the three free flight networks for flights near Redding.

WIFI_NAME = ""
WIFI_PASSWORD = ""

import time
import network

try:
    from interstate75 import Interstate75
    i75 = Interstate75(display=Interstate75.DISPLAY_INTERSTATE75_128X64)
    def light(r, g, b):
        i75.set_led(r, g, b)
except Exception as err:
    print("Board light not available:", err)
    def light(r, g, b):
        pass

def fetch(host, path):
    """One HTTP/1.1 GET over TLS. Returns the answer's JSON, or raises with the answer's first line."""
    import json
    import socket
    try:
        import tls
    except ImportError:
        import ssl as tls
    addr = socket.getaddrinfo(host, 443, 0, socket.SOCK_STREAM)[0][-1]
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(10)
    sock.connect(addr)
    ctx = tls.SSLContext(tls.PROTOCOL_TLS_CLIENT)
    ctx.verify_mode = tls.CERT_NONE
    sock = ctx.wrap_socket(sock, server_hostname=host)
    sock.write(("GET %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: skypuppy3d-board-test\r\n"
                "Accept-Encoding: identity\r\nConnection: close\r\n\r\n" % (path, host)).encode())
    raw = b""
    while True:
        part = sock.read(1024)
        if not part:
            break
        raw += part
    sock.close()
    head, body = raw.split(b"\r\n\r\n", 1)
    lines = head.decode().split("\r\n")
    print("  Answer:", lines[0])
    for line in lines[1:]:
        if line.lower().startswith("date:"):
            print("  Server time:", line[5:].strip())
    if " 200 " not in lines[0] + " ":
        raise OSError(lines[0])
    if "transfer-encoding: chunked" in head.decode().lower():
        out = b""
        while True:
            size, body = body.split(b"\r\n", 1)
            n = int(size.split(b";")[0].decode(), 16)
            if n == 0:
                break
            out, body = out + body[:n], body[n + 2:]
        body = out
    return json.loads(body)


light(0, 0, 255)
network.country("US")
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
wlan.config(pm=0xa11140)
print("Joining", WIFI_NAME)
wlan.connect(WIFI_NAME, WIFI_PASSWORD)

for second in range(30):
    if wlan.isconnected():
        break
    if wlan.status() in (network.STAT_WRONG_PASSWORD, network.STAT_NO_AP_FOUND, network.STAT_CONNECT_FAIL):
        break
    time.sleep(1)

if not wlan.isconnected():
    light(255, 0, 0)
    reasons = {
        network.STAT_WRONG_PASSWORD: "wrong Wi-Fi password",
        network.STAT_NO_AP_FOUND: "Wi-Fi name not found (it must be a 2.4 GHz network)",
        network.STAT_CONNECT_FAIL: "the router refused the connection",
    }
    print("TEST FAILED:", reasons.get(wlan.status(), "no answer after 30 seconds"))
else:
    print("Connected. Board address:", wlan.ifconfig()[0])
    # the three free flight networks the board uses, in the board's order; the test passes when any one answers.
    # It asks in HTTP/1.1 like the board does: the firmware's requests module speaks HTTP/1.0, which they refuse.
    networks = (
        ("api.adsb.lol", "/v2/point/41.30/-73.38/10"),
        ("opendata.adsb.fi", "/api/v2/lat/41.30/lon/-73.38/dist/10"),
        ("api.airplanes.live", "/v2/point/41.30/-73.38/10"),
    )
    passed = []
    for host, path in networks:
        print("Asking", host, "for flights within 10 miles of Redding...")
        try:
            data = fetch(host, path)
            planes = data.get("ac") or data.get("aircraft") or []
            print("  Flights nearby:", len(planes))
            for p in planes[:5]:
                print("    ", (p.get("flight") or "no callsign").strip(), p.get("t", ""), p.get("alt_baro", ""))
            passed.append(host)
        except Exception as err:
            print("  No good answer:", err)
    if passed:
        light(0, 255, 0)
        print("TEST PASSED. Answered:", ", ".join(passed))
    else:
        light(255, 0, 0)
        print("TEST FAILED: none of the flight networks answered")
