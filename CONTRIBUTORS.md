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
| [@XinmiaoZhao](https://github.com/XinmiaoZhao) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch), reviewed at `8ef50cbc30fce8a0633eed94e04a4a051d036e07` | Four firmware feature groups, RAW pre-capture compatibility target, patching workflow, package-integrity boundaries and recovery documentation |
| [@RdWing](https://github.com/RdWing) | [z8-qemu](https://github.com/RdWing/z8-qemu), reviewed at `d50b07dbaeebae45b2cff936e5bfcd85251ac1fd` | Z8 emulation, audio TX descriptor behavior and offline validation environment |
| [@WonderLantern](https://github.com/WonderLantern) | [wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30), reviewed at `53fb37ddf25782304e59ebaaa471198460cca1a2`; [z9-qemu](https://github.com/WonderLantern/z9-qemu) and [z7-qemu](https://github.com/WonderLantern/z7-qemu) | Gyro e-VR design reference, upstream camera models, emulator infrastructure and protocol references |
| [@YCX81](https://github.com/YCX81) | [Fenestra for Z8](https://github.com/YCX81/fenestra-z8), reviewed at `a2bd99b4fb63e370a127e4b5fc690d20d4239420`; [z8-qemu branch](https://github.com/YCX81/z8-qemu), reviewed at `34f6977ecfac3ceb642caff4dc927b695c2854a5` | Camera-side Pure EL1 overlay, native S&Q, Live Photo, portrait/video layout fixes, offline builder and whole-guest verification |
| [@South-Bridge](https://github.com/South-Bridge) | [Z8 single-point subject detection](https://github.com/South-Bridge/z8-single-point-subject-detection), reviewed at `b1abf5553aa2d175ad3d76609f8cd19e3aa5c63b`; card-WAV shutter sound port | v36-lite AF core/arena/patch recipes, dynamic-area research and card-WAV implementation used as separately licensed upstream components |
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

## Additional projects reviewed

The following authors were reviewed for the 2026-12-07 merger survey but no
code has been imported from them in this repository:

| Author or project | Reviewed work |
|---|---|
| [@A2Sumie](https://github.com/A2Sumie) | NijiN alternative Z8 C3.11 toolchain |
| [@Ackermancxy](https://github.com/Ackermancxy) | Negative Auto Fenestra module |
| [@GoldJohnKing](https://github.com/GoldJohnKing) | NikonFirmwarePatch fork with orientation, WAV and AF additions |
| [@PIPA12344](https://github.com/PIPA12344) | Fenestra Z8 WLM source, NFP Log/WAV fork and standalone card-WAV work |
| [@xyl-g](https://github.com/xyl-g) | Nikon-Pill native desktop builder |
| [@icxnc1](https://github.com/icxnc1) | Rust builder and Night RAW/HDR research |
