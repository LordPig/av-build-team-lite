# Scrub review (local only)

This file lists original client strings so a person can check the redaction.
Keep it on this machine. Do not commit it. Do not send it to a cloud model.
Do not paste it into chat.

Auto-redaction misses things. Logos, stamps, handwriting, and names that are
not in the terms list and not next to a label can pass through. Review every
cleaned file before approving it. Your employer's rules still apply.

Local model: off
OCR: not-run
Files: 3
Replacements: 35
Unsure: 2

## Replacements

| Stand-in | Category | Count | Originals | Files |
| --- | --- | --- | --- | --- |
| CLIENT-A | client | 4 | Example Holdings LLC; Example Holdings | scope-sample-conference-room.md, drawing-notes-sample-conference-room.md, drawing-sample-conference-room.pdf |
| CLIENT-B | client | 1 | Bright Sample | scope-sample-conference-room.md |
| PROJECT-1 | project | 3 | North Sample Tower AV Refresh | scope-sample-conference-room.md, drawing-notes-sample-conference-room.md, drawing-sample-conference-room.pdf |
| JOB-1 | job | 3 | EX-2026-0142 | scope-sample-conference-room.md, drawing-notes-sample-conference-room.md, drawing-sample-conference-room.pdf |
| JOB-2 | job | 3 | PO-88421 | scope-sample-conference-room.md, drawing-notes-sample-conference-room.md, drawing-sample-conference-room.pdf |
| SITE-1 | site | 3 | North Sample Tower | scope-sample-conference-room.md, drawing-notes-sample-conference-room.md, drawing-sample-conference-room.pdf |
| ADDRESS-1 | address | 3 | 123 Sample St, Suite 400, Sample City, EX 00000 | scope-sample-conference-room.md, drawing-notes-sample-conference-room.md, drawing-sample-conference-room.pdf |
| PERSON-1 | person | 2 | Jordan Example | scope-sample-conference-room.md, drawing-sample-conference-room.pdf |
| EMAIL-1 | email | 3 | jordan.example@example.com | scope-sample-conference-room.md, drawing-notes-sample-conference-room.md, drawing-sample-conference-room.pdf |
| PHONE-1 | phone | 3 | (555) 555-0100 | scope-sample-conference-room.md, drawing-notes-sample-conference-room.md, drawing-sample-conference-room.pdf |
| PERSON-2 | person | 1 | Avery Sample | scope-sample-conference-room.md |
| EMAIL-2 | email | 1 | avery.sample@example.com | scope-sample-conference-room.md |
| PHONE-2 | phone | 1 | 555-0101 | scope-sample-conference-room.md |
| PRICE-REDACTED | price | 2 | $48,500.00 | scope-sample-conference-room.md, drawing-sample-conference-room.pdf |
| PERSON-3 | person | 2 | Casey Example | drawing-notes-sample-conference-room.md, drawing-sample-conference-room.pdf |

## Unsure

- drawing-notes-sample-conference-room.md line 56: possible logo, stamp, seal, signature, or handwriting; not read
- drawing-sample-conference-room.pdf page 2: embedded image, no text. OCR was not run. Logos, stamps, seals, and handwriting on this page were not read.

## Next

Read the files in `cleaned/`. Then, from the repo root:

```
python3 tools/scrub.py approve OUTPUT_DIR
```

Point intake at `OUTPUT_DIR/cleaned` only. Restore a later answer locally with:

```
python3 tools/scrub.py restore ANSWER --map OUTPUT_DIR/scrub-map.json -o RESTORED
```
