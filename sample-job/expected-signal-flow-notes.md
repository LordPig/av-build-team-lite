# Signal-flow notes: Sample Conference Room (EXAMPLE DATA)

Produced by Job Intake, then owned by Audio Flow and Video Flow.

## Video paths (Video Flow)
| Path | From (tag, port) | Signal | To (tag, port) | Source |
|---|---|---|---|---|
| V1 | TB-HDMI-1 | HDMI | SW-01, input 1 | drawing notes, sheet EX-AV-02 |
| V2 | TB-HDMI-2 | HDMI | SW-01, input 2 | drawing notes, sheet EX-AV-02 |
| V3 | WP-01 | HDMI | SW-01, input 3 | drawing notes, sheet EX-AV-02 |
| V4 | CAM-01, HDMI out | HDMI | SW-01, input 4 | drawing notes, sheet EX-AV-02; EC-PTZ20 User Manual p. 6 |
| V5 | SW-01, output 1 | HDMI | DISP-01 | drawing notes, sheet EX-AV-02 |
| V6 | SW-01, output 2 | HDMI | Video-call computer | drawing notes, sheet EX-AV-02 |

## Audio paths (Audio Flow)
| Path | From (tag, port) | Signal | To (tag, port) | Source |
|---|---|---|---|---|
| A1 | MIC-01 | Digital audio link (proprietary) | DSP-01, input 1 | drawing notes, sheet EX-AV-02; EA-CEIL4 Install Guide p. 2 |
| A2 | MIC-02 | Digital audio link (proprietary) | DSP-01, input 2 | drawing notes, sheet EX-AV-02; EA-CEIL4 Install Guide p. 2 |
| A3 | DSP-01, output 1 | Analog line | AMP-01, input 1 | drawing notes, sheet EX-AV-02 |
| A4 | AMP-01 | 70V speaker line | SPK-01 to SPK-06 | drawing notes, sheet EX-AV-02 |
| A5 | DSP-01, USB | USB audio | Video-call computer | scope section 3 (not labeled on the drawing; see open questions) |

## Control / network
- TP-01 to NET-01 to CTL-01 over the control network (drawing notes, sheet EX-AV-02).
- CTL-01 controls DISP-01, SW-01, DSP-01, CAM-01 over the network (drawing notes, sheet EX-AV-02).
- Network addresses and switch ports: Not found in job docs.
