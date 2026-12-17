import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from help import HELP

README = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md")).read()


def test_help_and_readme_cover_every_command():
    for command in ("crate init", "crate sync", "crate grab", "crate sort", "crate sort apply", "crate sort energy",
                    "crate fixname", "crate rename", "crate run", "crate update", "crate help"):
        assert command in HELP, command
        assert command in README, command


def test_docs_no_longer_describe_the_old_energy_folders():
    for old in ("house/peak", "sort_overrides.txt", "~/Desktop/Music/house/"):
        assert old not in HELP and old not in README


def test_readme_setup_is_clone_then_init():
    assert "python3 init.py" in README and "MIT" in README and "allowed to download" in README
