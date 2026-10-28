# Research scope

## Target

- Camera: Nikon Z8
- Firmware baseline: official C 3.12
- Primary work mode: offline static analysis
- Repository publication: research notes, reproducible assertions and safe tooling

## Active feature work

1. Trace the C 3.12 shutter-audio request and playback state machine.
2. Establish whether a natural-length 48 kHz stereo s16le sound can be submitted
   as one buffer or must use a verified descriptor sequence.
3. Select, validate and embed a user-approved "meow" sound candidate after an
   explicit choice.
4. Track the upstream RAW pre-capture implementation and validate version
   compatibility only when a concrete target build is requested.

## Exclusions

- No Nikon firmware binary is published by this repository.
- No modified firmware package is produced without a selected feature payload
  and a complete offline verification record.
- No camera flashing, card write or hardware access is implied by a successful
  static script or emulator run.

## Acceptance levels

| Level | Meaning |
|---|---|
| Static assertion | A fixed source hash, instruction sequence or data table matched the expected bytes |
| Independent model | A simulator or functional model reproduced a protocol behavior |
| Package verification | A locally generated package passed the documented structural checks |
| Camera acceptance | The owner explicitly ran the result on the target Z8 and recorded the observed behavior |

Each claim in project notes must name the level it has actually reached.
