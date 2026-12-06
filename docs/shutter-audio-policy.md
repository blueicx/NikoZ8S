# Shutter-audio policy

NikoZ8S will choose the custom shutter sound from the release mode and, for
continuous low/high, the selected frame rate.  The stock C 3.12 firmware does
not provide the requested policy: it checks only C15 for a different stock
sound bank and does not consult CL/CH speed.

## Static mode map

| Raw mode | UI mode | Evidence level | Rates or behavior |
|---:|---|---|---|
| 0 | CL | High-confidence static inference | 1, 2, 3, 4, 5, 6, 8, 10 fps |
| 1 | CH | High-confidence static inference | 10, 12, 15, 20 fps |
| 2 | S | High-confidence static inference | One frame |
| 3 | C30 | Pinned upstream physical-capture evidence | 30 fps |
| 4 | C120 | Pinned upstream source mapping | 120 fps |
| 5 | C60 | Pinned upstream source plus QEMU UI/stock-fallback evidence | 60 fps |
| 6 | C15 | Pinned upstream physical-capture evidence | 15 fps |

For modes 0 through 2, the inference follows the distinct firmware branches:
mode 0 consumes `ReleaseSpeedContLow`, mode 1 consumes
`ReleaseSpeedContHigh`, and mode 2 is the fixed single-shot branch without a
continuous-speed lookup.

For modes 3 through 6, C15 and C30 have public physical-capture evidence in the
pinned upstream record. C120 is established by the upstream source map. C60
has source, QEMU UI and stock-fallback evidence, but not the same public
physical-capture evidence as C15 and C30.

## Playback design

| Mode / speed | Playback class |
|---|---|
| S | Complete three-meow phrase, once |
| CL 1 fps | Compact phrase |
| CL 2-3 fps | One meow |
| CL 4-6 fps | One short meow |
| CL 8-10 fps | Short chirp |
| CH 10 fps | Chirp every frame |
| CH 12-20 fps | Chirp every second frame |
| C15 | Chirp every second frame |
| C30 | Chirp every third frame |
| C60 | Chirp every sixth frame |
| C120 | Chirp every twelfth frame |

The current duration budgets are 1.15 s for the S-only phrase, 0.806 s for the
CL 1 fps compact phrase, 0.31 s for the single meow, 0.15 s for the short
meow, and 0.05 s for the chirp. The scheduler windows for the first four
classes equal their PCM length. The chirp instead gets a 100 ms scheduler
window while its PCM ends after 50 ms, producing a 50 ms audible chirp and a
50 ms quiet gap at the maximum requested cadence. They are design limits rather
than approved final assets.

Fast continuous classes use a 100 ms minimum audible interval: CL 8-10, CH
10-20 and C15/C30/C60/C120. A request guard also stops a new buffer from
overlapping the current clip. This avoids relying on playback queue or
preemption behavior that the current analysis has not established.

C 3.12 already stores the current absolute playback end at `0xa03bc7018` and
the current sound ID at `0xa03bc700c`. The generated wrapper reads those stock
values instead of adding a persistent counter. If the selected sound ID changes,
the first request passes; within the same sound class, a new request is skipped
until the stored deadline. This naturally yields the requested per-speed
timing when capture frames arrive.

## Current status

Cat-recording selection is paused at the user's request. The active firmware
work retains only the technical card-WAV path and a neutral format probe.

- C 3.12 mode callback, GUI records, low/high speed tables and stock shutter
  selector: statically asserted.
- Continuous rates: taken from the firmware speed tables.
- Final timbre: not approved.
- The first three additive-synthesized timbres were rejected after user
  listening review because they were not recognizable or satisfying as a cat
  meow. They remain outside the repository as rejected revision history.
- Three replacement review families, each with all five policy-sized classes,
  and one 1.91 s natural-length reference have been derived from BigSoundBank
  #0098 (Joseph Sardin, CC0). They use real meows from the same cat, without
  time stretching or pitch shifting, and remain outside the firmware image.
- Replacement timbres remain pending explicit listening approval.
- PCM embedded in firmware: no.
- Candidate selector and 15 patch windows generated: yes.
- Modified upgrade package: no.
- Camera playback and continuous burst audio: not tested.

The offline assertion output records 63 instruction anchors and bounded
disassembly ranges. The host policy model, generated AArch64 block and
combined-loader audit pass 25 test cases, and `tools/validate_c0312_layout.py`
checks the exact C 3.12
component plus the 15 patch-window inputs. None of these results establishes
loader execution, camera acceptance, physical DAC format, speaker behavior or
queue semantics.
