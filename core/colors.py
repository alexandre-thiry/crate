"""
Crate — colors.py
Terminal colours, only when printing to a terminal (logs and pipes stay plain; NO_COLOR turns them off).
grey = normal skips, green = what got done, red = real problems. Standard library only.
"""

import os
import sys

COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def paint(code, text, on=None):
    return f"\033[{code}m{text}\033[0m" if (COLOR if on is None else on) else text


def grey(text):   # normal skips: rejected results, DRM-locked uploads, hints
    return paint("90", text)


def green(text):  # what got downloaded or filed
    return paint("32", text)


def red(text):    # real problems: a track that failed, a broken search, a tool error
    return paint("31", text)


def bold(text):
    return paint("1", text)
