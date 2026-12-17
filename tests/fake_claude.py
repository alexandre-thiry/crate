"""A stand-in `claude` command for tests: put_fake_claude(dir, monkeypatch, replies) installs it on PATH.

Each call records its arguments (and ANTHROPIC_API_KEY) as one JSON line in <dir>/calls.jsonl and prints the
next reply from <dir>/replies.json (a list): a dict is printed as JSON, a string is printed as-is.
"""

import json
import os
import stat
import sys

SCRIPT = r'''#!/usr/bin/env python3
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
import time
null = os.stat(os.devnull)
stdin = os.fstat(0)
with open(os.path.join(here, "calls.jsonl"), "a") as f:
    f.write(json.dumps({"args": sys.argv[1:], "api_key": os.environ.get("ANTHROPIC_API_KEY"), "cwd": os.getcwd(),
                        "stdin_is_null": (stdin.st_dev, stdin.st_ino) == (null.st_dev, null.st_ino)}) + "\n")
time.sleep(float(os.environ.get("FAKE_CLAUDE_SLEEP", "0")))
replies = json.load(open(os.path.join(here, "replies.json")))
n = sum(1 for _ in open(os.path.join(here, "calls.jsonl"))) - 1
reply = replies[min(n, len(replies) - 1)]
print(reply if isinstance(reply, str) else json.dumps(reply))
sys.exit(int(os.environ.get("FAKE_CLAUDE_EXIT", "0")))
'''


def put_fake_claude(directory, monkeypatch, replies):
    directory = str(directory)
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, "claude")
    with open(path, "w") as f:
        f.write(SCRIPT.replace("#!/usr/bin/env python3", "#!" + sys.executable, 1))
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
    with open(os.path.join(directory, "replies.json"), "w") as f:
        json.dump(replies, f)
    monkeypatch.setenv("PATH", directory + os.pathsep + os.environ.get("PATH", ""))
    return directory


def calls(directory):
    try:
        with open(os.path.join(str(directory), "calls.jsonl")) as f:
            return [json.loads(line) for line in f]
    except OSError:
        return []


def answer(structured, cost=0.01):
    """A successful `claude -p --output-format json --json-schema` reply."""
    return {"type": "result", "is_error": False, "result": json.dumps(structured),
            "structured_output": structured, "total_cost_usd": cost}
