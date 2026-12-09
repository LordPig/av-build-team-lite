#!/usr/bin/env python3
"""Turn a scope (Markdown or plain text) into a BOM CSV.

Mock mode (default) needs no API key and no network. It reads the equipment
schedule table in the scope (a Markdown table with Tag / Description / Make /
Model / Qty columns). When drawing notes are in the same folder, or passed with
--drawing, each schedule row's source_ref gains the sheet that shows that tag.
Owner-furnished devices named in the scope but missing from the schedule are
added with make and model TBD.

On sample-job/ that is 12 lines: the 11 schedule rows, plus the owner-furnished
video-call computer. docs_status stays "not requested" until docs_lookup.py.

Give this script the cleaned copy from tools/scrub.py, after a person has
approved it. This script does not redact client names, and it does not OCR a PDF.

Live mode (--live) sends the scope to an OpenAI-compatible chat API. It reads
LLM_API_KEY, and optionally LLM_API_BASE and LLM_MODEL, from the environment
only. If no key is set, or the request fails, it falls back to mock mode. The
key is never written to disk or printed.

EXAMPLE tooling for the demo. Review every BOM before using it.
"""
import argparse
import csv
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

BOM_COLUMNS = [
    "line", "tag", "category", "description", "make", "model", "quantity",
    "room", "provided_by", "source_ref", "docs_status", "notes",
]

CATEGORY_HINTS = [
    ("audio", ["microphone", "mic", "dsp", "amplifier", "speaker", "mixer"]),
    ("video", ["display", "camera", "switcher", "presentation", "projector", "monitor", "video"]),
    ("control", ["control", "touch panel", "processor"]),
    ("network", ["network", "poe", "switch"]),
]

QTY_WORDS = {
    "a": "1", "an": "1", "one": "1", "two": "2", "three": "3",
    "four": "4", "five": "5", "six": "6",
}

OFE_NOTE = "Not an AV-contractor item; listed so the signal flow is complete"

OFE_RE = re.compile(
    r"\b(One|Two|Three|Four|Five|Six|A|An|\d+)\s+"
    r"([^.\n(;]{3,120}?)\s*\(\s*owner furnished\s*\)",
    re.IGNORECASE,
)

SHEET_HEADING = re.compile(r"^##\s+([A-Z]+-[A-Z]+-\d+)\b", re.MULTILINE)
SECTION_HEADING = re.compile(r"^##\s+(\d+)\.\s+", re.MULTILINE)


def env_value(name):
    return (os.environ.get(name) or "").strip()


def guess_category(text):
    lowered = text.lower()
    for cat, words in CATEGORY_HINTS:
        for word in words:
            if re.search(r"\b" + re.escape(word) + r"\b", lowered):
                return cat
    return "TBD"


def split_row(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parse_markdown_tables(text):
    tables, current = [], []
    for line in text.splitlines():
        if line.strip().startswith("|"):
            current.append(split_row(line))
        else:
            if current:
                tables.append(current)
            current = []
    if current:
        tables.append(current)
    return tables


def is_separator(row):
    return all(re.fullmatch(r":?-{2,}:?", cell or "-") for cell in row)


def find_equipment_table(tables):
    for table in tables:
        header = [cell.lower() for cell in table[0]]
        if "tag" in header and "model" in header:
            rows = [row for row in table[1:] if not is_separator(row)]
            return header, rows
    return None, []


def room_from_scope(text):
    match = re.search(r"\*\*Rooms in scope:\*\*\s*([^\n(]+)", text)
    return match.group(1).strip() if match else "TBD"


def find_header_offset(text):
    offset = 0
    for line in text.splitlines(keepends=True):
        stripped = line.strip().lower()
        if stripped.startswith("|") and "tag" in stripped and "model" in stripped:
            return offset
        offset += len(line)
    return None


def section_number_at(text, pos):
    if pos is None:
        return None
    current = None
    for match in SECTION_HEADING.finditer(text):
        if match.start() <= pos:
            current = match.group(1)
        else:
            break
    return current


def first_device_tag(tag):
    match = re.match(r"^([A-Za-z]+-\d+)", (tag or "").strip())
    return match.group(1) if match else (tag or "").strip()


def parse_drawing_sheets(text):
    matches = list(SHEET_HEADING.finditer(text or ""))
    sheets = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sheets.append((match.group(1), text[match.start():end]))
    return sheets


def drawing_sheet_for(sheets, tag):
    token = first_device_tag(tag)
    if not token or token.upper() == "TBD":
        return None
    pattern = re.compile(r"\b" + re.escape(token) + r"\b")
    for sheet_id, body in sheets:
        for line in body.splitlines():
            if "->" in line:
                continue
            if pattern.search(line):
                return sheet_id
    for sheet_id, body in sheets:
        if pattern.search(body):
            return sheet_id
    return None


def normalize_phrase(text):
    return " ".join((text or "").lower().split())


def owner_furnished_items(text, existing):
    room = room_from_scope(text)
    seen = {normalize_phrase(row["description"]) for row in existing}
    items = []
    for match in OFE_RE.finditer(text):
        raw_desc = " ".join(match.group(2).split())
        if not raw_desc:
            continue
        description = raw_desc[0].upper() + raw_desc[1:]
        key = normalize_phrase(description)
        if key in seen or any(key in have or have in key for have in seen if have):
            continue
        qty_word = match.group(1).lower()
        section = section_number_at(text, match.start())
        items.append({
            "line": "",
            "tag": "TBD",
            "category": guess_category(description),
            "description": description,
            "make": "TBD",
            "model": "TBD",
            "quantity": QTY_WORDS.get(qty_word, qty_word),
            "room": room,
            "provided_by": "Owner furnished",
            "source_ref": f"scope section {section}" if section else "scope",
            "docs_status": "not requested",
            "notes": OFE_NOTE,
        })
        seen.add(key)
    return items


def mock_extract(text, source_name, drawing_text=None):
    header, rows = find_equipment_table(parse_markdown_tables(text))
    if not header:
        return []
    idx = {name: header.index(name) for name in header}
    room = room_from_scope(text)
    sheets = parse_drawing_sheets(drawing_text or "")
    section = section_number_at(text, find_header_offset(text))
    out = []
    for row in rows:
        def cell(name, row=row):
            index = idx.get(name)
            if index is None or index >= len(row) or not row[index].strip():
                return "TBD"
            return row[index].strip()

        tag = cell("tag")
        description = cell("description")
        row_id = first_device_tag(tag)
        if section:
            source_ref = f"scope section {section} table row {row_id}"
        else:
            source_ref = f"{source_name} equipment schedule row {row_id}"
        sheet = drawing_sheet_for(sheets, tag)
        if sheet:
            source_ref = f"{source_ref}; drawing {sheet}"
        provided = "Owner furnished" if "owner furnished" in description.lower() else "Contractor"
        out.append({
            "line": "",
            "tag": tag,
            "category": guess_category(description),
            "description": description,
            "make": cell("make"),
            "model": cell("model"),
            "quantity": cell("qty") if "qty" in idx else cell("quantity"),
            "room": room,
            "provided_by": provided,
            "source_ref": source_ref,
            "docs_status": "not requested",
            "notes": "",
        })
    out.extend(owner_furnished_items(text, out))
    for number, item in enumerate(out, start=1):
        item["line"] = number
    return out


def rows_from_live_payload(parsed):
    items = parsed if isinstance(parsed, list) else parsed.get("items") or parsed.get("bom") or []
    out = []
    for number, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        row = {}
        for column in BOM_COLUMNS:
            value = item.get(column)
            row[column] = str(value).strip() if value not in (None, "") else "TBD"
        row["line"] = number
        row["docs_status"] = "not requested"
        if row["notes"] == "TBD":
            row["notes"] = ""
        out.append(row)
    return out


def live_extract(text, source_name, drawing_text=None):
    key = env_value("LLM_API_KEY")
    if not key:
        print("LLM_API_KEY is not set; using mock mode.", file=sys.stderr)
        return mock_extract(text, source_name, drawing_text), "mock"
    base = env_value("LLM_API_BASE") or "https://api.openai.com/v1"
    model = env_value("LLM_MODEL") or "gpt-4o-mini"
    prompt = (
        "Extract the AV equipment list (BOM) from this scope. Return JSON: a list of "
        "objects with keys tag, category (audio/video/control/network), description, "
        "make, model, quantity, room, provided_by, source_ref (section where found), notes. "
        "Use TBD for anything not stated. Never guess a model. "
        "Include owner-furnished devices named in the scope but missing from the "
        "equipment schedule, with make and model TBD.\n\n" + text
    )
    if drawing_text:
        prompt += (
            "\n\nDrawing notes follow. When a tag is on a sheet, append "
            "'; drawing <sheet id>' to source_ref.\n\n" + drawing_text
        )
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {"type": "json_object"},
    }).encode()
    req = urllib.request.Request(
        base.rstrip("/") + "/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.load(resp)
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
    except (urllib.error.URLError, OSError, KeyError, TypeError, json.JSONDecodeError, ValueError) as exc:
        code = getattr(exc, "code", None)
        if code:
            print(f"LLM request failed ({code}). Using mock mode.", file=sys.stderr)
        else:
            print("LLM request failed. Using mock mode.", file=sys.stderr)
        return mock_extract(text, source_name, drawing_text), "mock"
    return rows_from_live_payload(parsed), "live"


def discover_inputs(scope_arg, drawing_arg, no_drawing):
    path = Path(scope_arg)
    if path.is_dir():
        scopes = sorted(path.glob("scope*.md"))
        if not scopes:
            print(f"No scope*.md file in {path}.", file=sys.stderr)
            sys.exit(2)
        scope_path = scopes[0]
        if no_drawing:
            return scope_path, None
        if drawing_arg:
            return scope_path, Path(drawing_arg)
        drawings = sorted(path.glob("drawing-notes*.md"))
        return scope_path, (drawings[0] if drawings else None)
    if not path.is_file():
        print(f"Scope not found: {path}", file=sys.stderr)
        sys.exit(2)
    if no_drawing:
        return path, None
    if drawing_arg:
        return path, Path(drawing_arg)
    drawings = sorted(path.parent.glob("drawing-notes*.md"))
    if len(drawings) == 1:
        return path, drawings[0]
    return path, None


def write_bom(path, rows):
    dest = Path(path)
    if dest.parent and str(dest.parent) not in ("", "."):
        dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=BOM_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        print(f"Could not read {path}: {exc.strerror or exc}", file=sys.stderr)
        sys.exit(2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", help="scope Markdown file, or a folder containing scope*.md")
    parser.add_argument("-o", "--output", default="bom.csv")
    parser.add_argument("--drawing", help="drawing-notes Markdown file")
    parser.add_argument("--no-drawing", action="store_true", help="do not read drawing notes")
    parser.add_argument("--live", action="store_true", help="use an LLM API (key from LLM_API_KEY)")
    args = parser.parse_args()

    scope_path, drawing_path = discover_inputs(args.scope, args.drawing, args.no_drawing)
    if drawing_path is not None and not drawing_path.is_file():
        print(f"Drawing notes not found: {drawing_path}", file=sys.stderr)
        sys.exit(2)
    text = read_text(scope_path)
    drawing_text = read_text(drawing_path) if drawing_path else None
    source_name = scope_path.name
    if args.live:
        rows, mode = live_extract(text, source_name, drawing_text)
    else:
        rows, mode = mock_extract(text, source_name, drawing_text), "mock"
    if not rows:
        print("No equipment schedule table found in the scope.", file=sys.stderr)
        sys.exit(2)
    write_bom(args.output, rows)
    print(f"Wrote {len(rows)} BOM lines to {args.output} ({mode} mode)")


if __name__ == "__main__":
    main()
