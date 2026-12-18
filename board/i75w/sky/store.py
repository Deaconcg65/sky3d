# What the board keeps in its own storage besides its software: its settings (config.json, which never leaves the
# board) and the ZIP code table. The update lists are kept by sky/updater.py.
import json
import os

from sky import logic

CONFIG = '/config.json'
ZIPS = '/zips.bin'


def load_config():
    c = None
    for path in (CONFIG, CONFIG + '.tmp'):   # the spare copy is the settings when the power went mid-save
        try:
            with open(path) as f:
                c = json.load(f)
        except (OSError, ValueError):
            continue
        if path != CONFIG:
            # put that whole copy in its place first, so the next save through the spare cannot spoil the only copy
            try:
                os.remove(CONFIG)
            except OSError:
                pass
            try:
                os.rename(path, CONFIG)
            except OSError:
                pass
        break
    if not isinstance(c, dict) or not isinstance(c.get('ssid'), str) or not c['ssid']:
        return None
    if not all(isinstance(c.get(k), (int, float)) for k in ('lat', 'lon')):
        return None
    c.setdefault('password', '')
    c.setdefault('antenna', '')
    if not isinstance(c.get('follow'), list):
        c['follow'] = []
    return c


def save_config(c):
    """Write the settings, through a spare file so a power cut cannot leave half of them."""
    with open(CONFIG + '.tmp', 'w') as f:
        json.dump(c, f)
    try:
        os.remove(CONFIG)
    except OSError:
        pass
    os.rename(CONFIG + '.tmp', CONFIG)


def zip_place(zipcode):
    try:
        size = os.stat(ZIPS)[6]
        with open(ZIPS, 'rb') as f:
            return logic.find_zip(f, size, zipcode)
    except OSError:
        return None


def zip_nearest(lat, lon):
    try:
        size = os.stat(ZIPS)[6]
        with open(ZIPS, 'rb') as f:
            return logic.nearest_zip(f, size, lat, lon)
    except OSError:
        return ''


def remove(path):
    try:
        os.remove(path)
    except OSError:
        pass
