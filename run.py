#!/usr/bin/env python3
"""
Crate — run.py
Runs the full pipeline in order (after offering a yt-dlp update if one is out):
  1. sync.py — download new tracks
  2. sort.py — suggest a folder for each new track (your sort mode from crate init; skipped when sorting is off)
Then review the suggestions and run: crate sort apply

Usage:
  venv/bin/python run.py
"""

import os
import subprocess
import sys

from core.config import SETTINGS
from update import prompt_ytdlp_update

PYTHON = sys.executable
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))


def run_step(label, script):
    print(f"\n{'='*60}")
    print(f"  {label}")
    print(f"{'='*60}\n")
    result = subprocess.run([PYTHON, os.path.join(PROJECT_DIR, script)])
    if result.returncode != 0:
        print(f"\nERROR: {script} failed. Stopping.")
        sys.exit(1)


def main():
    prompt_ytdlp_update()
    sorting = SETTINGS.sort_mode in ("genre", "energy")
    run_step(f"Step 1 / {2 if sorting else 1} — Syncing new tracks", "sync.py")
    if not sorting:
        print("\nDone. (Sorting is off: turn it on with crate init.)")
        return
    run_step(f"Step 2 / 2 — Suggesting {SETTINGS.sort_mode} folders", "sort.py")


if __name__ == "__main__":
    main()
