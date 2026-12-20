"""
Crate — claude_cli.py
Runs Claude Code in the background (`claude -p`) and returns its answer as structured JSON.

Claude only ever gets the tools a call needs: web search for genre suggestions, the Google Sheets connector for
the review sheet. It never gets file tools — moving files is crate's own Python (filing.py).
"""

import json
import os
import shutil
import subprocess
import tempfile
from contextlib import nullcontext

from .config import PROJECT_DIR, SETTINGS
from .spinner import spinner

INSTALL_HINT = "install it from https://code.claude.com, or turn genre sorting off with crate init"
TIMEOUT = 900  # seconds per call (web lookups for 20 tracks can take several minutes)
spent = 0.0    # usage of this run in dollars, as Claude Code reports it


class ClaudeError(Exception):
    pass


def available():
    return shutil.which("claude") is not None


def _duration(seconds):
    return f"{seconds // 60} minutes" if seconds >= 60 else f"{seconds} seconds"


def run(prompt, schema, *, model, tools, allowed=(), strict_mcp=True, settings=None, timeout=TIMEOUT, label=None):
    """One `claude -p` call. Returns the answer matching `schema` (a dict), or raises ClaudeError.
    strict_mcp: load no connectors (web-only calls stay small and cheap). label: shown with a spinner and timer."""
    global spent
    if not available():
        raise ClaudeError(f"Claude Code isn't installed: {INSTALL_HINT}")
    settings = settings or SETTINGS
    cmd = ["claude", "-p", prompt, "--output-format", "json", "--json-schema", json.dumps(schema),
           "--model", model, "--tools", tools]
    if allowed:
        cmd += ["--allowedTools", *allowed]
    if strict_mcp:
        cmd.append("--strict-mcp-config")
    env = dict(os.environ)
    if settings.anthropic_api_key:
        env["ANTHROPIC_API_KEY"] = settings.anthropic_api_key
    try:
        # run outside the project folder so the project's own notes for Claude aren't loaded into every call;
        # no input (otherwise Claude Code waits 3s for some)
        with spinner(label) if label else nullcontext():
            proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=timeout,
                                  stdin=subprocess.DEVNULL, cwd=tempfile.gettempdir())
    except subprocess.TimeoutExpired:
        raise ClaudeError(f"{label or 'Claude Code'} took too long (over {_duration(timeout)})")
    except OSError as e:
        raise ClaudeError(f"Claude Code couldn't start: {e}")
    try:
        data = json.loads(proc.stdout)
        if not isinstance(data, dict):
            raise ValueError
    except ValueError:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise ClaudeError("Claude Code failed" + (f": {detail[-1]}" if detail else ""))
    spent += float(data.get("total_cost_usd") or 0)
    if data.get("is_error") or proc.returncode != 0:
        raise ClaudeError(f"Claude Code: {data.get('result') or 'it reported an error'}")
    answer = data.get("structured_output")
    if not isinstance(answer, dict):
        raise ClaudeError("Claude Code didn't give the expected answer")
    return answer
