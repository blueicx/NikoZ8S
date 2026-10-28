# Contributors and upstream credits

This file separates work published in NikoZ8S from the public research that
informed it. Credits here do not imply endorsement, shared repository
ownership, or authorship of unrelated work.

## NikoZ8S

| Contributor | Scope |
|---|---|
| [@blueicx](https://github.com/blueicx) | Project maintenance, Nikon Z8 C 3.12 research, offline tooling, integration and validation planning |

## Upstream and reference contributors

| Contributor or organization | Referenced work | What was used as a reference |
|---|---|---|
| [@XinmiaoZhao](https://github.com/XinmiaoZhao) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch), reviewed at `1a60fc00ff082b6ccc346db0df626662308b3974` | RAW pre-capture compatibility target, patching workflow, package-integrity boundaries and recovery documentation |
| [@RdWing](https://github.com/RdWing) | [z8-qemu](https://github.com/RdWing/z8-qemu), reviewed at `9881d71053dacadbb81d2b352533ccf6a52cd604` | Z8 emulation, audio TX descriptor behavior and offline validation environment |
| [@WonderLantern](https://github.com/WonderLantern) | [z9-qemu](https://github.com/WonderLantern/z9-qemu) and [z7-qemu](https://github.com/WonderLantern/z7-qemu) | Upstream camera models, emulator infrastructure and protocol references |
| [@simeonpilgrim](https://github.com/simeonpilgrim) | [nikon-firmware-tools](https://github.com/simeonpilgrim/nikon-firmware-tools) | Public documentation of Nikon firmware-package formats |
| [LibRaw LLC and Dave Coffin](https://github.com/LibRaw/LibRaw) | LibRaw Nikon decoder | Nikon RAW format references used by the wider emulator research chain |
| [Capstone project](https://github.com/capstone-engine/capstone) | Capstone disassembler | Offline ARM64/AArch64 instruction inspection |
| [QEMU project](https://www.qemu.org/) | QEMU and the QEMU plugin API | Emulator infrastructure used by the referenced camera-model projects |

## Attribution boundaries

- NikoZ8S does not redistribute the source or binaries of the projects above
  unless a file explicitly says otherwise.
- The credits above do not grant rights to Nikon firmware or proprietary data.
- External contributors retain copyright in their own work.
- If code is copied or adapted from an external project in the future, the
  source commit, original notice and applicable license will be recorded next
  to that code.
