"""
Crate — ui.py
The setup screens: arrow-key menus and a folder tree with tick boxes (curses), or plain typed answers when
there's no real terminal (piped input, tests). Standard library only: init.py runs before crate's venv exists.
"""

import getpass
import locale
import os
import sys

from folders import flatten, leaves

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


# --- curses screens -----------------------------------------------------------------------------------------------

_KEEP_GOING = object()
_ENTER = (10, 13)


def _screen(title, hint, get_lines, get_cursor, on_key):
    import curses

    def main(stdscr):
        curses.curs_set(0)
        try:
            curses.use_default_colors()
            curses.init_pair(1, curses.COLOR_GREEN, -1)
            curses.init_pair(2, 8 if curses.COLORS > 8 else curses.COLOR_WHITE, -1)
            green, grey = curses.color_pair(1), curses.color_pair(2)
        except curses.error:
            green, grey = curses.A_BOLD, curses.A_DIM
        top = 0
        while True:
            stdscr.erase()
            height, width = stdscr.getmaxyx()
            y = 0
            if STEP["text"]:
                stdscr.addnstr(y, 0, STEP["text"], width - 1, grey)
                y += 1
            for line in title.splitlines():
                stdscr.addnstr(y, 0, line, width - 1, curses.A_BOLD)
                y += 1
            y += 1
            body = max(1, height - y - 2)
            lines, cursor = get_lines(), get_cursor()
            top = min(max(top, cursor - body + 1), cursor)
            for i, line in enumerate(lines[top:top + body]):
                stdscr.addnstr(y + i, 0, line, width - 1, green | curses.A_BOLD if top + i == cursor else 0)
            stdscr.addnstr(height - 1, 0, hint, width - 1, grey)
            stdscr.refresh()
            result = on_key(_read_key(stdscr))
            if result is not _KEEP_GOING:
                return result

    locale.setlocale(locale.LC_ALL, "")
    os.environ.setdefault("ESCDELAY", "25")
    return curses.wrapper(main)


def _read_key(stdscr):
    """One key press; arrow keys arrive as KEY_UP/KEY_DOWN, or as raw escape sequences (ESC [ A / ESC O A)
    depending on the terminal's mode — both are understood."""
    import curses
    key = stdscr.getch()
    if key != 27:
        return key
    stdscr.nodelay(True)
    try:
        seq = [stdscr.getch(), stdscr.getch()]
    finally:
        stdscr.nodelay(False)
    if seq[0] in (ord("["), ord("O")):
        return {ord("A"): curses.KEY_UP, ord("B"): curses.KEY_DOWN}.get(seq[1], -1)
    return 27


def _arrow(key):
    import curses
    if key in (curses.KEY_UP, ord("k")):
        return -1
    if key in (curses.KEY_DOWN, ord("j")):
        return 1
    return 0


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
    state = {"cursor": default}

    def on_key(key):
        step = _arrow(key)
        if step:
            state["cursor"] = max(0, min(len(options) - 1, state["cursor"] + step))
            return _KEEP_GOING
        return state["cursor"] if key in _ENTER else _KEEP_GOING

    return _screen(title, "↑↓ move · enter select",
                   lambda: [f"{'❯' if i == state['cursor'] else ' '} {o}" for i, o in enumerate(options)],
                   lambda: state["cursor"], on_key)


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

    def on_key(key):
        step = _arrow(key)
        if step:
            tree.move(step)
        elif key == ord(" "):
            tree.toggle()
        elif key in _ENTER:
            return tree.result()
        return _KEEP_GOING

    return _screen(title, "↑↓ move · space tick · enter done", tree.lines, lambda: tree.cursor, on_key)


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
