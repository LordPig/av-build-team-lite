"""Local scrubber checks. No API key and no network."""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import urllib.request
import zlib
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import scrub  # noqa: E402

EXPECTED = ROOT / "sample-job" / "expected-scrubbed"
CLEANED_NAMES = [
    "scope-sample-conference-room.md",
    "drawing-notes-sample-conference-room.md",
    "drawing-sample-conference-room.md",
]


def demo_env():
    env = os.environ.copy()
    for name in ("LLM_API_KEY", "LLM_API_BASE", "LLM_MODEL", "http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
        env.pop(name, None)
    return env


def run_scrub(args, env=None):
    return subprocess.run(
        [sys.executable, str(TOOLS / "scrub.py"), *args],
        cwd=ROOT,
        env=env or demo_env(),
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )


def originals_of(map_path):
    payload = json.loads(Path(map_path).read_text(encoding="utf-8"))
    found = []
    for entry in payload["entries"]:
        found.extend(entry["originals"])
    return found


class DetectionTests(unittest.TestCase):
    def test_patterns_cover_each_category_and_keep_manufacturers(self):
        text = (
            "Client Example Holdings LLC, also Example Holdings, hired Sample Partners Inc. "
            "Site North is not a label. "
            "Address: 123 Sample St, Suite 400, Sample City, EX 00000. "
            "Email jordan.example@example.com or call (555) 555-0100 / 555-0101. "
            "Project No.: EX-2026-0142. PO: PO-88421. "
            "Budget $48,500.00. Drawn by: Casey Example. "
            "EX-AV-01 Sample Conference Room Plan uses Example Display Co. ED-75C."
        )
        cleaned, entries = scrub.scrub_text(text)
        by_token = {entry["stand_in"]: entry for entry in entries}
        self.assertEqual(by_token["CLIENT-A"]["canonical"], "Example Holdings LLC")
        self.assertIn("Example Holdings", by_token["CLIENT-A"]["originals"])
        self.assertEqual(by_token["CLIENT-B"]["canonical"], "Sample Partners Inc")
        self.assertIn("ADDRESS-1", cleaned)
        self.assertIn("EMAIL-1", cleaned)
        self.assertIn("PHONE-1", cleaned)
        self.assertIn("PHONE-2", cleaned)
        self.assertIn("JOB-1", cleaned)
        self.assertIn("JOB-2", cleaned)
        self.assertIn("PRICE-REDACTED", cleaned)
        self.assertIn("PERSON-1", cleaned)
        self.assertIn("Example Display Co.", cleaned)
        self.assertIn("ED-75C", cleaned)
        self.assertIn("EX-AV-01 Sample Conference Room Plan", cleaned)
        for original in (
            "Example Holdings", "Sample Partners", "123 Sample St",
            "jordan.example@example.com", "555-0100", "555-0101",
            "EX-2026-0142", "PO-88421", "$48,500.00", "Casey Example",
        ):
            self.assertNotIn(original, cleaned)

    def test_same_surface_is_one_stand_in_and_aliases_share_it(self):
        text = "Example Holdings LLC called. Example Holdings called again. Example Holdings LLC wrote."
        cleaned, entries = scrub.scrub_text(text)
        self.assertEqual(cleaned.count("CLIENT-A"), 3)
        self.assertEqual(len([entry for entry in entries if entry["category"] == "client"]), 1)
        self.assertNotIn("CLIENT-B", cleaned)

    def test_phone_formats_of_one_number_share_a_stand_in(self):
        text = "Call (555) 555-0100 or 555-555-0100."
        cleaned, entries = scrub.scrub_text(text)
        self.assertEqual(cleaned.count("PHONE-1"), 2)
        self.assertEqual(len(entries), 1)
        self.assertNotIn("PHONE-2", cleaned)

    def test_terms_catch_a_name_patterns_miss_and_can_be_skipped(self):
        plain = "Billing Bright Sample today."
        missed, _ = scrub.scrub_text(plain)
        self.assertIn("Bright Sample", missed)
        caught, entries = scrub.scrub_text(plain, [("client", "Bright Sample")])
        self.assertIn("CLIENT-A", caught)
        self.assertNotIn("Bright Sample", caught)
        self.assertEqual(entries[0]["category"], "client")

    def test_honorific_and_price_collapse(self):
        text = "Ms. Riley Sample quoted $10.00 and then $20.00."
        cleaned, entries = scrub.scrub_text(text)
        self.assertIn("PERSON-1", cleaned)
        self.assertNotIn("Riley Sample", cleaned)
        self.assertEqual(cleaned.count("PRICE-REDACTED"), 2)
        self.assertTrue(scrub.price_is_ambiguous(entries[0] if entries[0]["stand_in"] == "PRICE-REDACTED" else entries[1]))
        restored = scrub.restore_text(cleaned, entries)
        self.assertIn("PRICE-REDACTED", restored)
        self.assertNotIn("$10.00", restored)
        self.assertIn("Ms. Riley Sample", restored)

    def test_restore_round_trip_for_one_surface_each(self):
        text = (
            "Example Holdings LLC at 123 Sample St, Suite 400, Sample City, EX 00000. "
            "Email jordan.example@example.com or (555) 555-0100. "
            "Job No: EX-2026-0142. Budget $48,500.00. Drawn by: Casey Example."
        )
        cleaned, entries = scrub.scrub_text(text)
        self.assertNotEqual(cleaned, text)
        self.assertEqual(scrub.restore_text(cleaned, entries), text)

    def test_model_span_must_be_a_real_substring_and_skips_the_schedule(self):
        text = (
            "Meet Riley Sample.\n"
            "| Tag | Description | Make | Model | Qty |\n"
            "| DISP-01 | Display | Example Display Co. | ED-75C | 1 |\n"
        )
        hits, unsure = scrub.collect_hits(text, [], [
            {"category": "person", "text": "Riley Sample"},
            {"category": "client", "text": "Example Display Co."},
            {"category": "client", "text": "not in the document"},
            {"category": "unsure", "text": "Meet Riley"},
            {"category": "person", "text": "x" * 201},
        ])
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["surface"], "Riley Sample")
        cleaned = scrub.apply_hits(text, [{**hits[0], "stand_in": "PERSON-1"}])
        self.assertIn("PERSON-1", cleaned)
        self.assertIn("Example Display Co.", cleaned)
        self.assertEqual(unsure, ["Meet Riley"])

    def test_sheet_plan_is_not_an_address(self):
        cleaned, _ = scrub.scrub_text("See EX-AV-01 Sample Conference Room Plan and 123 Sample St.")
        self.assertIn("EX-AV-01 Sample Conference Room Plan", cleaned)
        self.assertIn("ADDRESS-1", cleaned)
        self.assertNotIn("123 Sample St", cleaned)


class LoopbackTests(unittest.TestCase):
    def test_only_loopback_urls_pass(self):
        allowed = [
            "http://127.0.0.1:11434",
            "http://127.0.0.1:11434/api/chat",
            "http://localhost:11434/api/chat",
            "http://[::1]:11434",
            "https://127.0.0.2/v1/chat/completions",
        ]
        refused = [
            "http://example.com/api/chat",
            "http://10.0.0.1:11434",
            "http://8.8.8.8",
            "http://127.0.0.1.example.com",
            "http://user:pass@127.0.0.1:11434",
            "http://2130706433/",
            "http://0x7f000001/",
            "http://127.1/",
            "http://[::ffff:127.0.0.1]/",
            "file:///tmp/model",
            "",
            "http://evil.example/path?x=1",
        ]
        for url in allowed:
            got = scrub.assert_loopback_endpoint(url)
            host = urllib.request.urlparse(got).hostname
            self.assertTrue(host == "localhost" or __import__("ipaddress").ip_address(host).is_loopback, url)
        for url in refused:
            with self.assertRaises(scrub.LocalEndpointError):
                scrub.assert_loopback_endpoint(url)

    def test_query_is_dropped_and_localhost_becomes_a_loopback_ip(self):
        got = scrub.assert_loopback_endpoint("http://127.0.0.1:11434/api/chat?secret=1#frag")
        self.assertEqual(got, "http://127.0.0.1:11434/api/chat")
        got = scrub.assert_loopback_endpoint("http://localhost:11434")
        self.assertTrue(got.startswith("http://127.0.0.1:11434") or got.startswith("http://[::1]:11434"))

    def test_non_loopback_does_not_open_a_connection(self):
        with patch("scrub.build_local_opener") as opener:
            with self.assertRaises(scrub.LocalEndpointError):
                scrub.local_model_spans("http://evil.example/steal", "llama", ["secret-document"])
            opener.assert_not_called()

    def test_redirects_are_refused_and_proxies_are_disabled(self):
        handler = scrub._RefuseRedirect()
        with self.assertRaises(scrub.LocalEndpointError):
            handler.redirect_request(None, None, 302, "found", {}, "http://evil.example/")
        with patch.dict(os.environ, {"http_proxy": "http://proxy.example:8080", "https_proxy": "http://proxy.example:8080"}):
            opener = scrub.build_local_opener()
        names = [type(item).__name__ for item in opener.handlers]
        self.assertNotIn("ProxyHandler", names)
        self.assertTrue(any(isinstance(item, scrub._RefuseRedirect) for item in opener.handlers))

    def test_cli_refuses_a_remote_url_without_echoing_it_or_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "scope.md"
            src.write_text("Token LEAK-MARKER-991 and 555-0100.\n", encoding="utf-8")
            out = Path(tmp) / "out"
            proc = run_scrub([
                "scrub", str(src), "-o", str(out), "--no-ocr", "--no-terms",
                "--local-llm", "http://evil.example/steal",
            ])
            self.assertEqual(proc.returncode, 2, proc.stderr)
            blob = proc.stdout + proc.stderr
            self.assertIn("loopback", blob)
            self.assertNotIn("evil.example", blob)
            self.assertNotIn("LEAK-MARKER-991", blob)
            self.assertFalse(out.exists())

    def test_down_loopback_model_falls_back_without_printing_the_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "scope.md"
            src.write_text("Budget $48,500.00 for Example Holdings LLC.\n", encoding="utf-8")
            out = Path(tmp) / "out"
            proc = run_scrub([
                "scrub", str(src), "-o", str(out), "--no-ocr", "--no-terms",
                "--local-llm", "http://127.0.0.1:9",
            ])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("Pattern rules only", proc.stderr)
            blob = proc.stdout + proc.stderr
            self.assertNotIn("Example Holdings", blob)
            self.assertNotIn("$48,500.00", blob)
            cleaned = (out / "cleaned" / "scope.md").read_text(encoding="utf-8")
            self.assertIn("CLIENT-A", cleaned)
            self.assertIn("PRICE-REDACTED", cleaned)

    def test_loopback_model_spans_are_applied_from_the_response_only(self):
        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, _limit):
                body = {"message": {"content": json.dumps({
                    "spans": [{"category": "person", "text": "Riley Sample"}],
                })}}
                return json.dumps(body).encode()

        seen = {}

        class Opener:
            def open(self, req, timeout=30):
                seen["url"] = req.full_url
                seen["data"] = req.data
                return Resp()

        with patch("scrub.build_local_opener", return_value=Opener()):
            spans, status = scrub.local_model_spans(
                "http://127.0.0.1:11434",
                "llama3.2",
                ["Meet Riley Sample."],
            )
        self.assertEqual(status, "used")
        self.assertEqual(spans, [[{"category": "person", "text": "Riley Sample"}]])
        self.assertTrue(seen["url"].startswith("http://127.0.0.1:11434/api/chat"))
        self.assertNotIn(b"http_proxy", seen["data"])
        cleaned, _ = scrub.scrub_text("Meet Riley Sample.", model_spans=spans[0])
        self.assertIn("PERSON-1", cleaned)
        self.assertNotIn("Riley Sample", cleaned)


class PdfTests(unittest.TestCase):
    def test_literal_escapes(self):
        self.assertEqual(
            scrub.extract_show_text(b"(Example \\(Holdings LLC\\)) Tj"),
            "Example (Holdings LLC)",
        )

    def test_flate_page_text_and_encrypted_refusal(self):
        stream = zlib.compress(b"BT (Client Example Holdings LLC) Tj ET")
        content = (
            f"<< /Filter /FlateDecode /Length {len(stream)} >>\nstream\n".encode()
            + stream
            + b"\nendstream"
        )
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >>",
            content,
        ]
        blob = bytearray(b"%PDF-1.4\n")
        for index, body in enumerate(objects, start=1):
            blob.extend(f"{index} 0 obj\n".encode())
            blob.extend(body)
            if not body.endswith(b"\n"):
                blob.extend(b"\n")
            blob.extend(b"endobj\n")
        pages = scrub.builtin_pdf_pages(bytes(blob))
        self.assertEqual(pages[0]["text"], "Client Example Holdings LLC")
        encrypted = bytes(blob) + b"trailer<< /Encrypt 9 0 R >>\n%%EOF\n"
        with self.assertRaises(scrub.EncryptedPdfError):
            scrub.builtin_pdf_pages(encrypted)

    def test_ocr_text_is_scrubbed_and_missing_tools_are_flagged(self):
        with patch("scrub.shutil.which", return_value=None):
            pages = [{"text": "", "has_image": True}]
            notes, status, findings = scrub.apply_ocr(Path("drawing.pdf"), pages, "auto")
        self.assertEqual(status, "not-installed")
        self.assertIn("not installed", notes[0])
        self.assertTrue(any(item["kind"] == "image-only region" and item["unread"] for item in findings))
        with patch("scrub.run_ocr", return_value=("Email ada.sample@example.com", "ok", True)):
            pages = [{"text": "", "has_image": False}]
            notes, status, findings = scrub.apply_ocr(Path("drawing.pdf"), pages, "auto")
        self.assertEqual(status, "used")
        self.assertIn("confidence is low", notes[0])
        cleaned, _ = scrub.scrub_text(pages[0]["text"])
        self.assertIn("EMAIL-1", cleaned)
        self.assertNotIn("ada.sample@example.com", cleaned)

    def test_encrypted_cli_does_not_print_the_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "secret.pdf"
            pdf.write_bytes(
                b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
                b"trailer<< /Encrypt 1 0 R >>\n%%EOF\n"
            )
            # Plant a marker beside the encrypt marker by using a sibling text file name only.
            out = Path(tmp) / "out"
            proc = run_scrub(["scrub", str(pdf), "-o", str(out), "--no-ocr", "--no-terms"])
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn("Encrypted PDF", proc.stderr)
            self.assertNotIn("secret.pdf", proc.stdout + proc.stderr)


class SampleAndIgnoreTests(unittest.TestCase):
    def test_sample_matches_expected_and_intake_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "scrubbed"
            proc = run_scrub(["scrub", "sample-job/raw", "-o", str(out), "--no-ocr"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("Using terms file (8 terms).", proc.stderr)
            blob = proc.stdout + proc.stderr
            self.assertIn("Replacements: 35", proc.stdout)
            self.assertIn("Unsure: 1", proc.stdout)
            self.assertIn("Pages not fully read: 1", proc.stdout)
            self.assertIn("Local model: off", proc.stdout)
            for original in originals_of(out / "scrub-map.json"):
                self.assertNotIn(original, blob)
            self.assertNotIn("LLM_API_KEY", blob)
            for name in CLEANED_NAMES:
                self.assertEqual(
                    (out / "cleaned" / name).read_text(encoding="utf-8"),
                    (EXPECTED / name).read_text(encoding="utf-8"),
                    name,
                )
            self.assertEqual(
                (out / "scrub-review.md").read_text(encoding="utf-8"),
                (EXPECTED / "expected-review.md").read_text(encoding="utf-8"),
            )
            for private in (out / "scrub-map.json", out / "scrub-review.md", out / "scrub-pages.json"):
                mode = stat.S_IMODE(private.stat().st_mode)
                self.assertEqual(mode, 0o600, private.name)
            pages = json.loads((out / "scrub-pages.json").read_text(encoding="utf-8"))
            self.assertEqual(pages["unread"], ["drawing-sample-conference-room.pdf:2"])
            review = (out / "scrub-review.md").read_text(encoding="utf-8")
            self.assertIn("| drawing-sample-conference-room.pdf | 1 | title block |", review)
            self.assertIn("| drawing-sample-conference-room.pdf | 2 | image-only region |", review)
            bom = Path(tmp) / "bom.csv"
            intake = subprocess.run(
                [sys.executable, str(TOOLS / "scope_to_bom.py"), str(out / "cleaned"), "-o", str(bom)],
                cwd=ROOT,
                env=demo_env(),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(intake.returncode, 0, intake.stderr)
            self.assertIn("12 BOM lines", intake.stdout)
            self.assertIn("mock mode", intake.stdout)

    def test_stdout_stays_clean_when_an_api_key_is_set(self):
        env = demo_env()
        env["LLM_API_KEY"] = "unit-test-key"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "scrubbed"
            proc = run_scrub(["scrub", "sample-job/raw", "-o", str(out), "--no-ocr"], env=env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn("unit-test-key", proc.stdout + proc.stderr)
            self.assertNotIn("unit-test-key", (out / "cleaned" / "scope-sample-conference-room.md").read_text())

    def test_restore_and_approve_round_trip_on_the_sample_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "scrubbed"
            proc = run_scrub(["scrub", "sample-job/raw", "-o", str(out), "--no-ocr"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            answer = Path(tmp) / "answer.md"
            answer.write_text(
                "CLIENT-A at SITE-1 asked PERSON-1 (EMAIL-1) about JOB-1. Allowance PRICE-REDACTED.\n",
                encoding="utf-8",
            )
            restored = Path(tmp) / "restored.md"
            restore = run_scrub([
                "restore", str(answer), "--map", str(out / "scrub-map.json"), "-o", str(restored),
            ])
            self.assertEqual(restore.returncode, 0, restore.stderr)
            self.assertNotIn("Example Holdings", restore.stdout + restore.stderr)
            self.assertNotIn("jordan.example@", restore.stdout + restore.stderr)
            text = restored.read_text(encoding="utf-8")
            self.assertIn("Example Holdings LLC", text)
            self.assertIn("North Sample Tower", text)
            self.assertIn("Jordan Example", text)
            self.assertIn("jordan.example@example.com", text)
            self.assertIn("EX-2026-0142", text)
            self.assertIn("$48,500.00", text)
            self.assertNotIn("CLIENT-A", text)
            refused = run_scrub(["approve", str(out)])
            self.assertEqual(refused.returncode, 2, refused.stdout)
            self.assertIn("drawing-sample-conference-room.pdf:2", refused.stderr)
            self.assertNotIn("Example Holdings", refused.stdout + refused.stderr)
            approve = run_scrub([
                "approve", str(out),
                "--acknowledge-pages", "drawing-sample-conference-room.pdf:2",
            ])
            self.assertEqual(approve.returncode, 0, approve.stderr)
            marker = json.loads((out / "scrub-approved.json").read_text(encoding="utf-8"))
            self.assertNotIn("Example Holdings", json.dumps(marker))
            self.assertIn("drawing-sample-conference-room.pdf:2", marker["acknowledged_pages"])
            check = run_scrub(["approve", str(out), "--check"])
            self.assertEqual(check.returncode, 0, check.stderr)
            (out / "cleaned" / "scope-sample-conference-room.md").write_text("changed\n", encoding="utf-8")
            stale = run_scrub(["approve", str(out), "--check"])
            self.assertEqual(stale.returncode, 2)
            self.assertIn("stale", stale.stderr)

    def test_map_and_raw_paths_are_gitignored(self):
        def ignored(path):
            proc = subprocess.run(
                ["git", "check-ignore", "-q", "--", path],
                cwd=ROOT,
                check=False,
            )
            return proc.returncode == 0

        self.assertTrue(ignored("jobs/demo/raw/scope.md"))
        self.assertTrue(ignored("raw-local/drawing.pdf"))
        self.assertTrue(ignored("nested/scrub-map.json"))
        self.assertTrue(ignored("nested/scrub-review.md"))
        self.assertTrue(ignored("nested/scrub-approved.json"))
        self.assertTrue(ignored("nested/scrub-pages.json"))
        self.assertFalse(ignored("sample-job/expected-scrubbed/expected-review.md"))
        self.assertTrue(ignored("scrub-terms.local.txt"))
        self.assertFalse(ignored("sample-job/raw/scope-sample-conference-room.md"))
        self.assertFalse(ignored("sample-job/raw/drawing-sample-conference-room.pdf"))
        self.assertFalse(ignored("sample-job/raw/terms.txt"))
        self.assertFalse(ignored("sample-job/expected-scrubbed/expected-review.md"))
        self.assertFalse(list(ROOT.joinpath("sample-job").rglob("scrub-map.json")))
        self.assertEqual(scrub.MAP_NAME, "scrub-map.json")
        self.assertEqual(scrub.REVIEW_NAME, "scrub-review.md")

    def test_text_only_file_approves_without_a_page_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "notes.md"
            src.write_text("The rack is in the closet.\n", encoding="utf-8")
            out = Path(tmp) / "out"
            proc = run_scrub(["scrub", str(src), "-o", str(out), "--no-terms", "--no-ocr"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("Pages not fully read: 0", proc.stdout)
            approve = run_scrub(["approve", str(out)])
            self.assertEqual(approve.returncode, 0, approve.stderr)


class OcrScanTests(unittest.TestCase):
    def test_raster_scan_scrubs_title_block_and_still_flags_logo_and_stamp(self):
        if not (shutil.which("tesseract") and shutil.which("pdftoppm")):
            self.skipTest("tesseract and poppler are not installed")
        pdf = ROOT / "sample-job" / "ocr-scan" / "drawing-scan-sample-conference-room.pdf"
        pages = scrub.builtin_pdf_pages(pdf.read_bytes())
        self.assertEqual(pages[0]["text"].strip(), "")
        widths = [image["width"] for image in pages[0]["images"]]
        self.assertTrue(any(width >= 600 for width in widths))
        self.assertGreaterEqual(sum(1 for width in widths if 24 <= width < 600), 2)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "scrubbed"
            proc = run_scrub([
                "scrub", str(pdf), "-o", str(out),
                "--terms", "sample-job/raw/terms.txt",
            ])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("Pages not fully read: 1", proc.stdout)
            cleaned = (out / "cleaned" / pdf.with_suffix(".md").name).read_text(encoding="utf-8")
            for caught in (
                "Example Holdings", "North Sample Tower", "123 Sample St",
                "Casey Example", "EX-2026-0142", "jordan.example@", "555-0100",
            ):
                self.assertNotIn(caught, cleaned)
            for stand_in in ("CLIENT-A", "SITE-1", "ADDRESS-1", "PERSON-1", "JOB-1", "PHONE-1", "EMAIL-1"):
                self.assertIn(stand_in, cleaned)
            # The logo and stamp are pictures. OCR did not return their words.
            self.assertNotIn("EXAMPLE LOGO", cleaned)
            self.assertNotIn("SAMPLE STAMP", cleaned)
            review = (out / "scrub-review.md").read_text(encoding="utf-8")
            for kind in ("image-only region", "logo", "stamp", "title block"):
                self.assertIn(f"| {pdf.name} | 1 | {kind} |", review)
            refused = run_scrub(["approve", str(out)])
            self.assertEqual(refused.returncode, 2)
            self.assertIn(f"{pdf.name}:1", refused.stderr)
            self.assertNotIn("Example Holdings", refused.stdout + refused.stderr)
            approved = run_scrub([
                "approve", str(out),
                "--acknowledge-pages", f"{pdf.name}:1",
            ])
            self.assertEqual(approved.returncode, 0, approved.stderr)


if __name__ == "__main__":
    unittest.main()
