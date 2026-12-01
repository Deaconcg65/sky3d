# skypuppy3d LED flight board, Pimoroni Interstate 75 W (RP2350) running Pimoroni MicroPython.
#
# MicroPython runs this file at every start. It only:
#   1. stays out of the way when button B is held while the board is plugged in, so Thonny always has a quiet board;
#   2. runs startup.py, which finishes a downloaded update or puts the earlier version back;
#   3. starts the board's program, sky/app.py, and restarts the board if that program ever stops with an error.
# Updates never change this file, startup.py or sky/updater.py. See board/i75w/README.md in the repository.
import time

import machine

BUTTON_B = 15   # GP15 on the Interstate 75 W (RP2350); pressed reads 0

if machine.Pin(BUTTON_B, machine.Pin.IN, machine.Pin.PULL_UP).value() == 0:
    print('Button B was held: the board program is not started. Unplug and plug in again to start it.')
else:
    import startup   # noqa: F401  (finishes or takes back an update; see startup.py)
    try:
        import sky.app   # noqa: F401  (runs the board; it never returns)
    except Exception as e:   # anything at all, including a broken update: wait a little, then start again
        print('sky.app stopped:', repr(e))
        time.sleep(15)
        machine.reset()
