#!/usr/bin/env python3
"""
Crate — sort.py
Suggests a folder for every new track in staging, lets you review the list, then files what you ticked.

  crate sort                        suggest (your mode from crate init: genre or energy)
  crate sort apply                  file the ticked rows
  crate sort genre | energy [apply] use that mode just this once
  (--apply works too)

Genre: your history first, then Claude with web search (Beatport first). Energy: the audio analysis
(peak ≥ 70, warm up 59–69, closing < 59). The review list is the Google Sheet or sort_review.txt (crate init).
Only crate itself moves files: out of staging, into a genre or energy folder, never overwriting.
"""

import os
import shutil
import subprocess
import sys
from dataclasses import replace

from core import claude_cli
from core import energy
from core import genre
from core import review
from core import sheet
from core.colors import green, grey, red
from core.config import PROJECT_DIR, SETTINGS
from core.filing import ENERGY_LEVELS, file_track
from core.folders import genre_folders, resolve, staged_tracks, uncovered

COST_NOTED = os.path.join(PROJECT_DIR, ".crate-cost-noted")
MODES = ("genre", "energy")


def parse_args(argv, default_mode):
    """→ (mode, apply). Words: genre, energy, apply (or --apply)."""
    mode, apply = default_mode, False
    for word in (a.lower() for a in argv):
        if word in ("apply", "--apply"):
            apply = True
        elif word in MODES:
            mode = word
        else:
            raise ValueError(word)
    return mode, apply


# --- the review list: Google Sheet or text file ------------------------------------------------------------------

def _uses_sheet(settings):
    return settings.review == "sheet" and bool(settings.sheet_id)


def load_rows(settings):
    return sheet.read(settings) if _uses_sheet(settings) else review.read_file(review.REVIEW_FILE)


def save_rows(settings, rows):
    if _uses_sheet(settings):
        sheet.write(settings, rows)
    else:
        review.write_file(review.REVIEW_FILE, rows)


def where(settings):
    return sheet.url(settings.sheet_id) if _uses_sheet(settings) else review.REVIEW_FILE


def open_file(path):
    """Open the review file in the default text editor (only when running in a terminal)."""
    if not sys.stdout.isatty():
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    if shutil.which(opener):
        subprocess.run([opener, path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# --- crate sort ---------------------------------------------------------------------------------------------------

def _note_cost_once(settings):
    if os.path.exists(COST_NOTED):
        return
    paying = "your Anthropic API credits" if settings.anthropic_api_key else "your Claude plan's usage"
    print(grey(f"Note: genre sorting uses {paying}: about 4 cents per track Claude looks up (tracks your history decides are free)."))
    print(grey("      Claude usage is shown at the end of each run."))
    open(COST_NOTED, "w").close()


def _summary(rows):
    skips = sum(r.target == "skip" for r in rows)
    unsure = sum(r.sure in ("low", "medium") for r in rows)
    parts = [f"{len(rows)} new suggestion{'s' if len(rows) != 1 else ''}"]
    if skips:
        parts.append(f"{skips} skip")
    if unsure:
        parts.append(f"{unsure} to check (not sure)")
    return ", ".join(parts)


def _staging_missing(settings):
    """A missing staging folder (music drive unplugged, folder moved) would look like "everything left staging"
    and empty the review list: stop instead."""
    if os.path.isdir(settings.staging_dir):
        return False
    print(red(f"Can't find the staging folder {settings.staging_dir} (is the drive connected?). Nothing changed."))
    return True


def suggest_flow(mode, settings):
    if mode not in MODES:
        print("Sorting is off. Turn it on with: crate init")
        return 0
    if _staging_missing(settings):
        return 1
    if mode == "genre":
        if not claude_cli.available():
            print(red(f"Claude Code isn't installed, and genre sorting needs it: {claude_cli.INSTALL_HINT}"))
            return 1
        if not genre_folders(settings):
            print(red("No genre folders chosen yet. Pick them with: crate init"))
            return 1

    staged = staged_tracks(settings)
    try:
        listed = load_rows(settings)
    except claude_cli.ClaudeError as e:
        print(red(f"Couldn't read the review sheet: {e}"))
        return 1
    rows = review.cleanup(listed, staged)
    new = review.new_files(rows, staged)
    if not new:
        print(f"Nothing new in staging. {len(rows)} waiting for review: {where(settings)}" if rows
              else "Nothing in staging to sort.")
        if len(rows) != len(listed) and not _uses_sheet(settings):
            save_rows(settings, rows)  # rows for tracks moved by hand are gone
        return 0

    error = None
    if mode == "genre":
        _note_cost_once(settings)
        print(f"Suggesting genres for {len(new)} new track{'s' if len(new) != 1 else ''}…")
        # in a terminal the spinner shows each step; in logs, one line per step
        added, error = genre.suggest(new, settings, progress=lambda m: None if sys.stdout.isatty() else print(grey(m)))
    else:
        print(f"Scoring the energy of {len(new)} new track{'s' if len(new) != 1 else ''}…")
        try:
            added = energy.suggest(new, settings, progress=lambda m: print(grey(f"  {m}")))
        except energy.EnergyUnavailable as e:
            print(red(str(e)))
            return 1

    try:
        save_rows(settings, rows + added)
    except claude_cli.ClaudeError as e:
        print(red(f"Couldn't update the review sheet: {e}"))
        return 1
    print(green(_summary(added)) + f" → {where(settings)}")
    if added and not _uses_sheet(settings):
        open_file(review.REVIEW_FILE)
    if mode == "genre":
        for folder in uncovered(settings):
            print(grey(f'Note: "{folder}" isn\'t used for genre sorting yet. Run crate init to add it.'))
    if claude_cli.spent:
        print(grey(f"Claude usage this run: about ${claude_cli.spent:.2f}"))
    if error:
        print(red(f"Stopped early: {error}. Run crate sort again to continue."))
        return 1
    print("Tick what you agree with, then run: crate sort apply")
    return 0


# --- crate sort apply ---------------------------------------------------------------------------------------------

def _destination(target, folders):
    if target.lower() in ENERGY_LEVELS:
        return target.lower()
    return resolve(target, folders)


def apply_flow(settings):
    if _staging_missing(settings):
        return 1
    try:
        rows = load_rows(settings)
    except claude_cli.ClaudeError as e:
        print(red(f"Couldn't read the review sheet: {e}"))
        return 1
    folders = genre_folders(settings)
    kept, filed, problems = [], 0, 0
    for r in review.cleanup(rows, staged_tracks(settings)):  # rows for tracks no longer in staging are dropped
        target = r.final.strip()
        if not r.ok or target.lower() == "skip":
            kept.append(replace(r, ok=False))
            continue
        dest = _destination(target, folders)
        if not dest:
            ok, message = False, f'"{target}" isn\'t one of your sort folders'
        else:
            ok, message = file_track(r.file, dest, settings)
        if ok:
            filed += 1
            print((red if "couldn't" in message else green)(f"  ✓ {r.file}  {message}"))
        else:
            problems += 1
            print(red(f"  ✗ {r.file} — {message}"))
            kept.append(replace(r, ok=False, problem=message))
    try:
        save_rows(settings, kept)
    except claude_cli.ClaudeError as e:
        print(red(f"Filed {filed}, but couldn't update the review sheet: {e}"))
        return 1
    waiting = len(kept) - problems
    print(f"\nFiled {filed}." + (f" {problems} need a look (see the ⚠ notes)." if problems else "") +
          (f" {waiting} waiting for review." if waiting else ""))
    return 0


def main(argv=None):
    try:
        mode, apply = parse_args(sys.argv[1:] if argv is None else argv, SETTINGS.sort_mode)
    except ValueError as e:
        print(red(f"Unknown word: {e}. Use: crate sort [genre|energy] [apply]"))
        return 1
    return apply_flow(SETTINGS) if apply else suggest_flow(mode, SETTINGS)


if __name__ == "__main__":
    sys.exit(main())
