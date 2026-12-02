# sky_wifi_test.py
# skypuppy3d board, first test with no panels attached:
# joins Wi-Fi, then asks each of the three free flight networks for flights near Redding.

WIFI_NAME = ""
WIFI_PASSWORD = ""

import time
import network
import requests

try:
    from interstate75 import Interstate75
    i75 = Interstate75(display=Interstate75.DISPLAY_INTERSTATE75_128X64)
    def light(r, g, b):
        i75.set_led(r, g, b)
except Exception as err:
    print("Board light not available:", err)
    def light(r, g, b):
        pass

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
    # the three free flight networks the board uses, in the board's order; the test passes when any one answers
    networks = (
        ("airplanes.live", "https://api.airplanes.live/v2/point/41.30/-73.38/10"),
        ("adsb.lol", "https://api.adsb.lol/v2/point/41.30/-73.38/10"),
        ("adsb.fi", "https://opendata.adsb.fi/api/v2/lat/41.30/lon/-73.38/dist/10"),
    )
    passed = []
    for name, url in networks:
        print("Asking", name, "for flights within 10 miles of Redding...")
        try:
            r = requests.get(url, headers={"User-Agent": "skypuppy3d-board-test"})
            print("  Answer code:", r.status_code)
            for key in r.headers:
                if key.lower() == "date":
                    print("  Server time:", r.headers[key])
            if r.status_code != 200:
                r.close()
                continue
            data = r.json()
            r.close()
            planes = data.get("ac") or data.get("aircraft") or []
            print("  Flights nearby:", len(planes))
            for p in planes[:5]:
                print("    ", (p.get("flight") or "no callsign").strip(), p.get("t", ""), p.get("alt_baro", ""))
            passed.append(name)
        except Exception as err:
            print("  No answer:", err)
    if passed:
        light(0, 255, 0)
        print("TEST PASSED. Answered:", ", ".join(passed))
    else:
        light(255, 0, 0)
        print("TEST FAILED: none of the flight networks answered")
