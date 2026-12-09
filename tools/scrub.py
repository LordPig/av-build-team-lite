#!/usr/bin/env python3
"""Help remove client details from a scope or a drawing before any cloud tool sees it.

This does not catch everything. A person has to review the cleaned copy and the
review, then approve it. Pages that were not fully read (a scan, a logo, a
stamp) stay unapproved until that person names each page.

Offline by default. No API key and no network. Pattern rules and an optional
local terms file do the work. A local model is optional and is refused unless
its URL is a loopback address (localhost, 127.0.0.0/8, or ::1).

  python3 tools/scrub.py scrub sample-job/raw -o out/scrubbed --no-ocr
  python3 tools/scrub.py approve out/scrubbed
  python3 tools/scope_to_bom.py out/scrubbed/cleaned -o out/bom.csv

Markdown and plain text use the standard library only. Drawing PDFs use
embedded text when this tool can read it. Optional, still local:

  poppler-utils (pdftotext) or: pip install pypdf
  tesseract-ocr and poppler-utils, for scanned pages

The scrubber does not install packages and does not contact a package server.
Encrypted PDFs are refused. Images, logos, stamps, and handwriting are not
copied into the cleaned file. Auto-redaction misses things. A person reviews
the cleaned copy before intake, and the employer's own rules still apply.

The restore map and the review list the original strings. They are written
with mode 0600, gitignored by name, and never printed.
"""
import argparse
import hashlib
import ipaddress
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

MAP_NAME = "scrub-map.json"
REVIEW_NAME = "scrub-review.md"
APPROVAL_NAME = "scrub-approved.json"
PAGES_NAME = "scrub-pages.json"
MIN_MARK_PX = 24
LARGE_IMAGE_PX = 600
MAX_INPUT_BYTES = 50 * 1024 * 1024
MIN_TERM = 3
MIN_PAGE_TEXT = 15
MAX_MODEL_SPAN = 200

CATEGORIES = (
    "client", "site", "person", "address", "phone", "email",
    "price", "job", "project",
)

LABEL_CATEGORY = {
    "client": "client",
    "owner": "client",
    "customer": "client",
    "end user": "client",
    "company": "client",
    "site": "site",
    "building": "site",
    "address": "address",
    "street": "address",
    "drawn by": "person",
    "designed by": "person",
    "checked by": "person",
    "approved by": "person",
    "prepared by": "person",
    "contact": "person",
    "attention": "person",
    "attn": "person",
    "project manager": "person",
    "estimator": "person",
    "job no": "job",
    "job number": "job",
    "project no": "job",
    "project number": "job",
    "po": "job",
    "p.o.": "job",
    "purchase order": "job",
    "contract no": "job",
    "contract number": "job",
    "project": "project",
    "project name": "project",
    "drawing title": "project",
    "phone": "phone",
    "tel": "phone",
    "telephone": "phone",
    "email": "email",
    "e-mail": "email",
    "budget": "price",
    "price": "price",
    "allowance": "price",
    "contract amount": "price",
}

BLANK_VALUES = {"tbd", "n/a", "na", "none", "unknown", "-", "--", "—"}

TEXT_EXT = {".md", ".txt", ".markdown"}
PDF_EXT = {".pdf"}
SKIP_NAMES = {
    "readme.md", "terms.txt", "terms.md",
    MAP_NAME, REVIEW_NAME, APPROVAL_NAME,
}

# Suffix only. The name words in front are walked back so a label
# ("Client Example Holdings LLC") is not swallowed into the company.
COMPANY_SUFFIX_RE = re.compile(
    r"(?<!\w)(?:Holdings(?:[ \t]+(?:LLC|L\.L\.C\.))?|L\.L\.C\.|Incorporated|"
    r"Corporation|Limited|LLC|LLP|PLC|Inc\.?|Corp\.?|Ltd\.?)\b"
)
COMPANY_STOP_WORDS = {
    "client", "owner", "customer", "company", "site", "building", "project",
    "contact", "attention", "attn", "address", "phone", "email", "budget",
    "prepared", "drawn", "approved", "checked", "designed",
}
# The number must not continue a sheet id (EX-AV-01), and the street
# suffix must end at a word boundary so "Plan" is not read as "Pl".
ADDRESS_RE = re.compile(
    r"(?<![A-Za-z0-9-])\d{1,6}[ \t]+(?:[A-Z][A-Za-z0-9.'#-]*[ \t]+){0,6}"
    r"(?:Street|Avenue|Boulevard|Terrace|Parkway|Court|Place|Drive|Lane|Road|Way|"
    r"St|Ave|Blvd|Ter|Pkwy|Ct|Pl|Dr|Ln|Rd)\b\.?"
    r"(?:[ \t]*,?[ \t]*(?:Suite|Ste|Apt|Unit|#)[ \t]*[A-Za-z0-9-]+)?"
    r"(?:[ \t]*,[ \t]*[A-Z][A-Za-z .'-]{0,40}?[ \t]*,[ \t]*[A-Z]{2}[ \t]+\d{5}(?:-\d{4})?)?"
)
PO_BOX_RE = re.compile(r"(?i)(?<!\w)P\.?\s*O\.?\s+Box\s+\d+\b")
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?1[\s.-]?)?(?:\(\s*\d{3}\s*\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}\b"
    r"|"
    r"(?<!\w)\d{3}[\s.-]\d{4}\b"
)
EMAIL_RE = re.compile(r"(?<!\w)[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PRICE_RE = re.compile(
    r"(?<!\w)(?:USD\s*)?\$\s?\d{1,3}(?:,\d{3})+(?:\.\d{2})?\b"
    r"|(?<!\w)(?:USD\s*)?\$\s?\d+\.\d{2}\b"
    r"|(?<!\w)(?:USD\s*)?\$\s?\d{3,}\b"
    r"|(?<!\w)USD\s+\$?\s?\d{1,3}(?:,\d{3})*(?:\.\d{2})?\b"
    r"|(?<!\w)\d{1,3}(?:,\d{3})+(?:\.\d{2})?\s*(?:USD|dollars)\b"
    r"|(?<!\w)\d+\.\d{2}\s*(?:USD|dollars)\b"
)
# A separator or an explicit "No./Number" is required so "project EV-SW4X2"
# is not treated as a job id.
JOB_RE = re.compile(
    r"(?i)\b(?:purchase\s+order|work\s+order|contract|job|project|p\.?o\.?)\b"
    r"(?:(?:\s+(?:no|num|number)\.?)\s*[:|#]?\s*|\s*[:|#]\s*)"
    r"\**\s*"
    r"([A-Z]{1,8}-\d[A-Z0-9-]*|\d{4,})"
)
STANDALONE_PO_RE = re.compile(
    r"(?i)(?<!\w)(?:PO-\d{3,}|P\.O\.\s*#?\s*\d{4,})\b"
)
PERSON_LABEL_RE = re.compile(
    r"(?i)\b(?:drawn\s+by|designed\s+by|checked\s+by|approved\s+by|prepared\s+by|"
    r"contact|attention|attn\.?|estimator)\b\s*\**\s*[:|\-]\s*\**\s*"
    r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})"
)
HONORIFIC_RE = re.compile(
    r"\b(?:Mr|Mrs|Ms|Dr|Prof)\.?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\b"
)
UNSURE_LINE_RE = re.compile(
    r"(?i)\b(?:logos?|letterheads?|watermarks?|seals?|stamps?|"
    r"handwritten|handwriting|signatures?|initials)\b"
)
TITLE_BLOCK_RE = re.compile(
    r"(?i)(?:title\s+block|drawn\s+by|job\s+no\.?|project\s+no\.?|\bclient\s*:|\bsite\s*:)"
)
PAGE_KIND_ORDER = ("image-only region", "logo", "stamp", "title block")
SUFFIX_RE = re.compile(
    r"(?i)\s+(?:L\.L\.C\.|LLC|Inc\.?|Incorporated|Corp\.?|Corporation|"
    r"Ltd\.?|Limited|LLP|PLC|Holdings)$"
)

MODEL_SYSTEM = (
    "You find client-identifying strings in one document. "
    "Reply with JSON only, no markdown: "
    '{"spans":[{"category":"client|site|person|address|phone|email|price|job|project|unsure",'
    '"text":"exact substring"}]}. '
    "Each text value must be copied exactly from the document and must be shorter than 200 characters. "
    "Do not mark equipment model numbers or manufacturer names. "
    "Use unsure when you are not sure. If there are none, return {\"spans\":[]}."
)


class LocalEndpointError(ValueError):
    """The local-model URL is not a loopback address."""


class EncryptedPdfError(ValueError):
    """A PDF is encrypted. This tool does not bypass that."""


class InputError(ValueError):
    """A local input could not be used. The message has no document text."""


def _letters(n):
    s = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        s = chr(ord("A") + rem) + s
    return s


def stand_in_for(category, n):
    if category == "client":
        return "CLIENT-" + _letters(n)
    if category == "price":
        return "PRICE-REDACTED"
    prefixes = {
        "site": "SITE",
        "person": "PERSON",
        "address": "ADDRESS",
        "phone": "PHONE",
        "email": "EMAIL",
        "job": "JOB",
        "project": "PROJECT",
    }
    return f"{prefixes[category]}-{n}"


def assert_loopback_endpoint(url):
    """Return a normalized loopback URL, or raise LocalEndpointError.

    Allowed hosts are localhost, a 127.0.0.0/8 address, and ::1.
    Userinfo, non-loopback names, decimal IPs, and IPv4-mapped addresses
    are refused. localhost is rewritten to a resolved loopback IP so a
    later DNS change cannot redirect the request. Query strings are dropped.
    Nothing is opened here.
    """
    if not isinstance(url, str):
        raise LocalEndpointError("refusing non-loopback endpoint")
    raw = url.strip()
    if not raw or any(ch.isspace() for ch in raw):
        raise LocalEndpointError("refusing non-loopback endpoint")
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme not in ("http", "https"):
        raise LocalEndpointError("refusing non-loopback endpoint")
    if parsed.username or parsed.password or "@" in parsed.netloc:
        raise LocalEndpointError("refusing non-loopback endpoint")
    host = parsed.hostname
    if not host:
        raise LocalEndpointError("refusing non-loopback endpoint")
    host = host.rstrip(".").lower()
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if getattr(ip, "ipv4_mapped", None) is not None or not ip.is_loopback:
            raise LocalEndpointError("refusing non-loopback endpoint")
        chosen = ip
    elif host != "localhost":
        raise LocalEndpointError("refusing non-loopback endpoint")
    else:
        try:
            infos = socket.getaddrinfo(host, parsed.port or 80, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise LocalEndpointError("refusing non-loopback endpoint") from exc
        addresses = []
        for info in infos:
            addr = ipaddress.ip_address(info[4][0])
            if getattr(addr, "ipv4_mapped", None) is not None or not addr.is_loopback:
                raise LocalEndpointError("refusing non-loopback endpoint")
            addresses.append(addr)
        if not addresses:
            raise LocalEndpointError("refusing non-loopback endpoint")
        v4 = [addr for addr in addresses if addr.version == 4]
        chosen = v4[0] if v4 else addresses[0]
    if chosen.version == 6:
        netloc = f"[{chosen.compressed}]"
    else:
        netloc = str(chosen)
    if parsed.port:
        netloc = f"{netloc}:{parsed.port}"
    return urllib.parse.urlunsplit((parsed.scheme, netloc, parsed.path or "", "", ""))


class _RefuseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise LocalEndpointError("refusing redirect from local model endpoint")


def build_local_opener():
    """Opener that does not use env proxies and does not follow redirects."""
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _RefuseRedirect,
    )


def load_terms(path):
    terms = []
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise InputError("could not read the terms file") from exc
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split(None, 1)
        if len(parts) != 2:
            raise InputError(f"terms file line {lineno}: expected a category and a term")
        category, term = parts[0].lower(), " ".join(parts[1].split())
        if category not in CATEGORIES:
            raise InputError(f"terms file line {lineno}: unknown category")
        if len(term) < MIN_TERM or "/" in term or "\\" in term:
            raise InputError(f"terms file line {lineno}: term cannot be used")
        terms.append((category, term))
    return terms


def _label_re(template):
    labels = sorted(LABEL_CATEGORY, key=len, reverse=True)
    alt = "|".join(re.escape(label) for label in labels)
    return re.compile(template.format(labels=alt), re.IGNORECASE | re.MULTILINE)


LINE_LABEL_RE = _label_re(
    r"^(?:[-*]\s+)?(?:\*\*)?(?P<label>{labels})(?:\*\*)?\s*:\s*(?:\*\*)?\s*(?P<value>.+?)\s*$"
)
TABLE_LABEL_RE = _label_re(
    r"^\|\s*(?P<label>{labels})\s*\|\s*(?P<value>[^|\n]+?)\s*\|"
)


def _norm_space(text):
    return re.sub(r"\s+", " ", text).strip()


def group_key(category, surface):
    text = _norm_space(surface)
    if category == "phone":
        digits = re.sub(r"\D", "", text)
        if len(digits) == 11 and digits.startswith("1"):
            digits = digits[1:]
        return "phone:" + digits
    if category == "email":
        return "email:" + text.casefold()
    if category == "price":
        return "price:all"
    if category == "job":
        return "job:" + re.sub(r"[^A-Za-z0-9]", "", text).upper()
    if category == "address":
        return "address:" + re.sub(r"\s+", " ", text).casefold()
    return category + ":" + text.casefold()


def _overlaps(start, end, spans):
    return any(start < b and end > a for a, b in spans)


def _resolve_longest(candidates):
    """candidates: (start, end, surface, category, source). Longest wins."""
    ordered = sorted(candidates, key=lambda item: (-(item[1] - item[0]), item[0]))
    chosen = []
    occupied = []
    for item in ordered:
        if _overlaps(item[0], item[1], occupied):
            continue
        chosen.append(item)
        occupied.append((item[0], item[1]))
    chosen.sort(key=lambda item: item[0])
    return chosen


def _add_regex_hits(text, regex, category, source, group=0):
    hits = []
    for match in regex.finditer(text):
        if group and match.lastindex and group <= match.lastindex:
            start, end = match.span(group)
        else:
            start, end = match.span()
        surface = text[start:end]
        if surface.strip():
            hits.append((start, end, surface, category, source))
    return hits


def find_term_hits(text, terms):
    candidates = []
    for category, term in terms:
        pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)
        for match in pattern.finditer(text):
            candidates.append((match.start(), match.end(), match.group(0), category, "term"))
    return _resolve_longest(candidates)


def _name_char(char):
    return char.isalnum() or char in "&'.-"


def find_company_hits(text):
    hits = []
    for match in COMPANY_SUFFIX_RE.finditer(text):
        end = match.end()
        cursor = match.start()
        start = cursor
        taken = 0
        while taken < 4 and cursor > 0 and text[cursor - 1] in " \t":
            word_end = cursor - 1
            word_start = word_end
            while word_start > 0 and _name_char(text[word_start - 1]):
                word_start -= 1
            word = text[word_start:word_end]
            if not re.fullmatch(r"[A-Z][A-Za-z0-9&'.-]*", word):
                break
            if taken >= 1 and word.casefold() in COMPANY_STOP_WORDS:
                break
            start = word_start
            cursor = word_start
            taken += 1
        if taken == 0:
            continue
        hits.append((start, end, text[start:end], "client", "pattern"))
    return hits


def find_pattern_hits(text):
    candidates = []
    candidates.extend(_add_regex_hits(text, EMAIL_RE, "email", "pattern"))
    candidates.extend(_add_regex_hits(text, PHONE_RE, "phone", "pattern"))
    candidates.extend(_add_regex_hits(text, PRICE_RE, "price", "pattern"))
    candidates.extend(_add_regex_hits(text, ADDRESS_RE, "address", "pattern"))
    candidates.extend(_add_regex_hits(text, PO_BOX_RE, "address", "pattern"))
    candidates.extend(_add_regex_hits(text, JOB_RE, "job", "pattern", group=1))
    candidates.extend(_add_regex_hits(text, STANDALONE_PO_RE, "job", "pattern"))
    candidates.extend(find_company_hits(text))
    candidates.extend(_add_regex_hits(text, PERSON_LABEL_RE, "person", "pattern", group=1))
    candidates.extend(_add_regex_hits(text, HONORIFIC_RE, "person", "pattern"))
    return _resolve_longest(candidates)


def expand_client_aliases(text, hits):
    """Also redact a multi-word name left when a legal suffix is removed.

    "Example Holdings LLC" also covers a later "Example Holdings".
    A one-word remainder is not searched, so "Example Display Co." stays.
    """
    occupied = [(hit[0], hit[1]) for hit in hits]
    extra = []
    seen = set()
    for start, end, surface, category, source in hits:
        if category != "client":
            continue
        short = SUFFIX_RE.sub("", _norm_space(surface)).strip()
        if not short or len(short.split()) < 2 or short.casefold() == surface.casefold():
            continue
        key = short.casefold()
        if key in seen:
            continue
        seen.add(key)
        pattern = re.compile(r"(?<!\w)" + re.escape(short) + r"(?!\w)", re.IGNORECASE)
        for match in pattern.finditer(text):
            if _overlaps(match.start(), match.end(), occupied):
                continue
            extra.append((match.start(), match.end(), match.group(0), "client", "alias"))
            occupied.append((match.start(), match.end()))
    return hits + extra


def _value_fully_covered(start, end, text, occupied):
    cursor = start
    relevant = sorted((a, b) for a, b in occupied if b > start and a < end)
    for a, b in relevant:
        if a > cursor and text[cursor:a].strip():
            return False
        cursor = max(cursor, b)
    return not text[cursor:end].strip()


def find_label_hits(text, occupied):
    hits = []
    spans = list(occupied)
    for regex in (LINE_LABEL_RE, TABLE_LABEL_RE):
        for match in regex.finditer(text):
            value = match.group("value")
            raw_start, raw_end = match.span("value")
            lead = len(value) - len(value.lstrip())
            trail = len(value) - len(value.rstrip())
            start = raw_start + lead
            end = raw_end - trail
            if end - start < 2:
                continue
            surface = text[start:end]
            if surface.casefold() in BLANK_VALUES:
                continue
            if _value_fully_covered(start, end, text, spans):
                continue
            if _overlaps(start, end, spans):
                continue
            category = LABEL_CATEGORY[match.group("label").casefold()]
            hits.append((start, end, surface, category, "label"))
            spans.append((start, end))
    return hits


def equipment_table_ranges(text):
    ranges = []
    offset = 0
    lines = text.splitlines(keepends=True)
    index = 0
    while index < len(lines):
        line = lines[index]
        lowered = line.strip().lower()
        if lowered.startswith("|") and "tag" in lowered and "model" in lowered:
            start = offset
            offset += len(line)
            index += 1
            while index < len(lines) and lines[index].strip().startswith("|"):
                offset += len(lines[index])
                index += 1
            ranges.append((start, offset))
            continue
        offset += len(line)
        index += 1
    return ranges


def locate_exact(document, snippet):
    if not isinstance(snippet, str):
        return None
    snippet = snippet.strip()
    if len(snippet) < 2 or len(snippet) > MAX_MODEL_SPAN:
        return None
    start = document.find(snippet)
    if start < 0:
        return None
    return start, start + len(snippet), document[start:start + len(snippet)]


def model_hits_for(document, spans, protected):
    """spans from a local model: list of {category, text}. Unsure stays unreplaced."""
    hits = []
    unsure = []
    occupied = []
    for item in spans:
        if not isinstance(item, dict):
            continue
        category = str(item.get("category") or "").strip().lower()
        found = locate_exact(document, item.get("text"))
        if not found:
            continue
        start, end, surface = found
        if category == "unsure":
            unsure.append(surface)
            continue
        if category not in CATEGORIES:
            unsure.append(surface)
            continue
        if _overlaps(start, end, protected) or _overlaps(start, end, occupied):
            continue
        hits.append((start, end, surface, category, "model"))
        occupied.append((start, end))
    return hits, unsure


def merge_family(hits):
    by_cat = {}
    for hit in hits:
        if hit["category"] in ("client", "site", "project"):
            by_cat.setdefault(hit["category"], set()).add(hit["group_key"])
    parent = {}

    def find(key):
        parent.setdefault(key, key)
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    for keys in by_cat.values():
        ordered = sorted(keys, key=len)
        for index, short in enumerate(ordered):
            short_surface = short.split(":", 1)[1]
            for long in ordered[index + 1:]:
                long_surface = long.split(":", 1)[1]
                if re.search(r"(?<!\w)" + re.escape(short_surface) + r"(?!\w)", long_surface):
                    parent[find(short)] = find(long)
    for hit in hits:
        if hit["category"] in ("client", "site", "project"):
            hit["group_key"] = find(hit["group_key"])
    return hits


def assign_stand_ins(docs):
    """Attach stand-ins in reading order and return map entries."""
    flat = []
    for doc_index, doc in enumerate(docs):
        for hit in doc["hits"]:
            flat.append((doc_index, hit))
    flat.sort(key=lambda item: (item[0], item[1]["start"]))
    merge_family([hit for _, hit in flat])
    counters = {}
    groups = {}
    order = 0
    for doc_index, hit in flat:
        key = hit["group_key"]
        if key not in groups:
            order += 1
            counters[hit["category"]] = counters.get(hit["category"], 0) + 1
            groups[key] = {
                "stand_in": stand_in_for(hit["category"], counters[hit["category"]]),
                "category": hit["category"],
                "originals": [],
                "count": 0,
                "files": [],
                "order": order,
            }
        entry = groups[key]
        hit["stand_in"] = entry["stand_in"]
        entry["count"] += 1
        if hit["surface"] not in entry["originals"]:
            entry["originals"].append(hit["surface"])
        name = docs[doc_index]["source_name"]
        if name not in entry["files"]:
            entry["files"].append(name)
    entries = sorted(groups.values(), key=lambda entry: entry["order"])
    for entry in entries:
        entry["canonical"] = sorted(
            entry["originals"],
            key=lambda surface: (-len(surface), entry["originals"].index(surface)),
        )[0]
    return entries


def apply_hits(text, hits):
    spans = sorted(
        ((hit["start"], hit["end"], hit["stand_in"]) for hit in hits),
        key=lambda item: item[0],
    )
    parts = []
    cursor = 0
    for start, end, token in spans:
        if start < cursor or end < start:
            continue
        parts.append(text[cursor:start])
        parts.append(token)
        cursor = end
    parts.append(text[cursor:])
    return "".join(parts)


def keyword_unsure(text, source_name):
    notes = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if UNSURE_LINE_RE.search(line):
            notes.append(
                f"{source_name} line {lineno}: possible logo, stamp, seal, "
                "signature, or handwriting; not read"
            )
    return notes


def collect_hits(text, terms, model_spans):
    term_hits = find_term_hits(text, terms)
    occupied = [(hit[0], hit[1]) for hit in term_hits]
    pattern_hits = [
        hit for hit in find_pattern_hits(text)
        if not _overlaps(hit[0], hit[1], occupied)
    ]
    hits = list(term_hits) + list(pattern_hits)
    hits = expand_client_aliases(text, hits)
    occupied = [(hit[0], hit[1]) for hit in hits]
    hits = list(hits) + find_label_hits(text, occupied)
    occupied = [(hit[0], hit[1]) for hit in hits]
    unsure = []
    if model_spans:
        protected = occupied + equipment_table_ranges(text)
        extra, unsure = model_hits_for(text, model_spans, protected)
        extra = [hit for hit in extra if not _overlaps(hit[0], hit[1], occupied)]
        hits.extend(extra)
    normalized = []
    for start, end, surface, category, source in hits:
        normalized.append({
            "start": start,
            "end": end,
            "surface": surface,
            "category": category,
            "source": source,
            "group_key": group_key(category, surface),
            "stand_in": "",
        })
    normalized.sort(key=lambda hit: hit["start"])
    return normalized, unsure


def redact_rel(rel, entries):
    pairs = []
    for entry in entries:
        for original in entry["originals"]:
            if len(original) >= MIN_TERM:
                pairs.append((original, entry["stand_in"]))
    pairs.sort(key=lambda pair: len(pair[0]), reverse=True)
    out = rel
    for original, token in pairs:
        pattern = re.compile(r"(?<!\w)" + re.escape(original) + r"(?!\w)", re.IGNORECASE)
        out = pattern.sub(token, out)
    path = Path(out)
    if path.is_absolute() or ".." in path.parts:
        return Path(rel).name
    return path.as_posix()


def price_is_ambiguous(entry):
    if entry["stand_in"] != "PRICE-REDACTED":
        return False

    def norm(surface):
        digits = re.sub(r"[^0-9.]", "", surface)
        try:
            return f"{float(digits):.2f}"
        except ValueError:
            return digits

    return len({norm(surface) for surface in entry["originals"]}) > 1


def restore_text(text, entries):
    """Put canonical originals back. Ambiguous prices are left redacted."""
    plan = [entry for entry in entries if entry.get("canonical") and not price_is_ambiguous(entry)]
    plan.sort(key=lambda entry: len(entry["stand_in"]), reverse=True)
    sentinels = []
    for index, entry in enumerate(plan):
        token = f"\x00{index}\x00"
        pattern = re.compile(r"(?<!\w)" + re.escape(entry["stand_in"]) + r"(?!\w)")
        text = pattern.sub(token, text)
        sentinels.append((token, entry["canonical"]))
    for token, canonical in sentinels:
        text = text.replace(token, canonical)
    return text


def render_review(entries, unsure, file_count, model_status, ocr_status, findings):
    replacement_count = sum(entry["count"] for entry in entries)
    unread = unread_page_keys(findings)
    lines = [
        "# Scrub review (local only)",
        "",
        "This file lists what the scrubber found and what it did not fully read.",
        "It helps remove client details. It does not remove everything.",
        "Keep it on this machine. Do not commit it. Do not send it to a cloud model.",
        "Do not paste it into chat.",
        "",
        "A person has to review every cleaned file and every page below before",
        "approving. Names that are not in the terms list and not next to a label",
        "can pass through. Your employer's rules still apply.",
        "",
        f"Local model: {model_status}",
        f"OCR: {ocr_status}",
        f"Files: {file_count}",
        f"Replacements: {replacement_count}",
        f"Unsure: {len(unsure)}",
        f"Pages not fully read: {len(unread)}",
        "",
        "## Pages",
        "",
        "Image-only regions, logos, stamps, and title blocks, with page numbers.",
        "A page that was not fully read blocks approve until it is acknowledged.",
        "",
        "| File | Page | Kind | Status | Detail |",
        "| --- | --- | --- | --- | --- |",
    ]
    if findings:
        ordered = sorted(
            findings,
            key=lambda item: (item["file"], item["page"], PAGE_KIND_ORDER.index(item["kind"])),
        )
        for finding in ordered:
            status = "not fully read" if finding["unread"] else "listed"
            detail = finding["detail"].replace("|", "\\|")
            lines.append(
                f"| {finding['file']} | {finding['page']} | {finding['kind']} | {status} | {detail} |"
            )
    else:
        lines.append("| | | | | No PDF pages. This does not mean the text is complete. |")
    lines.extend([
        "",
        "## Replacements",
        "",
        "| Stand-in | Category | Count | Originals | Files |",
        "| --- | --- | --- | --- | --- |",
    ])
    if entries:
        for entry in entries:
            originals = "; ".join(item.replace("|", "\\|").replace("\n", " ") for item in entry["originals"])
            files = ", ".join(entry["files"])
            lines.append(
                f"| {entry['stand_in']} | {entry['category']} | {entry['count']} "
                f"| {originals} | {files} |"
            )
    else:
        lines.append("| | | 0 | | |")
    lines.extend(["", "## Unsure", ""])
    if unsure:
        for note in unsure:
            lines.append(f"- {note}")
    else:
        lines.append("- None flagged. This does not mean the clean copy is complete.")
    lines.extend([
        "",
        "## Next",
        "",
        "Read the files in `cleaned/` and the pages above. A person has to do this.",
        "The scrubber only helps remove client details; it does not remove everything.",
        "",
        "```",
        "python3 tools/scrub.py approve OUTPUT_DIR",
        "```",
        "",
    ])
    if unread:
        flags = " ".join(f"--acknowledge-pages {key}" for key in unread)
        lines.extend([
            "approve refuses until each page that was not fully read is named:",
            "",
            "```",
            f"python3 tools/scrub.py approve OUTPUT_DIR {flags}",
            "```",
            "",
        ])
    lines.extend([
        "Point intake at `OUTPUT_DIR/cleaned` only. Restore a later answer locally with:",
        "",
        "```",
        "python3 tools/scrub.py restore ANSWER --map OUTPUT_DIR/scrub-map.json -o RESTORED",
        "```",
        "",
    ])
    return "\n".join(lines)


def write_private(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, text.encode("utf-8"))
    finally:
        os.close(fd)
    os.chmod(path, 0o600)


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _dict_end(data, start):
    depth = 0
    index = start
    limit = len(data) - 1
    while index < limit:
        pair = data[index:index + 2]
        if pair == b"<<":
            depth += 1
            index += 2
            continue
        if pair == b">>":
            depth -= 1
            index += 2
            if depth == 0:
                return index
            continue
        index += 1
    return len(data)


def _direct_length(dict_bytes):
    match = re.search(rb"/Length\s+(\d+)\b", dict_bytes)
    if not match:
        return None
    after = dict_bytes[match.end():]
    if re.match(rb"\s+\d+\s+R\b", after):
        return None
    return int(match.group(1))


def _parse_objects(data):
    objs = {}
    marker = re.compile(rb"(\d+)\s+\d+\s+obj\b")
    cursor = 0
    while True:
        match = marker.search(data, cursor)
        if not match:
            break
        number = int(match.group(1))
        index = match.end()
        while index < len(data) and data[index] in b" \t\r\n":
            index += 1
        dict_bytes = b""
        stream = None
        if data.startswith(b"<<", index):
            end = _dict_end(data, index)
            dict_bytes = data[index:end]
            index = end
        while index < len(data) and data[index] in b" \t\r\n":
            index += 1
        if data.startswith(b"stream", index):
            index += len(b"stream")
            if data.startswith(b"\r\n", index):
                index += 2
            elif data.startswith(b"\n", index):
                index += 1
            length = _direct_length(dict_bytes)
            if length is None:
                end = data.find(b"endstream", index)
                stream = data[index:end if end != -1 else len(data)]
                index = end if end != -1 else len(data)
            else:
                stream = data[index:index + length]
                index = index + length
        endobj = data.find(b"endobj", index)
        cursor = endobj + len(b"endobj") if endobj != -1 else index
        objs[number] = {"dict": dict_bytes, "stream": stream}
    return objs


def _decode_stream(dict_bytes, stream):
    if not stream:
        return b""
    if b"/FlateDecode" in dict_bytes:
        try:
            return zlib.decompress(stream)
        except zlib.error:
            return b""
    return stream


def _read_literal(text, index):
    index += 1
    out = []
    depth = 1
    while index < len(text) and depth:
        char = text[index]
        if char == "\\":
            index += 1
            if index >= len(text):
                break
            esc = text[index]
            mapped = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f",
                      "(": "(", ")": ")", "\\": "\\"}
            if esc in mapped:
                out.append(mapped[esc])
                index += 1
                continue
            if esc in "01234567":
                octal = esc
                index += 1
                for _ in range(2):
                    if index < len(text) and text[index] in "01234567":
                        octal += text[index]
                        index += 1
                    else:
                        break
                out.append(chr(int(octal, 8)))
                continue
            out.append(esc)
            index += 1
            continue
        if char == "(":
            depth += 1
            out.append(char)
            index += 1
            continue
        if char == ")":
            depth -= 1
            if depth == 0:
                index += 1
                break
            out.append(char)
            index += 1
            continue
        out.append(char)
        index += 1
    return "".join(out), index


def _read_hex(text, index):
    index += 1
    hexdigits = []
    while index < len(text) and text[index] != ">":
        if text[index] not in " \t\r\n":
            hexdigits.append(text[index])
        index += 1
    if index < len(text) and text[index] == ">":
        index += 1
    blob = "".join(hexdigits)
    if len(blob) % 2:
        blob += "0"
    try:
        raw = bytes.fromhex(blob)
    except ValueError:
        return "", index
    return raw.decode("latin-1", "replace"), index


def extract_show_text(content):
    if not content:
        return ""
    text = content.decode("latin-1", "replace")
    index = 0
    lines = []
    pending = []
    while index < len(text):
        if text[index] == "(":
            literal, index = _read_literal(text, index)
            pending.append(literal)
            continue
        if text[index] == "<" and not text.startswith("<<", index):
            literal, index = _read_hex(text, index)
            if literal:
                pending.append(literal)
            continue
        if text.startswith("Tj", index) or text.startswith("TJ", index) or text[index] == "'":
            if pending:
                lines.append("".join(pending))
                pending = []
            index += 1 if text[index] == "'" else 2
            continue
        index += 1
    if pending:
        lines.append("".join(pending))
    return "\n".join(lines)


def _content_refs(page_dict):
    match = re.search(rb"/Contents\s*(\[[^\]]*\]|\d+\s+\d+\s+R)", page_dict)
    if not match:
        return []
    return [int(num) for num in re.findall(rb"(\d+)\s+\d+\s+R", match.group(1))]


def _pdf_number(dict_bytes, name):
    match = re.search(rb"/" + name + rb"\s+(\d+)\b", dict_bytes)
    return int(match.group(1)) if match else 0


def _page_images(page_dict, objs):
    """Image XObjects on a page, in object-reference order. Width and height
    are in pixels. A 1x1 placeholder is kept so a blank image is visible, but
    marks smaller than MIN_MARK_PX are not called a logo or a stamp."""
    images = []
    seen = set()
    if re.search(rb"/Subtype\s*/Image\b", page_dict):
        images.append({
            "width": _pdf_number(page_dict, b"Width"),
            "height": _pdf_number(page_dict, b"Height"),
        })
    for ref in re.findall(rb"(\d+)\s+\d+\s+R", page_dict):
        number = int(ref)
        if number in seen:
            continue
        obj = objs.get(number)
        if not obj or not re.search(rb"/Subtype\s*/Image\b", obj["dict"]):
            continue
        seen.add(number)
        images.append({
            "width": _pdf_number(obj["dict"], b"Width"),
            "height": _pdf_number(obj["dict"], b"Height"),
        })
    return images


def _walk_pages(objs):
    roots = [num for num, obj in objs.items() if re.search(rb"/Type\s*/Pages\b", obj["dict"])]
    if not roots:
        pages = [num for num, obj in objs.items() if re.search(rb"/Type\s*/Page\b", obj["dict"])]
        return sorted(pages)

    def walk(num, seen):
        if num in seen or num not in objs:
            return
        seen.add(num)
        obj = objs[num]
        if re.search(rb"/Type\s*/Page\b", obj["dict"]) and not re.search(rb"/Type\s*/Pages\b", obj["dict"]):
            yield num
            return
        kids = re.search(rb"/Kids\s*\[([^\]]*)\]", obj["dict"])
        blob = kids.group(1) if kids else b""
        for ref in re.findall(rb"(\d+)\s+\d+\s+R", blob):
            yield from walk(int(ref), seen)

    seen = set()
    ordered = []
    for root in roots:
        ordered.extend(walk(root, seen))
    return ordered


def _printable_enough(text):
    if not text:
        return False
    good = sum(1 for char in text if char.isprintable() or char in "\n\t")
    return good / len(text) >= 0.9


def builtin_pdf_pages(data):
    objs = _parse_objects(data)
    for obj in objs.values():
        if re.search(rb"/Encrypt\b", obj["dict"]):
            raise EncryptedPdfError()
    if re.search(rb"trailer[\s\S]{0,2000}/Encrypt\b", data):
        raise EncryptedPdfError()
    pages = []
    for num in _walk_pages(objs):
        obj = objs[num]
        chunks = []
        for ref in _content_refs(obj["dict"]):
            content = objs.get(ref)
            if not content:
                continue
            raw = _decode_stream(content["dict"], content["stream"])
            chunks.append(extract_show_text(raw))
        text = "\n".join(chunk for chunk in chunks if chunk).strip()
        if text and not _printable_enough(text):
            text = ""
        images = _page_images(obj["dict"], objs)
        pages.append({
            "text": text,
            "embedded_text": text,
            "has_image": bool(images),
            "images": images,
        })
    return pages


def _pages_useful(pages):
    return any(len((page.get("text") or "").strip()) >= MIN_PAGE_TEXT for page in pages or [])


def pdftotext_pages(path):
    if not shutil.which("pdftotext"):
        return None
    proc = subprocess.run(
        ["pdftotext", "-layout", str(path), "-"],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    parts = proc.stdout.decode("utf-8", "replace").split("\f")
    pages = []
    for part in parts:
        if part == "" and pages:
            continue
        pages.append({
            "text": part.strip(),
            "embedded_text": part.strip(),
            "has_image": False,
            "images": [],
        })
    return pages or None


def pypdf_pages(path):
    reader_cls = None
    try:
        from pypdf import PdfReader as reader_cls
    except ImportError:
        try:
            from PyPDF2 import PdfReader as reader_cls
        except ImportError:
            return None
    try:
        reader = reader_cls(str(path))
        if getattr(reader, "is_encrypted", False):
            raise EncryptedPdfError()
        pages = []
        for page in reader.pages:
            text = page.extract_text() or ""
            has_image = False
            try:
                has_image = bool(list(getattr(page, "images", []) or []))
            except Exception:
                has_image = False
            pages.append({
                "text": text.strip(),
                "embedded_text": text.strip(),
                "has_image": has_image,
                "images": [{"width": 1, "height": 1}] if has_image else [],
            })
        return pages
    except EncryptedPdfError:
        raise
    except Exception:
        return None


def extract_pdf_pages(path):
    data = Path(path).read_bytes()
    if len(data) > MAX_INPUT_BYTES:
        raise InputError("an input file is larger than 50 MB")
    builtin = builtin_pdf_pages(data)
    if _pages_useful(builtin):
        return builtin
    for alt in (pdftotext_pages(path), pypdf_pages(path)):
        if alt and _pages_useful(alt):
            if len(alt) == len(builtin):
                for got, base in zip(alt, builtin):
                    got["has_image"] = bool(got.get("has_image") or base.get("has_image"))
                    if not got.get("images"):
                        got["images"] = list(base.get("images") or [])
                    if "embedded_text" not in got:
                        got["embedded_text"] = base.get("embedded_text") or ""
            return alt
    return builtin or [{"text": "", "has_image": False}]


def ocr_status_phrase(mode, outcome):
    if mode == "off":
        return "OCR was not run."
    if outcome == "unavailable":
        return "Local OCR is not installed (optional: tesseract-ocr and poppler-utils)."
    if outcome == "empty":
        return "Local OCR returned no text."
    if outcome == "failed":
        return "Local OCR failed."
    return "OCR was not run."


def run_ocr(path, page_number):
    """Return (text or '', outcome, low_confidence)."""
    if not shutil.which("tesseract") or not shutil.which("pdftoppm"):
        return "", "unavailable", False
    try:
        with tempfile.TemporaryDirectory() as tmp:
            prefix = str(Path(tmp) / "page")
            raster = subprocess.run(
                ["pdftoppm", "-f", str(page_number), "-l", str(page_number), "-png", str(path), prefix],
                capture_output=True,
                check=False,
            )
            if raster.returncode != 0:
                return "", "failed", False
            images = sorted(Path(tmp).glob("*.png"))
            if not images:
                return "", "failed", False
            proc = subprocess.run(
                ["tesseract", str(images[0]), "stdout", "--psm", "6", "tsv"],
                capture_output=True,
                check=False,
            )
            if proc.returncode != 0:
                return "", "failed", False
            words = []
            confs = []
            for line in proc.stdout.decode("utf-8", "replace").splitlines()[1:]:
                cols = line.split("\t")
                if len(cols) < 12:
                    continue
                try:
                    conf = float(cols[10])
                except ValueError:
                    continue
                word = cols[11].strip()
                if not word or conf < 0:
                    continue
                words.append(word)
                confs.append(conf)
            text = " ".join(words).strip()
            low = bool(confs) and (sum(confs) / len(confs) < 50)
            return text, ("empty" if not text else "ok"), low
    except OSError:
        return "", "failed", False


def _image_only_detail(mode, outcome, low):
    if low:
        return (
            "No embedded text. OCR confidence is low. Handwriting or a stamp "
            "may have been misread."
        )
    if mode == "off":
        return (
            "No embedded text. OCR was not run. Logos, stamps, and handwriting "
            "in the image were not read."
        )
    phrase = ocr_status_phrase(mode, outcome)
    if outcome == "ok":
        return "No embedded text. OCR returned text; images on this page were not interpreted."
    return "No embedded text. " + phrase + " Logos, stamps, and handwriting on this page were not read."


def _findings_for_page(page_number, page, mode, outcome, low):
    """Structured notes for one PDF page. Details do not include client strings."""
    embedded = (page.get("embedded_text") or "").strip()
    final = (page.get("text") or "").strip()
    images = list(page.get("images") or [])
    if not images and page.get("has_image"):
        images = [{"width": 1, "height": 1}]
    large = [
        image for image in images
        if image["width"] >= LARGE_IMAGE_PX or image["height"] >= LARGE_IMAGE_PX
    ]
    marks = [
        image for image in images
        if image not in large and image["width"] >= MIN_MARK_PX and image["height"] >= MIN_MARK_PX
    ]
    findings = []
    if len(embedded) < MIN_PAGE_TEXT or large:
        findings.append({
            "page": page_number,
            "kind": "image-only region",
            "unread": True,
            "detail": _image_only_detail(mode, outcome, low),
        })
    if marks:
        findings.append({
            "page": page_number,
            "kind": "logo",
            "unread": True,
            "detail": "Small embedded image was not interpreted (possible logo).",
        })
    if len(marks) >= 2:
        findings.append({
            "page": page_number,
            "kind": "stamp",
            "unread": True,
            "detail": "Small embedded image was not interpreted (possible stamp or seal).",
        })
    if TITLE_BLOCK_RE.search(embedded):
        findings.append({
            "page": page_number,
            "kind": "title block",
            "unread": False,
            "detail": "Title-block labels were found in embedded text.",
        })
    elif TITLE_BLOCK_RE.search(final):
        findings.append({
            "page": page_number,
            "kind": "title block",
            "unread": False,
            "detail": "Title-block labels were found in OCR text. The picture of the title block was not kept.",
        })
    findings.sort(key=lambda item: PAGE_KIND_ORDER.index(item["kind"]))
    return findings


def apply_ocr(path, pages, mode):
    """Fill short pages from local OCR. Return (notes, status, findings)."""
    notes = []
    findings = []
    status = "n/a"
    saw_short = False
    outcomes = []
    for index, page in enumerate(pages, start=1):
        if "embedded_text" not in page:
            page["embedded_text"] = page.get("text") or ""
        embedded = (page.get("embedded_text") or "").strip()
        outcome = "skipped"
        low = False
        if len(embedded) < MIN_PAGE_TEXT:
            saw_short = True
            if mode == "auto":
                ocr_text, outcome, low = run_ocr(path, index)
                if ocr_text and outcome == "ok":
                    page["text"] = ocr_text
            outcomes.append(outcome)
        page_findings = _findings_for_page(index, page, mode, outcome, low)
        findings.extend(page_findings)
        for finding in page_findings:
            if finding["unread"]:
                notes.append(f"page {finding['page']}: {finding['kind']}. {finding['detail']}")
    if not saw_short:
        status = "not-needed"
    elif mode == "off":
        status = "not-run"
    elif "ok" in outcomes:
        status = "used"
    elif "unavailable" in outcomes:
        status = "not-installed"
    elif "failed" in outcomes:
        status = "failed"
    else:
        status = "empty"
    return notes, status, findings


def unread_page_keys(findings):
    keys = []
    for finding in findings:
        if not finding.get("unread"):
            continue
        key = f"{finding['file']}:{finding['page']}"
        if key not in keys:
            keys.append(key)
    return keys


def pdf_to_markdown(filename, pages):
    parts = [
        f"# {filename} (scrubbed text)",
        "",
        "Text extract only. Images were not copied. Logos, stamps, and handwriting",
        "that did not become text are not in this file.",
        "",
    ]
    for index, page in enumerate(pages, start=1):
        parts.append(f"## Page {index}")
        parts.append("")
        body = (page.get("text") or "").strip()
        parts.append(body if body else "(no text extracted from this page)")
        parts.append("")
    return "\n".join(parts).rstrip() + "\n"


def _file_sort_key(path):
    name = path.name.lower()
    if name.startswith("scope"):
        rank = 0
    elif name.startswith("drawing-notes"):
        rank = 1
    elif path.suffix.lower() == ".pdf":
        rank = 2
    else:
        rank = 3
    return (rank, name)


def _skipped_name(name):
    lower = name.lower()
    if lower in SKIP_NAMES or lower.startswith("terms"):
        return True
    return False


def _inside(path, directory):
    if directory is None:
        return False
    try:
        path.resolve().relative_to(Path(directory).resolve())
        return True
    except ValueError:
        return False


def collect_inputs(inputs, output_dir):
    files = []
    for raw in inputs:
        path = Path(raw)
        if not path.exists():
            raise InputError("an input path was not found")
        if path.is_file():
            if path.suffix.lower() not in TEXT_EXT | PDF_EXT:
                raise InputError("an input file is not a scope, text file, or PDF")
            files.append((path, path.name))
            continue
        if not path.is_dir():
            raise InputError("an input path was not found")
        found = []
        for child in path.rglob("*"):
            if not child.is_file() or child.is_symlink():
                continue
            if _skipped_name(child.name):
                continue
            if child.suffix.lower() not in TEXT_EXT | PDF_EXT:
                continue
            if _inside(child, output_dir):
                continue
            found.append(child)
        found.sort(key=_file_sort_key)
        for child in found:
            files.append((child, child.relative_to(path).as_posix()))
    if not files:
        raise InputError("no scope or drawing files found")
    return files


def resolve_terms_path(inputs, terms_arg, no_terms):
    if no_terms:
        return None
    if terms_arg:
        path = Path(terms_arg)
        if not path.is_file():
            raise InputError("terms file not found")
        return path
    for raw in inputs:
        path = Path(raw)
        if path.is_dir() and (path / "terms.txt").is_file():
            return path / "terms.txt"
    local = Path("scrub-terms.local.txt")
    if local.is_file():
        return local
    return None


def load_documents(files, ocr_mode):
    docs = []
    unsure = []
    findings = []
    ocr_states = []
    for path, rel in files:
        if path.stat().st_size > MAX_INPUT_BYTES:
            raise InputError("an input file is larger than 50 MB")
        if path.suffix.lower() in PDF_EXT:
            pages = extract_pdf_pages(path)
            _notes, status, page_findings = apply_ocr(path, pages, ocr_mode)
            ocr_states.append(status)
            for finding in page_findings:
                findings.append({**finding, "file": path.name})
            text = pdf_to_markdown(path.name, pages)
            docs.append({
                "rel": str(Path(rel).with_suffix(".md").as_posix()),
                "source_name": path.name,
                "text": text,
                "hits": [],
                "kind": "pdf",
            })
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeError as exc:
            raise InputError("an input file is not UTF-8 text") from exc
        unsure.extend(keyword_unsure(text, path.name))
        docs.append({
            "rel": rel,
            "source_name": path.name,
            "text": text,
            "hits": [],
            "kind": "text",
        })
    if not ocr_states:
        ocr_status = "n/a"
    elif "used" in ocr_states:
        ocr_status = "used"
    elif "not-installed" in ocr_states:
        ocr_status = "not-installed"
    elif "failed" in ocr_states:
        ocr_status = "failed"
    elif "not-run" in ocr_states:
        ocr_status = "not-run"
    elif "empty" in ocr_states:
        ocr_status = "empty"
    else:
        ocr_status = "not-needed"
    return docs, unsure, ocr_status, findings


def _model_url(base):
    safe = assert_loopback_endpoint(base)
    parts = urllib.parse.urlsplit(safe)
    path = parts.path or ""
    if path in ("", "/"):
        path = "/api/chat"
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def _model_payload(url, model, document):
    path = urllib.parse.urlsplit(url).path.rstrip("/")
    if path.endswith("/chat/completions"):
        return {
            "model": model,
            "messages": [
                {"role": "system", "content": MODEL_SYSTEM},
                {"role": "user", "content": document},
            ],
        }
    if path.endswith("/api/generate"):
        return {
            "model": model,
            "stream": False,
            "prompt": MODEL_SYSTEM + "\n\nDOCUMENT:\n" + document,
        }
    return {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": MODEL_SYSTEM},
            {"role": "user", "content": document},
        ],
    }


def _model_content(body):
    if isinstance(body, dict) and isinstance(body.get("message"), dict):
        return body["message"].get("content") or ""
    if isinstance(body, dict) and isinstance(body.get("response"), str):
        return body["response"]
    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return ""


def parse_model_content(content):
    text = (content or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    spans = data.get("spans") if isinstance(data, dict) else data
    if not isinstance(spans, list):
        return []
    clean = []
    for item in spans:
        if isinstance(item, dict) and isinstance(item.get("text"), str):
            clean.append({
                "category": str(item.get("category") or "").strip().lower(),
                "text": item.get("text"),
            })
    return clean


def local_model_spans(url, model, documents):
    """Ask a loopback model. Raises LocalEndpointError before any connection
    when the URL is not loopback. Other failures return status 'failed'
    and no spans. Document text is not printed.
    """
    endpoint = _model_url(url)
    opener = build_local_opener()
    found = []
    try:
        for document in documents:
            payload = _model_payload(endpoint, model, document)
            req = urllib.request.Request(
                endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                method="POST",
            )
            with opener.open(req, timeout=30) as resp:
                raw = resp.read(2_000_000)
            body = json.loads(raw.decode("utf-8", "replace"))
            found.append(parse_model_content(_model_content(body)))
    except LocalEndpointError:
        raise
    except Exception:
        return None, "failed"
    return found, "used"


def scrub_loaded(docs, terms, model_spans_by_doc, prior_unsure):
    unsure = list(prior_unsure)
    for index, doc in enumerate(docs):
        spans = []
        if model_spans_by_doc and index < len(model_spans_by_doc):
            spans = model_spans_by_doc[index] or []
        hits, model_unsure = collect_hits(doc["text"], terms, spans)
        doc["hits"] = hits
        for surface in model_unsure:
            unsure.append(
                f"{doc['source_name']}: local model is unsure (not replaced): {surface}"
            )
    entries = assign_stand_ins(docs)
    cleaned = []
    used = set()
    for doc in docs:
        rel = redact_rel(doc["rel"], entries)
        if rel in used:
            stem = Path(rel)
            rel = stem.with_name(stem.stem + "-2" + stem.suffix).as_posix()
        used.add(rel)
        text = apply_hits(doc["text"], doc["hits"])
        if doc["text"].endswith("\n") and not text.endswith("\n"):
            text += "\n"
        cleaned.append({"rel": rel, "text": text, "source_name": doc["source_name"]})
    return cleaned, entries, unsure


def scrub_text(text, terms=None, model_spans=None):
    """Scrub one string. Returns (cleaned_text, map_entries)."""
    doc = {"rel": "input.txt", "source_name": "input.txt", "text": text, "hits": [], "kind": "text"}
    cleaned, entries, _unsure = scrub_loaded([doc], terms or [], [model_spans or []], [])
    return cleaned[0]["text"], entries


def _ocr_review_label(status):
    return {
        "n/a": "n/a",
        "not-needed": "not-needed",
        "not-run": "not-run",
        "not-installed": "not-installed",
        "used": "used",
        "failed": "failed",
        "empty": "empty",
    }.get(status, status)


def cmd_scrub(args):
    try:
        terms_path = resolve_terms_path(args.inputs, args.terms, args.no_terms)
        terms = load_terms(terms_path) if terms_path else []
        files = collect_inputs(args.inputs, args.output)
        docs, unsure, ocr_status, findings = load_documents(files, "off" if args.no_ocr else "auto")
    except EncryptedPdfError:
        print("Encrypted PDF. Decrypt it on this machine and run the scrubber again.", file=sys.stderr)
        return 2
    except InputError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if terms_path:
        print(f"Using terms file ({len(terms)} terms).", file=sys.stderr)
    model_status = "off"
    model_spans = None
    if args.local_llm:
        try:
            model_spans, model_status = local_model_spans(
                args.local_llm,
                args.local_llm_model,
                [doc["text"] for doc in docs],
            )
        except LocalEndpointError:
            print(
                "Refusing local-model URL: the scrubber only contacts a loopback address.",
                file=sys.stderr,
            )
            return 2
        if model_status != "used":
            print("Local model was not used. Pattern rules only.", file=sys.stderr)
            model_spans = None
            model_status = "failed"
    cleaned, entries, unsure = scrub_loaded(docs, terms, model_spans, unsure)
    out = Path(args.output)
    cleaned_dir = out / "cleaned"
    for item in cleaned:
        write_text(cleaned_dir / item["rel"], item["text"])
    payload = {
        "version": 1,
        "note": "Local restore map. Do not commit. Do not send to a cloud model.",
        "entries": [
            {
                "stand_in": entry["stand_in"],
                "category": entry["category"],
                "canonical": entry["canonical"],
                "originals": entry["originals"],
                "count": entry["count"],
                "files": entry["files"],
            }
            for entry in entries
        ],
    }
    write_private(out / MAP_NAME, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    review = render_review(
        entries, unsure, len(cleaned), model_status, _ocr_review_label(ocr_status), findings,
    )
    write_private(out / REVIEW_NAME, review)
    unread = unread_page_keys(findings)
    write_private(out / PAGES_NAME, json.dumps({
        "version": 1,
        "unread": unread,
        "pages": [
            {
                "file": finding["file"],
                "page": finding["page"],
                "kind": finding["kind"],
                "unread": finding["unread"],
            }
            for finding in findings
        ],
    }, indent=2) + "\n")
    if ocr_status == "not-installed":
        print(
            "A PDF page had no embedded text. Local OCR is not installed. "
            "Optional and still local: tesseract-ocr and poppler-utils. "
            "Embedded text also works with poppler-utils or pypdf.",
            file=sys.stderr,
        )
    replacement_count = sum(entry["count"] for entry in entries)
    print(
        f"Scrubbed {len(cleaned)} files. Replacements: {replacement_count}. "
        f"Unsure: {len(unsure)}. Pages not fully read: {len(unread)}. "
        f"Local model: {model_status}."
    )
    print(f"Cleaned copy: {cleaned_dir}")
    print(f"Review (local, do not commit): {out / REVIEW_NAME}")
    print(f"Map (local, do not commit): {out / MAP_NAME}")
    print("Next: review the cleaned files, then approve the output directory.")
    return 0


def _cleaned_digest(cleaned_dir):
    digest = hashlib.sha256()
    files = sorted(p for p in Path(cleaned_dir).rglob("*") if p.is_file() and not p.is_symlink())
    names = []
    for path in files:
        rel = path.relative_to(cleaned_dir).as_posix()
        names.append(rel)
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest(), names


def parse_acknowledged_pages(values):
    keys = []
    for value in values or []:
        for part in str(value).split(","):
            part = part.strip()
            if not part:
                continue
            if not re.fullmatch(r".+:\d+", part):
                raise InputError("acknowledge a page as FILE:PAGE")
            if part not in keys:
                keys.append(part)
    return keys


def _load_unread_pages(root):
    path = Path(root) / PAGES_NAME
    if not path.is_file():
        raise InputError("page list is missing; run scrub again")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError("page list could not be read") from exc
    unread = payload.get("unread") if isinstance(payload, dict) else None
    if not isinstance(unread, list) or not all(isinstance(item, str) for item in unread):
        raise InputError("page list could not be read")
    return unread


def _missing_acks(unread, acknowledged):
    acked = set(acknowledged)
    return [key for key in unread if key not in acked]


def cmd_approve(args):
    root = Path(args.directory)
    cleaned = root / "cleaned"
    if not cleaned.is_dir():
        print("No cleaned directory to approve.", file=sys.stderr)
        return 2
    digest, names = _cleaned_digest(cleaned)
    if not names:
        print("No cleaned files to approve.", file=sys.stderr)
        return 2
    try:
        unread = _load_unread_pages(root)
        acknowledged = parse_acknowledged_pages(args.acknowledge_pages)
    except InputError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    missing = _missing_acks(unread, acknowledged)
    marker = root / APPROVAL_NAME
    if args.check:
        if not marker.is_file():
            print("Approval is missing.", file=sys.stderr)
            return 2
        try:
            saved = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            print("Approval marker could not be read.", file=sys.stderr)
            return 2
        saved_acks = saved.get("acknowledged_pages") or []
        if (
            saved.get("cleaned_sha256") != digest
            or saved.get("files") != names
            or _missing_acks(unread, saved_acks)
        ):
            print("Approval is stale. The cleaned files changed after approval.", file=sys.stderr)
            return 2
        print("Approval matches the cleaned copy.")
        return 0
    if missing:
        print("Refusing approval. These pages were not fully read:", file=sys.stderr)
        for key in missing:
            print(f"  {key}", file=sys.stderr)
        print(
            "Review them, then acknowledge each page:",
            file=sys.stderr,
        )
        print(
            "  python3 tools/scrub.py approve OUTPUT --acknowledge-pages FILE:PAGE",
            file=sys.stderr,
        )
        return 2
    payload = {
        "version": 1,
        "approved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "cleaned_sha256": digest,
        "files": names,
        "acknowledged_pages": acknowledged,
        "note": "Local approval. Intake should read only the cleaned directory. This is not a guarantee that every client detail was removed.",
    }
    write_private(marker, json.dumps(payload, indent=2) + "\n")
    print(f"Approved {len(names)} cleaned files.")
    if acknowledged:
        print(f"Acknowledged {len(acknowledged)} page(s) that were not fully read.")
    print(f"Intake should read only: {cleaned}")
    return 0


def cmd_restore(args):
    try:
        raw = Path(args.map).read_text(encoding="utf-8")
        payload = json.loads(raw)
        source = Path(args.source).read_text(encoding="utf-8-sig")
    except (OSError, json.JSONDecodeError):
        print("Could not read the answer file or the map.", file=sys.stderr)
        return 2
    entries = payload.get("entries") if isinstance(payload, dict) else None
    if not isinstance(entries, list):
        print("The map file has no entries.", file=sys.stderr)
        return 2
    ambiguous = any(isinstance(entry, dict) and price_is_ambiguous(entry) for entry in entries)
    restored = restore_text(source, [entry for entry in entries if isinstance(entry, dict)])
    write_private(args.output, restored)
    count = 0
    for entry in entries:
        if isinstance(entry, dict) and entry.get("stand_in") and not price_is_ambiguous(entry):
            count += len(re.findall(
                r"(?<!\w)" + re.escape(entry["stand_in"]) + r"(?!\w)",
                source,
            ))
    print(f"Restored {count} stand-ins.")
    if ambiguous:
        print("Left PRICE-REDACTED in place because more than one amount was scrubbed.", file=sys.stderr)
    print(f"Wrote {args.output}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    scrub = sub.add_parser("scrub", help="write a cleaned copy, a local review, and a restore map")
    scrub.add_argument("inputs", nargs="+", help="scope/drawing files, or a folder of them")
    scrub.add_argument("-o", "--output", required=True, help="directory for cleaned/, the map, and the review")
    scrub.add_argument("--terms", help="local terms file (category, then the term)")
    scrub.add_argument("--no-terms", action="store_true", help="do not load a terms file")
    scrub.add_argument("--local-llm", default="", help="Ollama-compatible base URL on localhost only")
    scrub.add_argument("--local-llm-model", default="llama3.2")
    scrub.add_argument("--no-ocr", action="store_true", help="do not run tesseract")
    scrub.set_defaults(func=cmd_scrub)

    restore = sub.add_parser("restore", help="put originals back into a local answer using the map")
    restore.add_argument("source", help="cleaned answer (text or markdown)")
    restore.add_argument("--map", required=True, help="scrub-map.json from scrub")
    restore.add_argument("-o", "--output", required=True)
    restore.set_defaults(func=cmd_restore)

    approve = sub.add_parser("approve", help="record that a person reviewed the cleaned copy")
    approve.add_argument("directory", help="scrub output directory")
    approve.add_argument("--check", action="store_true", help="exit 2 if the marker is missing or stale")
    approve.add_argument(
        "--acknowledge-pages",
        action="append",
        default=[],
        help="page that was not fully read, as FILE:PAGE (repeat for each page)",
    )
    approve.set_defaults(func=cmd_approve)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
