"""Mock-mode checks for the sample job. No API key and no network."""
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import docs_lookup  # noqa: E402
import scope_to_bom  # noqa: E402


def demo_env():
    env = os.environ.copy()
    for name in ("LLM_API_KEY", "LLM_API_BASE", "LLM_MODEL"):
        env.pop(name, None)
    return env


def load_csv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def run_tool(script, args):
    return subprocess.run(
        [sys.executable, str(TOOLS / script), *args],
        cwd=ROOT,
        env=demo_env(),
        capture_output=True,
        text=True,
        check=False,
    )


TINY_SCOPE = """**Rooms in scope:** Test Room
## 1. Video
- One spare monitor (owner furnished) sits on the shelf.

## 2. Equipment schedule
| Tag | Description | Make | Model | Qty |
|---|---|---|---|---|
| DISP-01 | Flat display | Example Display Co. | ED-1 | 1 |
| SW-01 | 4x2 presentation switcher | Example Video Co. | EV-1 | 1 |
| BRK-01 | Widget bracket | Example Co. | EX-1 | 1 |
"""

TINY_DRAWING = """## EX-AV-01 Plan
- DISP-01 on the wall.
## EX-AV-02 Flow
- CAM-01 above the display is not on this sheet's device list.
- SW-01 in the rack.
- WP-01 -> SW-01 input 3
"""


class SampleJobTests(unittest.TestCase):
    def test_directory_input_matches_expected_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            bom = Path(tmp) / "bom.csv"
            manifest = Path(tmp) / "docs-manifest.csv"
            bom_out = Path(tmp) / "bom-with-docs.csv"
            intake = run_tool("scope_to_bom.py", ["sample-job", "-o", str(bom)])
            self.assertEqual(intake.returncode, 0, intake.stderr)
            self.assertIn("12 BOM lines", intake.stdout)
            self.assertIn("mock mode", intake.stdout)
            self.assertNotIn("LLM_API_KEY", intake.stdout + intake.stderr)

            produced = load_csv(bom)
            expected = load_csv(ROOT / "sample-job" / "expected-bom.csv")
            self.assertEqual(len(produced), 12)
            self.assertTrue(all(row["docs_status"] == "not requested" for row in produced))
            for got, want in zip(produced, expected):
                got_rest = {k: v for k, v in got.items() if k != "docs_status"}
                want_rest = {k: v for k, v in want.items() if k != "docs_status"}
                self.assertEqual(got_rest, want_rest)

            lookup = run_tool("docs_lookup.py", [
                str(bom),
                "--index", "sample-oem-library/index.csv",
                "--manifest", str(manifest),
                "--bom-out", str(bom_out),
            ])
            self.assertEqual(lookup.returncode, 0, lookup.stderr)
            self.assertIn("8 found, 3 missing", lookup.stdout)
            self.assertEqual(load_csv(bom_out), expected)
            self.assertEqual(
                load_csv(manifest),
                load_csv(ROOT / "sample-job" / "expected-docs-manifest.csv"),
            )
            self.assertEqual(
                Path(bom_out).read_text(encoding="utf-8"),
                (ROOT / "sample-job" / "expected-bom.csv").read_text(encoding="utf-8"),
            )
            self.assertEqual(
                Path(manifest).read_text(encoding="utf-8"),
                (ROOT / "sample-job" / "expected-docs-manifest.csv").read_text(encoding="utf-8"),
            )

    def test_scope_file_autodetects_sibling_drawing_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            bom = Path(tmp) / "bom.csv"
            proc = run_tool(
                "scope_to_bom.py",
                ["sample-job/scope-sample-conference-room.md", "-o", str(bom)],
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            rows = load_csv(bom)
            self.assertEqual(rows[0]["source_ref"], "scope section 8 table row DISP-01; drawing EX-AV-01")
            self.assertEqual(rows[2]["source_ref"], "scope section 8 table row SW-01; drawing EX-AV-02")
            self.assertEqual(rows[-1]["description"], "Video-call computer")
            self.assertEqual(rows[-1]["make"], "TBD")
            self.assertEqual(rows[-1]["model"], "TBD")

    def test_no_drawing_keeps_owner_furnished_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            bom = Path(tmp) / "bom.csv"
            proc = run_tool("scope_to_bom.py", [
                "sample-job/scope-sample-conference-room.md",
                "--no-drawing",
                "-o", str(bom),
            ])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            rows = load_csv(bom)
            self.assertEqual(len(rows), 12)
            self.assertNotIn("drawing", rows[0]["source_ref"])
            self.assertEqual(rows[-1]["provided_by"], "Owner furnished")
            self.assertEqual(rows[-1]["source_ref"], "scope section 2")

    def test_missing_table_exits(self):
        with tempfile.TemporaryDirectory() as tmp:
            scope = Path(tmp) / "scope-empty.md"
            scope.write_text("# Nothing here\n", encoding="utf-8")
            proc = run_tool("scope_to_bom.py", [str(scope), "-o", str(Path(tmp) / "bom.csv")])
            self.assertEqual(proc.returncode, 2)
            self.assertIn("No equipment schedule", proc.stderr)

    def test_mock_ignores_api_key_in_the_environment(self):
        env = demo_env()
        env["LLM_API_KEY"] = "unit-test-key"
        with tempfile.TemporaryDirectory() as tmp:
            bom = Path(tmp) / "bom.csv"
            proc = subprocess.run(
                [sys.executable, str(TOOLS / "scope_to_bom.py"), "sample-job", "-o", str(bom)],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("mock mode", proc.stdout)
            blob = proc.stdout + proc.stderr + bom.read_text(encoding="utf-8")
            self.assertNotIn("unit-test-key", blob)

    def test_lookup_on_expected_bom_is_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "docs-manifest.csv"
            bom_out = Path(tmp) / "bom-with-docs.csv"
            proc = run_tool("docs_lookup.py", [
                "sample-job/expected-bom.csv",
                "--index", "sample-oem-library/index.csv",
                "--manifest", str(manifest),
                "--bom-out", str(bom_out),
            ])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                bom_out.read_text(encoding="utf-8"),
                (ROOT / "sample-job" / "expected-bom.csv").read_text(encoding="utf-8"),
            )
            self.assertEqual(
                manifest.read_text(encoding="utf-8"),
                (ROOT / "sample-job" / "expected-docs-manifest.csv").read_text(encoding="utf-8"),
            )


class ParserTests(unittest.TestCase):
    def test_sheet_preference_category_and_owner_furnished(self):
        rows = scope_to_bom.mock_extract(TINY_SCOPE, "scope.md", TINY_DRAWING)
        by_tag = {row["tag"]: row for row in rows}
        self.assertEqual(by_tag["DISP-01"]["source_ref"], "scope section 2 table row DISP-01; drawing EX-AV-01")
        self.assertEqual(by_tag["DISP-01"]["category"], "video")
        self.assertEqual(by_tag["SW-01"]["source_ref"], "scope section 2 table row SW-01; drawing EX-AV-02")
        self.assertEqual(by_tag["BRK-01"]["category"], "TBD")
        self.assertEqual(by_tag["BRK-01"]["provided_by"], "Contractor")
        ofe = rows[-1]
        self.assertEqual(ofe["description"], "Spare monitor")
        self.assertEqual(ofe["tag"], "TBD")
        self.assertEqual(ofe["make"], "TBD")
        self.assertEqual(ofe["model"], "TBD")
        self.assertEqual(ofe["quantity"], "1")
        self.assertEqual(ofe["room"], "Test Room")
        self.assertEqual(ofe["provided_by"], "Owner furnished")
        self.assertEqual(ofe["source_ref"], "scope section 1")
        self.assertEqual(ofe["category"], "video")
        self.assertEqual(ofe["notes"], scope_to_bom.OFE_NOTE)

    def test_arrow_only_tag_uses_the_signal_sheet(self):
        drawing = "## EX-AV-09 Riser\n- WP-09 -> SW-01 input 3\n"
        scope = """**Rooms in scope:** Test Room
## 4. Schedule
| Tag | Description | Make | Model | Qty |
| WP-09 | Wireless presentation receiver | Example Video Co. | EV-CAST9 | 1 |
"""
        rows = scope_to_bom.mock_extract(scope, "scope.md", drawing)
        self.assertEqual(rows[0]["source_ref"], "scope section 4 table row WP-09; drawing EX-AV-09")
        self.assertEqual(rows[0]["category"], "video")


class LiveModeTests(unittest.TestCase):
    def test_missing_key_falls_back_to_mock(self):
        with tempfile.TemporaryDirectory() as tmp:
            scope = Path(tmp) / "scope.md"
            scope.write_text(TINY_SCOPE, encoding="utf-8")
            bom = Path(tmp) / "bom.csv"
            proc = run_tool("scope_to_bom.py", [str(scope), "--live", "--no-drawing", "-o", str(bom)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("LLM_API_KEY is not set", proc.stderr)
            self.assertIn("mock mode", proc.stdout)
            self.assertEqual(len(load_csv(bom)), 4)

    def test_live_request_reads_env_and_does_not_print_the_key(self):
        key = "unit-test-key"
        payload = {"items": [{
            "tag": "DSP-01",
            "category": "audio",
            "description": "DSP",
            "make": "Example Audio Co.",
            "model": "EA-DSP8",
            "quantity": "1",
            "room": "Test Room",
            "provided_by": "Contractor",
            "source_ref": "scope section 1",
            "notes": "",
        }]}
        body = json.dumps({"choices": [{"message": {"content": json.dumps(payload)}}]})

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        seen = {}

        def fake(req, timeout=120):
            seen["url"] = req.full_url
            seen["auth"] = req.get_header("Authorization")
            seen["data"] = req.data
            return Resp(body.encode())

        stderr = io.StringIO()
        with patch.dict(os.environ, {
            "LLM_API_KEY": key,
            "LLM_API_BASE": "https://llm.example.test/v1",
            "LLM_MODEL": "test-model",
        }):
            with patch("urllib.request.urlopen", fake):
                with patch("sys.stderr", stderr):
                    rows, mode = scope_to_bom.live_extract("scope text", "scope.md")
        self.assertEqual(mode, "live")
        self.assertEqual(rows[0]["model"], "EA-DSP8")
        self.assertEqual(rows[0]["docs_status"], "not requested")
        self.assertEqual(seen["url"], "https://llm.example.test/v1/chat/completions")
        self.assertEqual(seen["auth"], "Bearer " + key)
        sent = json.loads(seen["data"].decode())
        self.assertEqual(sent["model"], "test-model")
        self.assertNotIn(key, stderr.getvalue())
        self.assertNotIn(key, json.dumps(rows))

    def test_live_http_error_falls_back_without_printing_the_key(self):
        key = "unit-test-key"

        def boom(req, timeout=120):
            raise urllib.error.HTTPError(req.full_url, 401, "denied", {}, io.BytesIO(b"nope"))

        stderr = io.StringIO()
        with patch.dict(os.environ, {"LLM_API_KEY": key, "LLM_API_BASE": "", "LLM_MODEL": ""}):
            with patch("urllib.request.urlopen", boom):
                with patch("sys.stderr", stderr):
                    rows, mode = scope_to_bom.live_extract(TINY_SCOPE, "scope.md")
        self.assertEqual(mode, "mock")
        self.assertGreaterEqual(len(rows), 1)
        message = stderr.getvalue()
        self.assertIn("LLM request failed (401)", message)
        self.assertNotIn(key, message)
        self.assertNotIn(key, json.dumps(rows))

    def test_empty_base_and_model_use_defaults(self):
        seen = {}

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake(req, timeout=120):
            seen["url"] = req.full_url
            seen["data"] = json.loads(req.data.decode())
            payload = {"items": []}
            body = json.dumps({"choices": [{"message": {"content": json.dumps(payload)}}]})
            return Resp(body.encode())

        with patch.dict(os.environ, {"LLM_API_KEY": "unit-test-key", "LLM_API_BASE": "", "LLM_MODEL": "  "}):
            with patch("urllib.request.urlopen", fake):
                rows, mode = scope_to_bom.live_extract("scope", "scope.md")
        self.assertEqual(mode, "live")
        self.assertEqual(rows, [])
        self.assertEqual(seen["url"], "https://api.openai.com/v1/chat/completions")
        self.assertEqual(seen["data"]["model"], "gpt-4o-mini")


class DocsLookupTests(unittest.TestCase):
    def test_sibling_free_index_marks_unknown_models_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            bom = Path(tmp) / "bom.csv"
            index = Path(tmp) / "index.csv"
            manifest = Path(tmp) / "manifest.csv"
            bom_out = Path(tmp) / "bom-out.csv"
            bom.write_text(
                "line,tag,category,description,make,model,quantity,room,provided_by,source_ref,docs_status,notes\n"
                "1,A-1,audio,Mic,Example Audio Co.,EA-DSP8,1,Room,Contractor,scope,not requested,\n"
                "2,B-1,audio,Amp,Example Audio Co.,EA-AMP2,1,Room,Contractor,scope,not requested,\n",
                encoding="utf-8",
            )
            index.write_text(
                "make,model,document_type,title,file,pages,official_source\n"
                "Example Audio Co.,EA-DSP8,user manual,EA-DSP8 User Manual,example-audio-co/EA-DSP8/user-manual.md,12,example (demo)\n",
                encoding="utf-8",
            )
            proc = run_tool("docs_lookup.py", [
                str(bom), "--index", str(index),
                "--manifest", str(manifest), "--bom-out", str(bom_out),
            ])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            rows = load_csv(manifest)
            self.assertEqual(rows[0]["status"], "found")
            self.assertEqual(
                rows[0]["library_file"],
                "sample-oem-library/example-audio-co/EA-DSP8/user-manual.md",
            )
            self.assertEqual(rows[1]["status"], "missing")
            self.assertEqual(rows[1]["note"], "No official document in the library; request it")
            updated = load_csv(bom_out)
            self.assertEqual([row["docs_status"] for row in updated], ["found", "missing"])
            self.assertTrue(callable(docs_lookup.norm))


if __name__ == "__main__":
    unittest.main()
