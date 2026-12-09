"""Heuristic scan for secrets and real contact data in the working tree.

The sample job is fictional on purpose: example.com emails, 555-01xx phone
numbers, and placeholder names. This test fails if a tracked-looking file
picks up some other email, a non-fictional phone number, or a common token
shape. It cannot prove that every proper name is invented.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "__pycache__", "out", ".venv", "venv", ".pytest_cache", "raw-local", "jobs"}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_EMAIL_DOMAINS = {"example.com", "example.org", "example.net", "example.test"}
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?1[\s.-]?)?(?:\(\s*\d{3}\s*\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}\b"
    r"|(?<!\w)\d{3}[\s.-]\d{4}\b"
)
SECRET_RES = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
]


def fictional_phone(raw):
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) == 7 and digits.startswith("55501"):
        return True
    # NPA-555-01XX, the reserved fictional range.
    if len(digits) == 10 and digits[3:6] == "555" and digits[6:8] == "01":
        return True
    return False


def iter_files():
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        yield path


class PrivacyScanTests(unittest.TestCase):
    def test_repo_has_no_real_contacts_or_tokens(self):
        problems = []
        for path in iter_files():
            text = path.read_bytes().decode("utf-8", "replace")
            rel = path.relative_to(ROOT).as_posix()
            for match in EMAIL_RE.finditer(text):
                domain = match.group(0).rsplit("@", 1)[1].lower()
                if domain not in ALLOWED_EMAIL_DOMAINS:
                    problems.append(f"{rel}: email at a non-example domain")
            for match in PHONE_RE.finditer(text):
                if not fictional_phone(match.group(0)):
                    problems.append(f"{rel}: phone number outside 555-01xx")
            for secret in SECRET_RES:
                if secret.search(text):
                    problems.append(f"{rel}: secret-shaped token ({secret.pattern})")
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
