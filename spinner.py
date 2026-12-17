"""
Crate — spinner.py
A spinner with a timer for slow steps ("⠙ Reading your review sheet… 0:42"), ending with "✓ … (0:20)".
Only shown in a terminal. Standard library only.
"""

import itertools
import sys
import threading
import time
from contextlib import contextmanager

FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


def clock(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes}:{seconds:02d}"


@contextmanager
def spinner(label, stream=None, enabled=None, interval=0.1):
    stream = stream or sys.stdout
    if enabled is None:
        enabled = stream.isatty()
    if not enabled:
        yield
        return
    start, stop = time.time(), threading.Event()

    def spin():
        for frame in itertools.cycle(FRAMES):
            if stop.is_set():
                return
            stream.write(f"\r\033[K  {frame} {label}… {clock(time.time() - start)}")
            stream.flush()
            stop.wait(interval)

    thread = threading.Thread(target=spin, daemon=True)
    thread.start()
    finished = False
    try:
        yield
        finished = True
    finally:
        stop.set()
        thread.join()
        stream.write(f"\r\033[K  {'✓' if finished else '✗'} {label} ({clock(time.time() - start)})\n")
        stream.flush()
