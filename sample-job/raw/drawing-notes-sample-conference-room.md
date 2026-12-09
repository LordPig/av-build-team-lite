# Drawing notes: Sample Conference Room (EXAMPLE DATA)

> EXAMPLE DATA. A text stand-in for a CAD drawing set, with a fictional title
> block added so the scrubber demo has fictional details to try to replace.
> A person still has to review the result. Sheet names below
> are invented. A real intake would read a PDF and fall back to OCR for pages
> with little text.

## Title block (fictional)

| Field | Value |
| --- | --- |
| Client | Example Holdings LLC |
| Project | North Sample Tower AV Refresh |
| Site | North Sample Tower |
| Address | 123 Sample St, Suite 400, Sample City, EX 00000 |
| Drawn by | Casey Example |
| Job No | EX-2026-0142 |
| PO | PO-88421 |
| Email | jordan.example@example.com |
| Phone | (555) 555-0100 |

## Sheets in this (fictional) set
- EX-AV-01 Sample Conference Room Plan
- EX-AV-02 Sample Conference Room Signal Flow and Rack Elevation

## EX-AV-01 Sample Conference Room Plan
- DISP-01 on the front wall, centered.
- CAM-01 directly above DISP-01.
- MIC-01 and MIC-02 in the ceiling over the conference table.
- SPK-01 to SPK-06 in the ceiling, three per side of the table.
- Two HDMI table inputs on the conference table (TB-HDMI-1, TB-HDMI-2).
- TP-01 on the conference table.
- Rack "RACK-A" in the storage closet.

## EX-AV-02 Sample Conference Room Signal Flow and Rack Elevation
Rack RACK-A, top to bottom (drawn rack units):
1. NET-01 network switch
2. SW-01 presentation switcher
3. DSP-01 DSP
4. AMP-01 amplifier
5. CTL-01 control processor

Signal flow (as drawn):
- TB-HDMI-1 and TB-HDMI-2 -> SW-01 inputs 1 and 2 (HDMI)
- WP-01 -> SW-01 input 3 (HDMI)
- CAM-01 -> SW-01 input 4 (HDMI)
- SW-01 output 1 -> DISP-01 (HDMI)
- SW-01 output 2 -> video-call computer (HDMI)
- MIC-01, MIC-02 -> DSP-01 inputs 1 and 2
- DSP-01 output 1 -> AMP-01 input 1
- AMP-01 -> SPK-01 to SPK-06 (70V speaker line)
- DSP-01 USB -> video-call computer
- TP-01 -> NET-01 (network) -> CTL-01
- CTL-01 controls DISP-01, SW-01, DSP-01, CAM-01 (network)

A company stamp and handwritten initials sit in the title-block corner. This text stand-in cannot read them.
