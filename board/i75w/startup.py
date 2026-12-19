# Runs at every start, from main.py, before the board's program. It finishes an update that the board downloaded
# before it restarted, and puts the earlier version back when an update keeps failing. Updates never change this
# file, main.py or sky/updater.py, so a broken update can never stop the board for good.
#
# On MicroPython there is no drive for a computer to take over: Thonny reaches the files over USB at any time, so
# the board always owns its storage and nothing here waits on a button.
import os


def plain(path):
    # the same shape the updater allows (sky/updater.py, safe_path), written out here because this file never
    # changes: up to two folders of lower-case letters, digits and _, then such a file with one dot and a known
    # extension, so no name can stand for another or for a ".new" or ".old" working file. boot.py is refused because
    # MicroPython would run it before main.py, and update_key.txt because it holds the key update lists are checked
    # with; manifest.json is allowed here because the update itself replaces it
    ok = 'abcdefghijklmnopqrstuvwxyz0123456789_'
    if not 0 < len(path) <= 80:
        return False
    parts = path.split('/')
    if len(parts) > 3 or any(not p or any(c not in ok for c in p) for p in parts[:-1]):
        return False
    bits = parts[-1].split('.')
    if len(bits) != 2 or not bits[0] or any(c not in ok for c in bits[0]):
        return False
    if bits[1] not in ('py', 'mpy', 'json', 'bin', 'txt'):
        return False
    return path not in ('main.py', 'startup.py', 'sky/updater.py', 'boot.py', 'config.json', 'update_key.txt')


def folder(path):
    try:
        return bool(os.stat('/' + path)[0] & 0x4000)
    except OSError:
        return False


def folders_of(names):
    out = set()
    for n in names:
        parts = n.split('/')[:-1]
        for i in range(1, len(parts) + 1):
            out.add('/'.join(parts[:i]))
    return out


def there(path):
    try:
        os.stat('/' + path)
        return True
    except OSError:
        return False


def gone(path):
    try:
        os.remove('/' + path)
    except OSError:
        pass


def move(a, b):
    gone(b)
    if there(a):
        os.rename('/' + a, '/' + b)


# The three lists below (update.todo, update.swap, update.trial) each end with a line "end", so a list that a power
# cut left half written is never taken for a whole one. Each is written first under its name with ".new" on it and
# only then put in place, so the earlier list stays whole until its replacement is.
def whole_list(name):
    try:
        with open('/' + name) as f:
            lines = [line.strip().split(' ', 1) for line in f if line.strip()]
    except (OSError, ValueError):
        return None
    if not lines or lines[-1] != ['end']:
        return None
    return lines[:-1]


def read_list(name):
    lines = whole_list(name)
    if lines is None:
        lines = whole_list(name + '.new')   # the power went just after the old list was cleared
        if lines is not None:
            # put that whole copy in its place first, so the next write to name.new cannot spoil the only copy
            gone(name)
            rename(name + '.new', name)
    return lines or []


def drop_list(name):
    gone(name)
    gone(name + '.new')


def rename(a, b):
    os.rename('/' + a, '/' + b)


def write_list(name, first, steps):
    with open('/' + name + '.new', 'w') as f:
        if first is not None:
            f.write(first + '\n')
        for t in steps:
            f.write('%s %s\n' % (t[0], t[1]))
        f.write('end\n')
    gone(name)
    rename(name + '.new', name)


# 1. Finish an update that the board downloaded before it restarted. Each new file sits beside the old one with
# ".new" on its name, and update.todo lists them. The old files are kept with ".old" on their names, and
# update.trial lists them, until the new version has run for ten minutes (sky/app.py then clears them).
# update.swap is written before the first file is touched and removed after the last, and every step below can
# be run again, so a power cut part way through is finished at the next start instead of leaving a mix.
swap = read_list('update.swap')
todo = swap or read_list('update.todo')
if todo:
    names = [t[1].lower() for t in todo if len(t) == 2]
    good = all(len(t) == 2 and t[0] in ('put', 'del') and plain(t[1]) for t in todo)
    good = good and len(set(names)) == len(names)
    # never a name that is a folder, on the drive or for another file in the list
    good = good and not (set(names) & folders_of(names)) and not any(folder(t[1]) for t in todo)
    if good and not swap:
        good = all(there(t[1] + '.new') for t in todo if t[0] == 'put')
        if good:
            for t in todo:
                gone(t[1] + '.old')   # left from long ago, not part of this update
            write_list('update.swap', None, todo)
    if good:
        for t in todo:
            name = t[1]
            if t[0] == 'put' and not there(name + '.new'):
                continue                         # already swapped in
            if there(name):
                if there(name + '.old'):
                    gone(name)                   # the old file is already kept aside
                else:
                    rename(name, name + '.old')
            if t[0] == 'put':
                rename(name + '.new', name)
        # "add" marks a file that had no earlier version, so taking the update back only removes it
        kept = [('put' if there(t[1] + '.old') else 'add', t[1]) if t[0] == 'put' else t for t in todo]
        write_list('update.trial', '0', kept)
        drop_list('update.swap')
    else:
        for t in todo:
            if len(t) == 2 and plain(t[1]):
                gone(t[1] + '.new')
    drop_list('update.todo')

# 2. An update on trial: count this start. After three starts that each stopped before ten minutes, or three
# restarts the board made itself for memory during its first day, put the earlier version back, and keep the update list that failed so the board does not fetch it again. Each step of
# taking it back can run again too: a file is only replaced while its ".old" copy is still there, and
# update.trial goes only once every step is done, so a power cut here is finished at the next start.
trial = read_list('update.trial')
if trial and trial[0] == ['worked']:
    # the new version proved itself and sky/app.py was clearing the earlier one away when the power went:
    # finish that, and never take this update back
    for t in trial[1:]:
        if len(t) == 2 and t[0] in ('put', 'add', 'del') and plain(t[1]):
            gone(t[1] + '.old')
    drop_list('update.trial')
elif trial:
    steps = [t for t in trial[1:] if len(t) == 2 and t[0] in ('put', 'add', 'del') and plain(t[1])]
    day = trial[0][0] == 'day'
    if day:
        # it ran its first ten minutes and is now on its first day (Chris, December 19: "Add it now"): sky/app.py
        # counts each restart it makes itself for memory; a start after a power cut is not counted
        try:
            starts = 1 + int(trial[0][1].split()[0])
        except (ValueError, IndexError):
            starts = 99
    else:
        try:
            starts = int(trial[0][0]) + 1
        except (ValueError, IndexError):
            starts = 99
    if starts > 3:
        if there('manifest.json.old') and there('manifest.json'):
            move('manifest.json', 'manifest.refused')
        for t in steps:
            name = t[1]
            if t[0] == 'add':
                gone(name)
            elif there(name + '.old'):
                gone(name)
                rename(name + '.old', name)
        # a note for sky/app.py, which tells the owner's phone once the board is back on the internet (Chris,
        # December 19: "if that happens, it has to let me know"): "start" or "day", for which test it failed
        with open('/update.taken_back', 'w') as f:
            f.write('day\n' if day else 'start\n')
        drop_list('update.trial')
    elif not day:
        write_list('update.trial', '%d' % starts, steps)
