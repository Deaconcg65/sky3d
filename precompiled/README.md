# Precompiled board files

The four largest files of board/i75w/sky, compiled ahead of time with mpy-cross (MicroPython, mpy version 6.3), so
the board doesn't have to compile them while it starts, which takes a lot of memory. Made from the same commit's
board/i75w/sky/*.py; rebuild them whenever those files change:

    for f in logic web screen net; do python3 -m mpy_cross -o precompiled/i75w/sky/$f.mpy board/i75w/sky/$f.py; done

On the board, MicroPython reads sky/logic.py before sky/logic.mpy, so the .py file of each must be deleted for its
.mpy to be used. Wi-Fi updates still send the .py files.
