# Nikon Z8 pre-flash qualification and recovery

Updated: 2026-12-07

## Direct answer

Firmware can be tested substantially before a camera is modified, but there is
no offline test that proves Nikon's updater will accept it or that the camera
will boot safely. The useful levels are:

| Level | What it tests | What it cannot prove |
|---|---|---|
| Deterministic package build | Exact input, patch windows, module sizes, CRC and readback | Updater acceptance or runtime safety |
| Static AArch64 analysis | Branch targets, relocated references, memory and table ownership | Scheduling, DMA, cache, real firmware services |
| Instruction-level Unicorn | Actual hook instructions with modelled arguments and fallbacks | Boot flow, persistent settings, media paths |
| Bounded ARM/I-O regression | Card-WAV parsing, import, allocation and restore behavior | Physical card, native audio device and sustained bursts |
| Whole-guest QEMU | Application boot, menus, card files, input and power transitions on a model | Boot ROM, flash write, updater, CMOS/ISP, thermal and electrical faults |
| Physical Nikon Z8 | The only evidence for update acceptance and hardware behavior | Long-term reliability without repeated testing |

The current `04.16.d1` candidate passes the first four levels for the recorded
scope. `camera_verified=false` and `full_qemu=false` remain authoritative.

## Whole-guest QEMU

The YCX81 QEMU project says it supports Linux, WSL2 and macOS; native Windows is
not supported. This host has no `qemu-system-aarch64` build, so the current
Windows-only session cannot run the whole guest. The pinned YCX81 source commit
also has a
[red source-only CI run](https://github.com/YCX81/z8-qemu/actions/runs/47343844733)
caused by a reviewed-manifest mismatch, so the current tree must not be
described as whole-guest verified.

On a suitable disposable Linux environment, run this sequence:

1. Build the exact pinned QEMU version and run its firmware-free machine checks.
2. Boot the official C 3.11 MAIN baseline.
3. Boot Fenestra `04.16.p0`.
4. Boot `04.16.g1`.
5. Boot `04.16.a1`.
6. Boot `04.16.d1`.
7. For each image, use a new output directory and record the exact command,
   image hash, screenshot, guest log and unknown-MMIO/panic counters.
8. Exercise version display, photo/video menus, native S&Q, Live Photo, 3D LUT,
   C64, card WAV, AF, Gyro, safe bypass, standby and cold boot.
9. Inject malformed/missing card files and force allocation/I-O failure paths.
10. Stop on any panic, unknown register, repeated reset, broken menu or persistent
   state corruption.

The repository now provides the repeatable runner
[`tools/run_qemu_preflash_gate.py`](../tools/run_qemu_preflash_gate.py), with
the setup and evidence layout in
[`qemu-preflash-gate.md`](qemu-preflash-gate.md). It derives a simulation-only
MAIN from each reviewed package, checks the exact MAIN hash and runs the same
stock -> p0 -> g1 -> a1 -> d1 sequence. Each custom stage also checks blank-card,
`SAFE.FLAG` and active-card behavior through the upstream Lab API.

On native Windows, use `--prepare-only` to verify and stage the QEMU inputs.
The full run remains unavailable until Linux, WSL2 or macOS is available.

QEMU still does not write to the camera's real boot flash and cannot validate
Nikon's updater. A green QEMU run lowers risk; it does not supply a warranty.

## Pre-flash safety

The strongest physical safeguard is a sacrificial Z8 that is not needed for
production. For a sole camera these measures reduce risk but cannot make the
operation reversible:

- Back up all cards, presets and camera settings. Record the starting firmware
  version and exact candidate SHA-256.
- Format a test card in the camera while it still runs a known-good firmware.
  Put exactly one `Z_8_####.bin` in the card root.
- Keep separate recovery cards containing only official C 3.11 or C 3.12.
- Use a fully charged genuine Nikon battery or the supported Z8 AC adapter.
- Use a body cap or a supported Z-mount NIKKOR lens. Remove third-party lenses
  and adapters for the update.
- Insert the test card in the primary slot and leave the second card slot empty
  for the first test.
- Set photo image area to `FX` before testing or restoring official firmware.
- Remove `FENESTRA/`, `CUSTOM_SOUND/` and custom config files for the first boot
  after every update. Verify that the bare image reaches the menu twice before
  activating card extensions.
- Never power off, remove the card, press controls, change lenses or disconnect
  power during the update.
- Do not use USB or an attached accessory during the update.
- If the camera is not already on official C 3.11, first install and verify the
  exact official C 3.11 package. A refusal or unstable boot stops the sequence
  before any custom image is tried.
- Test in order: official C 3.11, upstream `04.16.p0`, then g1, a1 and d1. One
  failed gate stops the sequence.

## `SAFE.FLAG` limits

Fenestra's `SAFE.FLAG` at card root or inside `FENESTRA/` bypasses extensions
that depend on card configuration. It does not uninstall the modified firmware,
revert unconditional AArch64 patches, or recover a firmware that crashes before
reading the card. AF, Gyro and merged hook code remain in the image.

`SAFE.FLAG` is useful for isolating a card-configuration or module problem. It
is not a rollback mechanism.

## Recovery decision tree

### 1. Camera reaches the firmware-menu/update screen

This is the recoverable software case:

1. Stop testing and preserve the card contents.
2. Power off and use a freshly formatted recovery card containing only the
   official C 3.12 package, or the previously known-good official C 3.11 package.
3. Ensure image area is `FX`, a genuine charged battery is installed, and no
   unsupported lens/adapter is attached.
4. Run Nikon's normal firmware update, then verify the version page, live view
   and one test photo.

The Z8 supports downgrade and same-version reinstall only while its updater can
start.

### 2. Camera boots but a card extension/configuration is broken

Try, one at a time:

1. no card;
2. a blank card with no `FENESTRA/`;
3. a card containing `SAFE.FLAG`;
4. for a known custom-crop boot issue, switch to video mode and restore the
   photo image area or custom setting to its stock value;
5. reset all camera settings if the menu remains stable;
6. restore official firmware.

Do not repeatedly power-cycle or reflash while behavior is changing.

### 3. Camera powers on but never reaches the menu/updater

No independently verified public Z8 button combination, USB rescue utility or
service mode is currently available. Fenestra's USB update helper drives
Nikon updater routines inside an already running firmware; it cannot run when
application initialization fails. Nikon's official instructions use a memory
card and explicitly state that a camera-to-USB firmware update is not the normal
supported path.

Stop, preserve the failure video and card, and contact Nikon-authorized service.
Documented Z8 failures that never reached the updater required board-level repair
in the public reports reviewed for this project.

### 4. Camera does not power on

Do not keep inserting questionable cards or repeatedly flashing. Preserve the
body, card and exact test record and use Nikon service. There is no proven
user-side recovery from an incomplete or corrupted boot flash.

## Current recommendation

Do not present `04.16.d1` as ready for physical installation until a real
whole-guest QEMU run passes or the user explicitly accepts that the current
qualification is only `STATIC_AND_PACKAGE_ONLY`.

The first device test should use the untouched Fenestra `04.16.p0` base with
extension-free first boot. Keep g1, a1 and d1 as separate later stages.

## References

- [Nikon Z8 C 3.12 download and update instructions](https://downloadcenter.nikonimglib.com/en/download/fw/608.html)
- [Nikon Japan: Z8 update methods and USB limitation](https://nij.nikon.com/support/faq/products/article?articleNo=000066732)
- [Fenestra module/runtime boundaries](https://github.com/YCX81/fenestra-z8/blob/ee81d1801940205261907556d4a2089361e65a97/docs/architecture.md)
- [YCX81 z8-qemu build requirements](https://github.com/YCX81/z8-qemu/blob/d371ead7b3804a90342a6b57bc5bc3d55124ab62/docs/build.md)
- [NijiN V10 boot-loop post-mortem](https://github.com/A2Sumie/NijiN/blob/c2b5a75cd902f18c86c57b7b4e0e56dd1e1805a6/docs/risks.md)
