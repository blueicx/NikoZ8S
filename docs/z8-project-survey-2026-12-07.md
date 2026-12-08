# Nikon Z8 project merger survey

Date: 2026-12-08

## Result

No newly found project can be copied into the current `04.16.a1` package as a
direct, conflict-free patch. The current package already contains the practical
features from most of the active Z8 projects. Three projects remain relevant:

1. **South-Bridge dynamic-area AF S/M/L** is the best additive candidate. It is
   real-camera verified as a Fenestra runtime module, but `04.16.a1` uses the
   Pure EL1 build with no module loader. A static relocation and hook port is
   required.
2. **Negative Auto** is a separate, MIT-licensed in-camera film inversion
   workflow. It targets a Fenestra V71.7-r7 SDK build and cannot be installed
   into the current Pure EL1 package.
3. **NijiN** contains several different pre-capture and menu experiments, but
   its main line is explicitly marked do-not-flash after a real boot-loop
   incident. It also overlaps a large amount of the current Fenestra/NFP code.

GoldJohnKing, PIPA12344's NikonFirmwarePatch fork, South-Bridge card WAV and
RdWing/WonderLantern/YCX81 QEMU material add no new camera feature to `a1` in
their current form. Nikon-Pill and the Rust builder are front ends rather than
additional firmware features.

## Project matrix

| Project | Latest observed revision | License | What is new | Merger decision |
|---|---|---|---|---|
| [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch) | `8ef50cbc30fce8a0633eed94e04a4a051d036e07` | GPL-3.0-only | Open-gate N-RAW, ProRes/H.265, Log, HEIF/crops, pixel shift, RAW pre-capture | Already included through Fenestra r31 |
| [YCX81/fenestra-z8](https://github.com/YCX81/fenestra-z8) | `ee81d1801940205261907556d4a2089361e65a97` | CC BY-NC-SA 4.0 plus photography exception | r31 Pure EL1 native feature set; latest commit changes English documentation/screenshots only | Current base |
| [South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection) | `b1abf5553aa2d175ad3d76609f8cd19e3aa5c63b` | GPL-3.0 | Single-point AF is integrated; dynamic-area S/M/L remains module-only | Static port candidate |
| [Ackermancxy/z8-negative-auto](https://github.com/Ackermancxy/z8-negative-auto) | `0f0373b68719043be81b532b93d35d98f31efdfb` | MIT source; SDK remains CC BY-NC-SA | Film-base sampling, negative inversion, 3D LUT generation/preview, JPEG crop and LUT manager | Additive, but requires a Fenestra SDK build or a native Pure EL1 port |
| [A2Sumie/NijiN](https://github.com/A2Sumie/NijiN) | `c2b5a75cd902f18c86c57b7b4e0e56dd1e1805a6` | GPL-3.0-only | Alternative pre-capture pipeline, empty custom menu group, NEF preview/metadata experiments, bit-depth groundwork | Do not merge; unsafe and heavily conflicting |
| [GoldJohnKing/NikonFirmwarePatch](https://github.com/GoldJohnKing/NikonFirmwarePatch) | `7e479dd43d54b191b23277a39ac5b19fc12276ae` | GPL-3.0-only | NFP v0.5.1 plus video orientation, card WAV and single-point AF | Duplicate: `a1` covers all three additions |
| [PIPA12344/NikonFirmwarePatch-04.18](https://github.com/PIPA12344/NikonFirmwarePatch-04.18) | `13952fb00616f99e0d7b14daf2e20ffe21ad5732` | GPL-3.0 family | Custom Log View Assist and staged WAV import on an older NFP base | Superseded by NFP v0.5.1 and the integrated card-WAV layer |
| [PIPA12344/Fenestra-Z8-C311-source](https://github.com/PIPA12344/Fenestra-Z8-C311-source) | `4bc6bd13b9d8d56f480e88c074cb572ea909726f` | CC BY-NC-SA 4.0 plus exceptions | Fenestra SDK, native WLM source and eight module releases | Different base architecture; current Pure EL1 cannot load the modules |
| [South-Bridge/z8-custom-shutter-sound](https://github.com/South-Bridge/z8-custom-shutter-sound) | `6bfbb01c95859d490e1135e7d2927a2fbc619642` | MIT | Replaces embedded PCM banks | Card WAV is already safer and more flexible; embedded audio remains outside current scope |
| [PIPA12344/z8-card-wav](https://github.com/PIPA12344/z8-card-wav) | `48921d3da85ca92f1bd78b60e0393e4ff212832c` | GPL-3.0 family | Standalone card WAV toolkit | Already represented by the integrated card-WAV layer |
| [xyl-g/Nikon-Pill](https://github.com/xyl-g/Nikon-Pill) | `353046005ff448bf65e8a769f3e377bcd4684759` | GPL-3.0 | SwiftUI/WinUI/Rust build front end for NFP and Fenestra | UI/tooling only; no new camera feature |
| [icxnc1/nikon-z8-rust-builder](https://github.com/icxnc1/nikon-z8-rust-builder) | `ef4ea743aa9f78f6ccf2ffe42342d78a055562b5` | GPL-3.0-only | Native NFP builder; Night RAW/HDR research | Night modes are not implemented in installable firmware |
| [WonderLantern/z8-qemu](https://github.com/WonderLantern/z8-qemu) | `d50b07dbaeebae45b2cff936e5bfcd85251ac1fd` | external project terms | Host-side Z8 model | Verification tool, never a camera package |
| [YCX81/z8-qemu](https://github.com/YCX81/z8-qemu) | `d371ead7b3804a90342a6b57bc5bc3d55124ab62` | external project terms | Whole-guest and raw/live-view models; latest commit changes English documentation/screenshots only | Host-side verification only |
| [RdWing/z8-qemu](https://github.com/RdWing/z8-qemu) | `d50b07dbaeebae45b2cff936e5bfcd85251ac1fd` | external project terms | Audio/descriptor/emulation research | Host-side reference only |
| [WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30) | `4a1cf2db97dbd764cacf6a391b78cc603cbf70ba` | project terms | Adds a Z30 C 1.20 card Mod SDK, Core API, Crash-Loop Guard and USB Mod sync; the Gyro reference path is unchanged | Architecture reference only: Z30/Zfc/Z50-specific, not a direct Z8 firmware merge |
| [xtresno/z8-wifi-drop](https://github.com/xtresno/z8-wifi-drop) | `42f8e782e1da5bb71a2491ae2e006bfae1a943dd` | repository terms | Wi-Fi photo download to a computer | External utility; no firmware merge |
| [Ivan-mato/nikon-z8-halfpress-raw-precapture](https://github.com/Ivan-mato/nikon-z8-halfpress-raw-precapture) | `205fd05f9ebae87c6171d756f358f81ad949b6c2` | repository terms | QEMU-only half-press NEF prototype | Subsumed by the NFP pre-capture group and unverified on hardware |

## 2026-12-08 upstream refresh

- `YCX81/fenestra-z8` moved from `a2bd99b` to `ee81d18`. The only change is
  English README/docs screenshots plus their inventory entries; no
  camera-side build or payload file changed.
- `YCX81/z8-qemu` moved from `34f6977` to `d371ead`. The only change is
  English documentation/screenshots and publication-audit metadata; no QEMU
  model or host binary is packaged.
- `WonderLantern/wonder-lantern-z30` moved from `53fb37d` to `4a1cf2d`.
  It adds a Z30 C 1.20 card-side Core API/Mod SDK, Crash-Loop Guard,
  declarative menus, USB Mod transfer and a regression runner. The architecture
  document explicitly targets Z30/Zfc/Z50, and `docs/gyro-evr.md` is unchanged.
  This is useful design evidence for future card-side modularization, not a
  binary or patch set that can be overlaid on Z8 C 3.11 Pure EL1.
- South-Bridge AF, NikonFirmwarePatch and RdWing `z8-qemu` remained at their
  reviewed commits.

The existing g1/a1/d1 package hashes remain valid because the two YCX81 updates
do not change package-producing code. The build wrappers now pin the new
docs-only commits so a clean checkout passes the reviewed-source gate.

## Dynamic-area AF port

The experimental module is:

- `af_detect-dynmode-v10.wlm`
- 12,346 bytes
- SHA-256
  `3e16bfa60050d183f14b7912776cdf4cedfcabfcf06742ab477ff682ffd62d4b`
- Real-camera verified by its author for dynamic S/M/L while preserving the
  native dynamic AF frame and assist points

The supplied file is a version-4 Fenestra container around a `WLMNAT1` image,
while `04.16.a1` intentionally has no Fenestra core or `.wlm` loader. The
container was decoded into 14 LZSS sections (`0x4e78` loaded bytes) and 23
four-byte patch records.

`04.16.d1` now implements the bounded Pure EL1 port:

- D1-D6 accept Dynamic-area AF mode 2 at the publish, valid-type, request and
  flags gates;
- a 192-byte display-append fragment is relocated to `0x401dca20`;
- the native dynamic frame and assist points remain in the original state path;
- kind-7 detection records are appended through the stock list builder
  `0x403805bc` and common tail `0x40380574`.

The unresolved D7 forced-seed write and module-only seed-injection hook remain
excluded. Whole-guest QEMU and physical S/M/L, AF-ON timing, persistence and
L-box granularity still require acceptance.

## NijiN overlap audit

The current `a1` EG differs from stock in 2,326,580 bytes over the original EG
length. Comparing NijiN's declared code and patch windows against those already
changed bytes produced:

| NijiN area | Overlap with current `a1` |
|---|---:|
| `precapture` code and patch windows | 21,292 bytes |
| `precapture` code cave `0x40960000..0x40970000` | 21,248 bytes |
| `opengate` code and patch windows | 4,446 bytes |
| `opengate` code cave `0x4096f000..0x40977000` | 4,434 bytes |
| `menuh` tables and patch windows | 46,221 bytes |
| shared loader window around `0x1024d8c` | 8 bytes |

The overlap is structural: NijiN supplies another implementation of the same
pre-capture, open-gate, menu and loader regions already owned by Fenestra/NFP.
Copying its extra lens/metadata or menu code would still require a new relocation
map and a new regression suite. The project also reports a V10 real-camera boot
loop caused by a settings-table count overrun; later builds remain experimental.

## Fenestra module projects

Negative Auto and the eight PIPA WLM releases depend on a Fenestra SDK runtime.
Dynamic-area AF has been ported to the native d1 line, while the original v4
module remains SDK-dependent. The current r31 Pure EL1 design intentionally removed the
module loader and its 200 KiB static RX region. Copying a `.wlm` file to the card
therefore has no effect.

There are two valid future lines:

- port a selected module's mechanism into native Pure EL1 code;
- maintain a separate Fenestra SDK/plugin package, then rebuild the selected
  AF, WAV, orientation and LUT functionality against that core.

Mixing files between those lines can start the camera with an incompatible
module target and is not supported.

## Existing features covered by `04.16.a1`

- Four NFP v0.5.1 feature groups
- Live Photo, FilmSim/HDF, dynamic grain, 3D LUT and C64 slots
- Portrait-video orientation and persistence
- Native S&Q and read-only USB PTP diagnostics
- Card WAV shutter audio with staged import verification
- Single-point AF subject detection
- Guarded stock-Gyro affine-matrix gain

This is why GoldJohnKing's video-orientation/card-WAV/AF additions and PIPA's
eight-WLM feature set do not add a new installable feature to `a1` in their
current form.

## Recommended order

1. Port dynamic-area AF S/M/L into a new Pure EL1 candidate while preserving
   `04.16.a1` as the regression baseline.
2. If Negative Auto is wanted, keep it as a separate Fenestra SDK/plugin line
   until its JPEG/LUT workflow has whole-guest and camera acceptance.
3. Do not merge NijiN until its boot-loop root cause work is complete and a
   fresh hardware baseline exists.
4. Treat Night RAW/HDR and external Wi-Fi transfer projects as separate tools,
   not firmware features.

All conclusions are offline. No camera, card or updater was accessed for this
survey.
