# Sample job (EXAMPLE DATA)

Every file in this folder is invented. The room, the gear, the sheet numbers, and the quantities are fictional. `raw/` adds fictional client details (Example Holdings, 123 Sample St, 555-01xx numbers, example.com emails) so the scrubber has something to try to replace. A person still has to review the result. Nothing here is a real client, a real site, a real price, or a real equipment list.

| File | What it is |
|---|---|
| `scope-sample-conference-room.md` | Invented scope with an equipment schedule (already clean) |
| `drawing-notes-sample-conference-room.md` | Text stand-in for drawing sheets EX-AV-01 and EX-AV-02 |
| `raw/` | Fictional "before" scope, drawing notes, title-block PDF, and terms list |
| `ocr-scan/` | Image-only scan of that title block, with a fake logo and stamp |
| `expected-scrubbed/` | Cleaned copy and review the scrubber should write from `raw/` |
| `expected-bom.csv` | BOM a careful Job Intake should write (12 lines) |
| `expected-open-questions.md` | Gaps intake should flag |
| `expected-signal-flow-notes.md` | Audio and video paths, each with a source |
| `expected-docs-manifest.csv` | Docs lookup: 8 models found, 3 missing |
| `expected-qa.md` | Seven questions with VERIFIED, Not found in job docs, and GUESS answers |

`expected-bom.csv` and `expected-docs-manifest.csv` are also the files the mock-mode tools should match. See the quick start in the repo README.
