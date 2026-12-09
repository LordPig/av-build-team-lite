# Workflow

How the bot team takes one AV job from a drawing or a scope to a BOM, then to official manuals, then to cited answers.

**EXAMPLE DATA.** The worked example in `sample-job/` and `sample-oem-library/` is invented.

This page is the overview. The shared job rules, the master advisor prompt, and the skill procedures are not included in this demo. `bots/` holds a one-paragraph description of each role. `docs/rules.md`, `bots/master-advisor.md`, `bots/master-oem-docs.md`, and `skills/` are stubs.

## Step 0: Scrub client data on your machine (before intake)

Do this before a cloud model, a bot, or a synced job folder sees a drawing or a scope. `tools/scrub.py` runs on the owner's machine and helps remove client details. It does not remove everything. A person has to review the result. The default path is offline: no API key and no network. A local model is optional and is refused unless the URL is a loopback address (`localhost`, `127.0.0.0/8`, or `::1`). Redirects and proxy settings are not followed.

1. Keep raw drawing PDFs and the scope outside this repo, or in `raw-local/` or `jobs/` (both gitignored).
2. Run the scrubber. It writes a cleaned copy, a review, and a restore map. The map and the review list the original strings, are mode `0600`, and are gitignored by name (`scrub-map.json`, `scrub-review.md`). They are not printed.
3. A person reads the review and every cleaned file. The review lists image-only regions, logos, stamps, and title blocks with page numbers. Automatic redaction misses unlabeled names, logos, stamps, and handwriting.
4. Approve with `tools/scrub.py approve`. If a page was not fully read, approve refuses until that page is named with `--acknowledge-pages FILE:PAGE`. If the cleaned files change later, `approve --check` fails until they are approved again.
5. Copy only `cleaned/` into the job folder (`01-intake/scope/` and `01-intake/cad/`). Leave the raw files, the map, and the review on this machine.
6. Intake and every later step use that cleaned copy only.

Markdown and plain text need the standard library only. Drawing PDFs use embedded text when the file has it. Optional and still local: `poppler-utils` (`pdftotext`) or `pip install pypdf` for embedded text, and `tesseract-ocr` plus `poppler-utils` for scanned pages. The tool does not install packages. Encrypted PDFs are refused. Images are not copied into the cleaned file.

A `terms.txt` in the input folder is loaded automatically (category, then the term). Real names belong in `scrub-terms.local.txt`, which is gitignored. `--no-terms` uses patterns only. `--local-llm http://127.0.0.1:11434` asks an Ollama-compatible server on that machine; any other host is refused.

On the fictional sample (`--no-ocr` keeps the checked output stable; omit it when Tesseract is installed):

```bash
python3 tools/scrub.py scrub sample-job/raw -o out/scrubbed --no-ocr
python3 tools/scrub.py approve out/scrubbed \
  --acknowledge-pages drawing-sample-conference-room.pdf:2
python3 tools/scope_to_bom.py out/scrubbed/cleaned -o out/bom.csv
```

Page 2 of that sample PDF is an image and has no embedded text, so it has to be named. A separate scanned page, with a fake logo and a fake stamp and no embedded text, is `sample-job/ocr-scan/drawing-scan-sample-conference-room.pdf`. OCR can read the title block on that page and still miss the logo and the stamp. Those pages stay unapproved until they are named.

That intake still writes 12 BOM lines. The cleaned files and the fictional review are `sample-job/expected-scrubbed/`. Stand-ins for details the tool found look like `CLIENT-A`, `SITE-1`, `PERSON-1`, `ADDRESS-1`, `JOB-1`, and `PRICE-REDACTED`. The same original always gets the same stand-in. `Example Holdings` and `Example Holdings LLC` share `CLIENT-A`. Every dollar amount becomes `PRICE-REDACTED`, and restore will not guess which amount to put back when more than one was hidden.

To put names back into a later answer, on this machine:

```bash
python3 tools/scrub.py restore answer.md --map out/scrubbed/scrub-map.json -o out/answer-restored.md
```

Limits: the scrubber helps remove client details and can miss things. It does not clear every client detail. Human review is required, including an explicit acknowledgement of every page that was not fully read. The owner's employer rules still apply. This tool does not replace them, and it cannot stop someone from uploading the raw file anyway.

## Step 1: Setup (Setup Bot)

The Setup Bot confirms the job type before it creates anything: a full install (a team of bots) or a small service job (one Service bot). It then creates the job folder and the job bots, and asks the user to load the approved cleaned copy from step 0, not the raw files.

Create this tree inside the job folder:

```
<job-code>/
  01-intake/cad/            cleaned drawings only
  01-intake/scope/          cleaned scope only
  02-processed/             BOM (equipment-list), rooms, signal-flow notes, open questions
  03-oem-docs/              official manuals and spec sheets for this job's BOM
    docs-manifest.csv       make, model, tags, status, document, file, note
  04-inventory/             inventory by tag
  05-signal-flow/           audio-flow.md, video-flow.md
  06-configs/               device config and backup files the user loads
  07-closeout/              closeout and completion reports
  08-network/               IP table, switch exports, scans the user loads
  09-photos/                00-inbox, daily-reports, install, programming
  redlines.md               field changes reported by the user
  decisions.md              facts the user settles in chat
  system-overview.md        the bots' understanding of the system
  job-record.md             written at closeout so a future bot can pick the job up
```

Full install: Job Coordinator, Job Intake, Job Docs, Job Warehouse, Audio Flow, Video Flow. Service job: one Service bot that covers intake, configs, the IP table, redlines, and closeout. Prefix every name with the job code.

The shared advisors already exist. Setup does not create a new Audio Engineer, Video Engineer, Network Engineer, Programming advisor, CAD Bot, or OEM Docs bot per job.

Storage is the job folder: a directory on disk, or a cloud folder the user already uses. This template names no account and no link.

## Step 2: Intake, drawing or scope to BOM (Job Intake)

Job Intake reads the cleaned drawings and scope from step 0, one file at a time. It does not read the raw client files. It records rooms, device tags, cable callouts, and exclusions, and writes the BOM plus open questions. An unknown model is TBD. It then hands the BOM to Job Warehouse, the makes and models to Job Docs, audio paths to Audio Flow, and video paths to Video Flow.

### BOM schema (`02-processed/equipment-list`)

| Column | Meaning | Example (EXAMPLE DATA) |
| --- | --- | --- |
| line | Running number | 6 |
| tag | Device tag or tags from the drawing or scope | DSP-01 |
| category | audio, video, control, or network | audio |
| description | Plain description | DSP with AEC |
| make | Manufacturer, or TBD | Example Audio Co. |
| model | Model, or TBD. Never a guessed model | EA-DSP8 |
| quantity | Count, or TBD | 1 |
| room | Room name | Sample Conference Room |
| provided_by | Contractor, Owner furnished, or TBD | Contractor |
| source_ref | File plus section or sheet | scope section 8 table row DSP-01; drawing EX-AV-02 |
| docs_status | not requested, found, missing, or n/a (Job Docs sets this) | found |
| notes | Free text | |

There is no pricing column.

On the sample job a careful intake produces `sample-job/expected-bom.csv` (12 lines: 11 scheduled items, plus the owner-furnished video-call computer as TBD), `sample-job/expected-open-questions.md`, and `sample-job/expected-signal-flow-notes.md`.

`tools/scope_to_bom.py` is a mock of the BOM half of this step. Point it at the cleaned copy, not the raw files. It reads a Markdown equipment schedule and, when drawing notes are available, the sheet id for each tag. It also adds owner-furnished devices named in the scope and missing from the schedule, with make and model TBD. It does not OCR a PDF (step 0 does, when the optional tools are installed), and it does not write the open-question or signal-flow files.

## Step 3: Docs lookup for the BOM (Job Docs and OEM Docs)

1. Job Docs reads the BOM and lists unique make and model pairs.
2. For each pair it checks `03-oem-docs/` and asks OEM Docs for the official manuals, spec sheets, install and programming guides, and manufacturer CAD.
3. OEM Docs searches `index.csv`. It returns the matches, or it says the document is not in the library and which document to get from the manufacturer's official site. A sibling-model document is labeled as a sibling. A detail taken from a sibling is a guess.
4. Job Docs saves files in `03-oem-docs/<model>/` (CAD in `03-oem-docs/<model>/cad/`) and writes `03-oem-docs/docs-manifest.csv` with columns `make`, `model`, `tags`, `status`, `document_title`, `library_file`, `note`.
5. Job Docs sets `docs_status` on the BOM and sends the missing-docs list to the Job Coordinator.

OEM Docs stores manufacturer documents only. It holds no job memory. The sample library's result is `sample-job/expected-docs-manifest.csv`: 8 models found, 3 missing (EV-CAST1, EA-AMP2, EXC-TP10).

`tools/docs_lookup.py` is the mock of this step. It joins the BOM to an index and writes the manifest and an updated BOM.

## Step 4: Answers with citations

The user asks a device question. The coordinator posts an answer from the job files, labeled, and asks the owner bot to verify. Job Docs answers manual and spec questions from the documents found in step 3 and cites document plus page.

Job facts (which port, which address, which cable) come from this job's documents. If they are absent, say "Not found in job docs" and log the gap. Do not fill it in.

A statement the documents do not support is labeled as a guess that names its basis (manufacturer docs, standards bodies, etc.). With no source it says "no source, training only." The full citation rules are not included in this demo.

The sample questions and the answers a careful Docs bot gives are `sample-job/expected-qa.md` (EXAMPLE DATA).

A master advisor may answer a general question. The job bot includes the job facts the advisor needs. The advisor does not retain them and does not edit job files. The advisor prompt is not included in this demo.

## Step 5: System overview and closeout

- Job Docs drafts `system-overview.md` once the scope, drawings, and manuals are in: what the system does, then one block per device, with every claim labeled. The matching master reviews its section. The coordinator keeps the file current.
- An optional rack install guide can be drafted for the user to review. Nothing goes out until the user signs off. That procedure is not included in this demo.
- Closeout: redline package, end-of-job report, and `job-record.md`. Retire the job bots after the user confirms.
