# Scrub review (local only)

This file lists what the scrubber found and what it did not fully read.
It helps remove client details. It does not remove everything.
Keep it on this machine. Do not commit it. Do not send it to a cloud model.
Do not paste it into chat.

A person has to review every cleaned file and every page below before
approving. Names that are not in the terms list and not next to a label
can pass through. Your employer's rules still apply.

Local model: off
OCR: not-run
Files: 3
Replacements: 35
Unsure: 1
Pages not fully read: 1

## Pages

Image-only regions, logos, stamps, and title blocks, with page numbers.
A page that was not fully read blocks approve until it is acknowledged.

| File | Page | Kind | Status | Detail |
| --- | --- | --- | --- | --- |
| drawing-sample-conference-room.pdf | 1 | title block | listed | Title-block labels were found in embedded text. |
| drawing-sample-conference-room.pdf | 2 | image-only region | not fully read | No embedded text. OCR was not run. Logos, stamps, and handwriting in the image were not read. |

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

- drawing-notes-sample-conference-room.md line 57: possible logo, stamp, seal, signature, or handwriting; not read

## Next

Read the files in `cleaned/` and the pages above. A person has to do this.
The scrubber only helps remove client details; it does not remove everything.

```
python3 tools/scrub.py approve OUTPUT_DIR
```

approve refuses until each page that was not fully read is named:

```
python3 tools/scrub.py approve OUTPUT_DIR --acknowledge-pages drawing-sample-conference-room.pdf:2
```

Point intake at `OUTPUT_DIR/cleaned` only. Restore a later answer locally with:

```
python3 tools/scrub.py restore ANSWER --map OUTPUT_DIR/scrub-map.json -o RESTORED
```
