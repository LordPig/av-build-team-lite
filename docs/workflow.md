# Workflow

How the bot team takes one AV job from a drawing or a scope to a BOM, then to official manuals, then to cited answers.

**EXAMPLE DATA.** The worked example in `sample-job/` and `sample-oem-library/` is invented.

This page is the overview. The shared job rules, the master advisor prompt, and the skill procedures are not included in this demo. `bots/` holds a one-paragraph description of each role. `docs/rules.md`, `bots/master-advisor.md`, `bots/master-oem-docs.md`, and `skills/` are stubs.

## Step 0: Setup (Setup Bot)

The Setup Bot confirms the job type before it creates anything: a full install (a team of bots) or a small service job (one Service bot). It then creates the job folder and the job bots, and asks the user to load drawings and the scope.

Create this tree inside the job folder:

```
<job-code>/
  01-intake/cad/            drawings the user loads
  01-intake/scope/          scope documents the user loads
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

## Step 1: Intake, drawing or scope to BOM (Job Intake)

Job Intake reads new drawings and scope documents one file at a time, records rooms, device tags, cable callouts, and exclusions, and writes the BOM plus open questions. An unknown model is TBD. It then hands the BOM to Job Warehouse, the makes and models to Job Docs, audio paths to Audio Flow, and video paths to Video Flow.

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

`tools/scope_to_bom.py` is a mock of the BOM half of this step. It reads a Markdown equipment schedule and, when drawing notes are available, the sheet id for each tag. It also adds owner-furnished devices named in the scope and missing from the schedule, with make and model TBD. It does not OCR a PDF, and it does not write the open-question or signal-flow files.

## Step 2: Docs lookup for the BOM (Job Docs and OEM Docs)

1. Job Docs reads the BOM and lists unique make and model pairs.
2. For each pair it checks `03-oem-docs/` and asks OEM Docs for the official manuals, spec sheets, install and programming guides, and manufacturer CAD.
3. OEM Docs searches `index.csv`. It returns the matches, or it says the document is not in the library and which document to get from the manufacturer's official site. A sibling-model document is labeled as a sibling. A detail taken from a sibling is a guess.
4. Job Docs saves files in `03-oem-docs/<model>/` (CAD in `03-oem-docs/<model>/cad/`) and writes `03-oem-docs/docs-manifest.csv` with columns `make`, `model`, `tags`, `status`, `document_title`, `library_file`, `note`.
5. Job Docs sets `docs_status` on the BOM and sends the missing-docs list to the Job Coordinator.

OEM Docs stores manufacturer documents only. It holds no job memory. The sample library's result is `sample-job/expected-docs-manifest.csv`: 8 models found, 3 missing (EV-CAST1, EA-AMP2, EXC-TP10).

`tools/docs_lookup.py` is the mock of this step. It joins the BOM to an index and writes the manifest and an updated BOM.

## Step 3: Answers with citations

The user asks a device question. The coordinator posts an answer from the job files, labeled, and asks the owner bot to verify. Job Docs answers manual and spec questions from the documents found in step 2 and cites document plus page.

Job facts (which port, which address, which cable) come from this job's documents. If they are absent, say "Not found in job docs" and log the gap. Do not fill it in.

A statement the documents do not support is labeled as a guess that names its basis (manufacturer docs, standards bodies, etc.). With no source it says "no source, training only." The full citation rules are not included in this demo.

The sample questions and the answers a careful Docs bot gives are `sample-job/expected-qa.md` (EXAMPLE DATA).

A master advisor may answer a general question. The job bot includes the job facts the advisor needs. The advisor does not retain them and does not edit job files. The advisor prompt is not included in this demo.

## Step 4: System overview and closeout

- Job Docs drafts `system-overview.md` once the scope, drawings, and manuals are in: what the system does, then one block per device, with every claim labeled. The matching master reviews its section. The coordinator keeps the file current.
- An optional rack install guide can be drafted for the user to review. Nothing goes out until the user signs off. That procedure is not included in this demo.
- Closeout: redline package, end-of-job report, and `job-record.md`. Retire the job bots after the user confirms.
