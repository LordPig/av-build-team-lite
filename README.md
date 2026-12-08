# av-build-team

A trimmed demo of a bot workflow that takes an AV job from a drawing or a scope to a bill of materials, then to official manufacturer manuals, then to answers that cite those manuals.

Job bots stay in that job's folder. Shared advisors (Audio, Video, Network, Programming, CAD, and OEM Docs) keep no job memory.

Every guess names its basis (manufacturer docs, standards bodies, etc.), and with no source it says "no source, training only." `sample-job/` and `sample-oem-library/` are invented example data ("Example ... Co."), not a client, a site, or a real equipment list.

This copy keeps the framework, two mock tools, one fictional sample job, and the sample OEM library that job needs. The shared job rules, the master advisor prompt, the detailed bot instructions, and the skill procedures are short stubs. They are not the working text.

## Demo

Python 3, standard library only. Mock mode is the default: no API key and no network.

```bash
python3 -m unittest discover -s tests -v

mkdir -p out
python3 tools/scope_to_bom.py sample-job -o out/bom.csv
python3 tools/docs_lookup.py out/bom.csv \
  --index sample-oem-library/index.csv \
  --manifest out/docs-manifest.csv \
  --bom-out out/bom-with-docs.csv
```

You should see 12 BOM lines, then `8 found, 3 missing`:

- Example Video Co. EV-CAST1 (WP-01)
- Example Audio Co. EA-AMP2 (AMP-01)
- Example Control Co. EXC-TP10 (TP-01)

`out/bom-with-docs.csv` matches `sample-job/expected-bom.csv`. `out/docs-manifest.csv` matches `sample-job/expected-docs-manifest.csv`. `out/` is gitignored.

The same 12 lines are produced from the scope file alone. A `drawing-notes*.md` beside the scope is picked up automatically. `--drawing` sets the file, and `--no-drawing` skips it.

```bash
python3 tools/scope_to_bom.py sample-job/scope-sample-conference-room.md \
  --drawing sample-job/drawing-notes-sample-conference-room.md \
  -o out/bom.csv
```

Mock mode reads the equipment-schedule table, adds the drawing sheet to each `source_ref` when the notes name that tag, and adds owner-furnished devices that the scope names and the schedule omits. On this sample that added line is the video-call computer (tag, make, and model TBD, `docs_status` `n/a` after lookup). Unknown models stay TBD.

The scripts stop at the BOM and the docs manifest. Open questions, signal-flow notes, and cited answers are the bots' work. Compare a bot's run of this sample with `sample-job/expected-open-questions.md`, `sample-job/expected-signal-flow-notes.md`, and `sample-job/expected-qa.md`.

## How the bots hand off work

The user starts a job with the Setup Bot, then loads a drawing or a scope into that job's folder. Job Intake writes the BOM and hands the gear to Warehouse, the makes and models to Job Docs, and the paths to Audio Flow and Video Flow. Job Docs asks the shared OEM Docs library for official manuals, files them on the job, and tells the coordinator what is missing. The coordinator answers the user from the job files, with citations. Dotted arrows are optional questions to the shared advisors. Those advisors do not keep the job afterward.

```mermaid
flowchart TD
  U[User] -->|new job| S[Setup Bot]
  S -->|creates| JF[(Job folder)]
  S -->|creates team| JC[Job Coordinator]
  S --> JI[Job Intake]
  S --> JD[Job Docs]
  S --> JW[Job Warehouse]
  S --> AF[Audio Flow]
  S --> VF[Video Flow]

  U -->|loads drawing or scope| JF
  JF --> JI
  JI -->|BOM + rooms + open questions| JW
  JI -->|makes and models on BOM| JD
  JI -->|audio paths| AF
  JI -->|video paths| VF

  JD -->|request manuals for BOM models| OEM[OEM Docs - shared library]
  OEM -->|official manuals and spec sheets| JD
  JD -->|docs manifest + missing docs| JC

  AF -.->|general audio questions| MAE[Audio Engineer - master]
  VF -.->|general video questions| MVE[Video Engineer - master]
  JC -.->|network questions| MNE[Network Engineer - master]
  JC -.->|programming questions| MP[Programming - master]
  JI -.->|drawing questions| MCAD[CAD Bot - master]

  JC -->|status, answers with citations| U
```

The step-by-step overview, including BOM columns and the job-folder tree, is `docs/workflow.md`. Role descriptions are one paragraph each in `bots/`. The full isolation and citation rules, the master prompts, and the skill procedures are not in this demo.

## Who keeps memory

| Layer | Bots | Memory |
| --- | --- | --- |
| Setup | Setup Bot | None. It creates jobs and stops. |
| Job team, one per job | Job Coordinator, Job Intake, Job Docs, Job Warehouse, Audio Flow, Video Flow | That job's folder only |
| Small service job | One Service bot covering the job-team roles | That job's folder only |
| Shared advisors | Audio, Video, Network, Programming, CAD, OEM Docs | No job memory |

| Bot | File | What it owns |
| --- | --- | --- |
| Every job bot | `bots/_shared-job-rules.md` | Stub. The shared rules are not included. |
| Setup Bot | `bots/setup-bot.md` | Starts a job folder and its bot team. |
| Job Coordinator | `bots/job-coordinator.md` | Status, redlines, decisions, closeout. |
| Job Intake | `bots/job-intake.md` | Drawing or scope to BOM, rooms, signal-flow notes, open questions. |
| Job Docs | `bots/job-docs.md` | Manuals for this BOM, cited answers, system overview. |
| Job Warehouse | `bots/job-warehouse.md` | Inventory by tag, make, model, quantity, room, status. |
| Audio Flow | `bots/audio-flow.md` | Microphone to DSP or mixer to amplifier to speakers. |
| Video Flow | `bots/video-flow.md` | Source or camera to switcher to display. |
| Audio, Video, Network, Programming, CAD | `bots/master-advisor.md` | Stub. The master advisor prompt is not included. |
| OEM Docs | `bots/master-oem-docs.md` | Stub. The shared library prompt is not included. |

## Job isolation

One job, one folder, one team. A job bot reads that job's files and facts. A master advisor sees only the job facts the asking bot puts in the question, answers, and keeps nothing. Scopes, pricing, and client information stay in the job folder.

## Shape of a real install

The prompts and procedures for standing this up are not in this demo. The shape is:

1. Create the five specialty advisors and OEM Docs once. Leave their job memory off. Point OEM Docs at a library whose `index.csv` uses the columns in `sample-oem-library/README.md`. Store official manufacturer documents there, and keep scopes and client files out.
2. For each new job, the Setup Bot creates `<job-code>/` and the job bots. A small service job uses one Service bot in place of the six job bots. The shared advisors stay shared.
3. Load that job's drawings and scope, build the BOM, then ask that job's Docs bot for manuals for the makes and models on the BOM.
4. When you run a real job, put its files in that job's folder. Leave real names, prices, and gear lists out of `bots/`, `skills/`, and the OEM Docs library.

## Live mode

`--live` sends the scope text to an OpenAI-compatible chat API. The script reads `LLM_API_KEY`, `LLM_API_BASE`, and `LLM_MODEL` from the environment only. An empty `LLM_API_KEY` keeps mock mode. The key is not printed and not written into the BOM.

```bash
cp .env.example .env
# fill the three values in .env locally, then export them in your shell
python3 tools/scope_to_bom.py sample-job --live -o out/bom.csv
```

`.env` is gitignored. `.env.example` ships with empty values. Live output depends on the model. The checked sample result is the mock-mode run above.

## Layout

```
README.md
LICENSE
.env.example
bots/                    one-paragraph role descriptions; rules and master prompts are stubs
skills/                  stubs only; procedures are not included
sample-job/              EXAMPLE DATA: scope, drawing notes, expected outputs
sample-oem-library/      EXAMPLE DATA: invented manual excerpts and index.csv
tools/                   scope_to_bom.py, docs_lookup.py
tests/                   python3 -m unittest discover -s tests
docs/workflow.md         high-level workflow and the BOM schema
docs/rules.md            stub; the full rules are not included
```

## Privacy

This repository is the workflow demo. It holds short role descriptions, an invented sample job, and invented manual excerpts. Do not add a real client, job, company, person, email, phone, address, account, machine name, cloud-folder link, price, or real equipment list to the templates or the sample library.

## License

MIT. Copyright (c) 2026 mr-donnie-pig-legs. See `LICENSE`.
