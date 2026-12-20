"""
Crate — sheet.py
The review list as a Google Sheet, read and written through Claude Code's Google connection (the small, cheap
model; Google Sheets tools only, plus Google Drive's create_file once to make the sheet).
Columns: File | Suggested | Sure | Why | My pick | OK (checkboxes).
"""

import json

from . import claude_cli
from .review import Row, parse_note

MODEL = "haiku"
SHEETS = "mcp__claude_ai_Google_Sheets"
CREATE_FILE = "mcp__claude_ai_Google_Drive__create_file"
TITLE = "crate — sort review"
HEADER = ["File", "Suggested", "Sure", "Why", "My pick", "OK"]
RANGE = "A2:F2000"
TICKED = ("true", "x", "✓", "✔", "yes", "y", "1")
TIMEOUT = 120  # seconds: reading or writing the sheet takes ~15s


def url(sheet_id):
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit"


def _run(prompt, schema, allowed, settings, label):
    return claude_cli.run(prompt, schema, model=MODEL, tools="ToolSearch", allowed=allowed, strict_mcp=False,
                          settings=settings, timeout=TIMEOUT, label=label)


def create(settings):
    """Make the review sheet in your Google Drive; returns its ID."""
    out = _run(
        f"Create a new Google Sheets spreadsheet named '{TITLE}' using the Google Drive create_file tool "
        "(mime type application/vnd.google-apps.spreadsheet). Then write the header row A1:F1 = "
        f"{', '.join(HEADER)} with the Google Sheets update_values tool. Then turn F2:F2000 into checkboxes with "
        "update_spreadsheet (a setDataValidation request with condition type BOOLEAN on the first sheet), and freeze "
        "the first row if you can. Reply with the spreadsheet id, its URL, and whether the checkboxes worked.",
        {"type": "object", "properties": {"id": {"type": "string"}, "url": {"type": "string"},
                                           "checkboxes": {"type": "boolean"}}, "required": ["id", "url", "checkboxes"]},
        [CREATE_FILE, SHEETS], settings, "Creating your Google Sheet")
    if not out.get("id"):
        raise claude_cli.ClaudeError("the Google Sheet couldn't be created")
    return out["id"]


def _row(cells):
    cells = [str(c).strip() for c in cells] + [""] * 6
    file, suggested, sure, why, pick, ok = cells[:6]
    _, why, problem = parse_note(why)
    return Row(file, suggested, sure, why, ok=ok.lower() in TICKED, problem=problem, pick=pick)


def read(settings):
    out = _run(
        f"Read the range {RANGE} of the first sheet of Google Sheets spreadsheet {settings.sheet_id} with get_values. "
        "Skip every row whose File (column A) is empty: unused rows only hold an unticked box. Reply with the other "
        f"rows, copying each cell's text exactly (columns: {', '.join(HEADER)}).",
        {"type": "object", "properties": {"rows": {"type": "array", "items": {"type": "array",
                                                                            "items": {"type": "string"}}}},
         "required": ["rows"]},
        [SHEETS], settings, "Reading your review sheet")
    rows = []
    for cells in out.get("rows", []):
        if not cells or not str(cells[0]).strip() or [str(c).strip() for c in cells[:2]] == HEADER[:2]:
            continue
        rows.append(_row(cells))
    return rows


def write(settings, rows):
    """Replace every row below the header with these."""
    values = [[r.file, r.target, r.sure, " · ".join(p for p in (r.why, f"⚠ {r.problem}" if r.problem else "") if p),
               r.pick, bool(r.ok)] for r in rows]
    out = _run(
        f"In the Google Sheets spreadsheet {settings.sheet_id} (first sheet): clear the range {RANGE} with "
        "batch_clear_values" + (", then write these rows starting at A2 with update_values, valueInputOption "
        "USER_ENTERED, exactly as given (JSON array of rows, one inner array per row): "
        f"{json.dumps(values, ensure_ascii=False)} ." if values else ".") +
        " Reply with the number of rows written.",
        {"type": "object", "properties": {"written": {"type": "integer"}}, "required": ["written"]},
        [SHEETS], settings, "Saving to your review sheet")
    if values and out.get("written") != len(values):
        raise claude_cli.ClaudeError(f"the sheet was only partly updated ({out.get('written')} of {len(values)} rows)")
