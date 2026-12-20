"""
Crate — ui.py
The setup screens: arrow-key menus and a folder tree with tick boxes, drawn inline in the normal terminal (no full
screen: each answered menu shrinks to one line, so the whole setup reads top to bottom), or plain typed answers when
there's no real terminal (piped input, tests). Standard library only: init.py runs before crate's venv exists.
"""

import getpass
import os
import select
import shutil
import sys
import termios
import tty
from contextlib import contextmanager

from .folders import flatten, leaves

STEP = {"text": ""}  # "crate setup · step 3 of 9", shown above each screen


def interactive():
    return (sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM", "dumb") != "dumb"
            and not os.environ.get("CRATE_PLAIN"))


def _c(code, text):
    return f"\033[{code}m{text}\033[0m" if sys.stdout.isatty() else text


# --- the folder tree ----------------------------------------------------------------------------------------------

class TreeState:
    """Folders with tick boxes. Ticking a folder ticks everything inside it; a partly ticked folder shows [-]."""

    def __init__(self, nodes, ticked):
        self.rows = flatten(nodes)
        self.leaves = {n.rel: {leaf.rel for leaf in leaves(n)} for n in self.rows}
        every = set().union(*self.leaves.values()) if self.rows else set()
        self.ticked = set(ticked) & every
        self.cursor = 0

    def mark(self, node):
        inside = self.leaves[node.rel]
        if inside <= self.ticked:
            return "x"
        return "-" if inside & self.ticked else " "

    def move(self, step):
        self.cursor = max(0, min(len(self.rows) - 1, self.cursor + step))

    def toggle(self):
        inside = self.leaves[self.rows[self.cursor].rel]
        if inside <= self.ticked:
            self.ticked -= inside
        else:
            self.ticked |= inside

    def lines(self, width=44):
        out = []
        for i, n in enumerate(self.rows):
            name = "  " * n.depth + n.rel.rsplit("/", 1)[-1] + ("/" if n.children else "")
            line = f"{'❯' if i == self.cursor else ' '} [{self.mark(n)}] {name}"
            out.append(f"{line.ljust(width)} {n.tracks:>4}" if n.tracks else line)
        return out

    def result(self):
        return set(self.ticked)


def parse_numbers(text):
    """ "1,3-5" → [1, 3, 4, 5] """
    numbers = []
    for part in text.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            numbers += list(range(int(a), int(b) + 1))
        else:
            numbers.append(int(part))
    return numbers


# --- inline menus -------------------------------------------------------------------------------------------------

_KEEP_GOING = object()
KEYS = {"\x1b[A": "up", "\x1bOA": "up", "\x1b[B": "down", "\x1bOB": "down", "k": "up", "j": "down",
        " ": "space", "\r": "enter", "\n": "enter"}


def parse_key(read_char):
    """One key press from single characters: arrow keys come as ESC [ A or ESC O A depending on the terminal."""
    ch = read_char()
    if ch == "\x1b":
        ch += read_char() + read_char()
    return KEYS.get(ch)


def window(count, cursor, size):
    """(start, end) of the visible rows: everything if it fits, else a window that follows the cursor."""
    if count <= size:
        return 0, count
    start = min(max(0, cursor - size // 2), count - size)
    return start, start + size


@contextmanager
def _keyboard():
    """Read single key presses without echo (Ctrl+C still works); yields a function returning key names."""
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    tty.setcbreak(fd)

    def read_char(timeout=None):
        if timeout is not None and not select.select([fd], [], [], timeout)[0]:
            return ""
        return os.read(fd, 1).decode("utf-8", "replace")

    def read_key():
        while True:  # ignore keys that mean nothing here
            calls = [0]

            def next_char():  # wait for the first character; the rest of an arrow key follows immediately
                calls[0] += 1
                return read_char(None if calls[0] == 1 else 0.05)
            key = parse_key(next_char)
            if key:
                return key
    try:
        yield read_key
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)


def _cut(text, width):
    return text if len(text) <= width else text[:max(1, width - 1)] + "…"


def _menu(title, hint, get_lines, get_cursor, on_key, answer, *, read_key, out, width, height):
    """Draw the menu under the question, redraw it in place on each key, and when it's done replace it with one line:
    "✓ <question> › <answer>"."""
    size = max(3, min(15, height - 6))
    drawn = 0

    def draw():
        nonlocal drawn
        lines, cursor = get_lines(), get_cursor()
        start, end = window(len(lines), cursor, size)
        block = [_c("90", _cut(STEP["text"], width))] if STEP["text"] else []
        block += [_c("1", _cut(t, width)) for t in title.splitlines()]
        for i in range(start, end):
            line = _cut(lines[i], width)
            block.append(_c("32;1", line) if i == cursor else line)
        if end - start < len(lines):
            block.append(_c("90", f"  ({start + 1}–{end} of {len(lines)})"))
        block.append(_c("90", _cut(hint, width)))
        out.write((f"\033[{drawn}A" if drawn else "") + "\033[J" + "\n".join(block) + "\n")
        out.flush()
        drawn = len(block)

    out.write("\033[?25l")  # hide the cursor while the menu is up
    done = False
    try:
        draw()
        while True:
            result = on_key(read_key())
            if result is not _KEEP_GOING:
                said = answer(result)
                question = _cut(title.splitlines()[0], max(10, width - len(said) - 5))
                out.write(f"\033[?25h\033[{drawn}A\033[J" + _c("32", "✓") + f" {question} " + _c("90", "›") +
                          f" {_cut(said, max(5, width - len(question) - 5))}\n")
                done = True
                return result
            draw()
    finally:
        if not done:
            out.write("\033[?25h")  # Ctrl+C: give the cursor back
        out.flush()


def _screen_size():
    size = shutil.get_terminal_size((80, 24))
    return size.columns - 1, size.lines


def _choose_inline(title, options, default, *, read_key, out, width, height):
    state = {"cursor": default}

    def on_key(key):
        if key in ("up", "down"):
            state["cursor"] = max(0, min(len(options) - 1, state["cursor"] + (1 if key == "down" else -1)))
            return _KEEP_GOING
        return state["cursor"] if key == "enter" else _KEEP_GOING

    return _menu(title, "↑↓ move · enter select",
                 lambda: [f"{'❯' if i == state['cursor'] else ' '} {o}" for i, o in enumerate(options)],
                 lambda: state["cursor"], on_key, lambda i: options[i].split("  ")[0].strip(),
                 read_key=read_key, out=out, width=width, height=height)


def _pick_tree_inline(title, nodes, ticked, *, read_key, out, width, height):
    tree = TreeState(nodes, ticked)

    def on_key(key):
        if key in ("up", "down"):
            tree.move(1 if key == "down" else -1)
        elif key == "space":
            tree.toggle()
        elif key == "enter":
            return tree.result()
        return _KEEP_GOING

    return _menu(title, "↑↓ move · space tick · enter done", tree.lines, lambda: tree.cursor, on_key,
                 lambda r: f"{len(r)} folder{'s' if len(r) != 1 else ''} ticked",
                 read_key=read_key, out=out, width=width, height=height)


# --- the questions ------------------------------------------------------------------------------------------------

def _ask(prompt):
    try:
        return input(prompt)
    except EOFError:
        return ""


def choose(title, options, default=0):
    """Pick one option (index). Arrow keys + Enter, or a number when typed."""
    if not interactive():
        print(f"\n{title}")
        for i, opt in enumerate(options, 1):
            print(f"  {i}) {opt}")
        while True:
            answer = _ask(f"Choose [{default + 1}]: ").strip()
            if not answer:
                return default
            if answer.isdigit() and 1 <= int(answer) <= len(options):
                return int(answer) - 1
            print(f"  Type a number from 1 to {len(options)}.")
    width, height = _screen_size()
    with _keyboard() as read_key:
        return _choose_inline(title, options, default, read_key=read_key, out=sys.stdout, width=width, height=height)


def pick_tree(title, nodes, ticked):
    """Tick folders (the ticked deepest folders are returned)."""
    tree = TreeState(nodes, ticked)
    if not tree.rows:
        return set()
    if not interactive():
        print(f"\n{title}")
        for i, line in enumerate(tree.lines(), 1):
            print(f"  {i:>2}) {line[2:]}")
        while True:
            answer = _ask("Numbers to tick (e.g. 1,4-6), Enter to keep as shown: ").strip()
            if not answer:
                return tree.result()
            try:
                picked = parse_numbers(answer)
                if not all(1 <= n <= len(tree.rows) for n in picked):
                    raise ValueError
            except ValueError:
                print(f"  Use numbers from 1 to {len(tree.rows)}, like 1,4-6.")
                continue
            return set().union(*(tree.leaves[tree.rows[n - 1].rel] for n in picked))

    width, height = _screen_size()
    with _keyboard() as read_key:
        return _pick_tree_inline(title, nodes, ticked, read_key=read_key, out=sys.stdout, width=width, height=height)


def ask_text(title, current="", hidden=False):
    """A typed answer; Enter keeps the current one. hidden: don't show the saved value (links, IDs)."""
    shown = (" [saved ✓, Enter keeps it]" if hidden else f" [{current}]") if current else ""
    answer = _ask(f"\n{_c('1', title)}{shown}\n> ").strip()
    return answer or current


def ask_secret(title, has_value):
    """A hidden typed answer. None = keep the saved one (Enter)."""
    hint = " (Enter keeps the saved one)" if has_value else ""
    try:
        answer = getpass.getpass(f"\n{title}{hint}\n> ").strip()
    except EOFError:
        answer = ""
    return answer or None


def summary(items):
    """Every answer on one screen. None = save; otherwise the index of the item to change."""
    choice = choose("Everything right?", ["Save and finish"] + [f"{label}: {value}" for label, value in items])
    return None if choice == 0 else choice - 1
