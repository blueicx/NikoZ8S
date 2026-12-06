# Nikon Z8 offline delivery matrix

## Purpose

The project maintains separate firmware lines because the official base and
the available patch recipes differ. Package hashes, code addresses, feature
sets and validation evidence from one line must not be reused as evidence for
another.

Every package below is an offline candidate. None has been accepted or tested
on a physical camera.

## Current delivery lines

| Line | Base | Identity | Local package | SHA-256 | Included | Not included |
|---|---|---|---|---|---|---|
| Latest-firmware Gyro-only | official Nikon C 3.12 | stock public version preserved | `work/z8-c0311-gyro/output-c312-gyro/Z_8_0312.bin` | `3d10b09eb7c6fd7b86dc3d7d376febdad5b40c0b6f6ebedfa2630f8f3e415d64` | guarded stock Gyro affine-matrix gain | NFP groups, Fenestra, card WAV, AF |
| Classic 04.52 maximum | official Nikon C 3.11 | `04.52.z2` | `work/z8-c0311-gyro/output-integrated/gyro-meow-full-final/Z_8_0452.bin` | `566a17b50c2796ccba638e08376ea47f899871e9f6cb565f034fcdfc027035b6` | all four NFP groups, single-point AF, card WAV, Gyro | Fenestra Live Photo, FilmSim/HDF, 3D LUT, C64, portrait fixes, native S&Q |
| Fenestra r31 + Gyro / WAV | official Nikon C 3.11 | `04.16.g1` | `work/z8-fenestra-r31/output-niko-r31-ycx81-profile-final-v2/Z_8_0416.bin` | `761c97a82f5ae8b0f008a584b95802cfbd58e3766961cf9ccf57dcf6d5777d71` | all four relocated NFP groups, Live Photo, FilmSim/HDF/grain, 3D LUT, C64, portrait OSD/histogram, native S&Q, USB PTP, card WAV, Gyro | single-point AF |

The C 3.11 Fenestra base is:

`work/z8-fenestra-r31/from-stock/Z_8_0416.bin`

- Golden SHA-256:
  `f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5`
- Internal baseline: `04.16.p0`
- Purpose: isolate an upstream Fenestra failure from NikoZ8S card-WAV and Gyro
  changes during staged physical testing.

## Choosing a line

Use the **C 3.12 Gyro-only line** when the highest priority is staying on the
latest official public firmware and changing only the stock geometry handoff.

Use the **classic 04.52 line** when single-point AF is required together with the
four NFP feature groups, card WAV and Gyro.

Use the **Fenestra `04.16.g1` line** when the priority is the broader camera-side
feature set: Live Photo, FilmSim/HDF/grain, 3D LUT, C64, portrait fixes, native
S&Q and USB diagnostics. Single-point AF remains excluded because its current
core and text dispatcher have 8,001 blocking overlap bytes after identity
exclusions. A zeroed 32 KiB linker tail at `0x401da000..0x401e2000` can hold
the 9,152-byte core and arena pair, and constant-shift relocation preserves
their 65/432 internal PC-relative displacements. The old-address hooks, entry
patches and shared bridge contracts still require retargeting and multi-way
tests.

## Evidence boundaries

- The C 3.12 line proves its own package, CRC, anchors and Gyro hook under the
  C 3.12 layout. It does not make the C 3.11 NFP recipes C 3.12-compatible.
- The C 3.11 NFP and Fenestra lines preserve the five-module package structure
  and pass their own offline checks. They do not prove update acceptance or
  device boot.
- Static package verification and Unicorn execution do not prove same-frame
  Gyro-to-H.265 routing, recorded-pixel change, DAC gain or physical stability.
- `YCX81/z8-qemu` is a host-side verification reference. It is not a firmware
  component and `full_qemu=false` applies to the NikoZ8S combined candidate.
- The three real-cat review families are not embedded in any package. Final
  shutter timbre remains unapproved.

## Device-test order for the Fenestra line

1. Retain untouched official C 3.11 and C 3.12 recovery packages.
2. Set the photo image area to FX before any stock rollback attempt.
3. Record current camera settings, card state and installed version.
4. Test the untouched Fenestra `04.16.p0` base first.
5. Confirm no-card, no-`FENESTRA/` and `SAFE.FLAG` safe bypass modes.
6. Continue only when the base boots, records, decodes and persists settings.
7. Test the NikoZ8S `04.16.g1` combination with stock A–E sounds first.
8. Test a generated PCM tone, then the approved real-cat family.
9. Compare Fenestra-base and combined Gyro clips using the same motion,
   exposure, focal length and encoding settings.

The generated operational checklist is
[`DEVICE-TEST-PLAN.md`](../../work/z8-fenestra-r31/DEVICE-TEST-PLAN.md) in the
local workspace. The sanitized public summary is
[`c0311-fenestra-device-preflight.json`](../reports/c0311-fenestra-device-preflight.json).

## Hardware acceptance levels

| Level | Evidence | Current state |
|---|---|---|
| package integrity | hashes, CRCs, package readback | pass for generated candidates |
| local code behavior | instruction assertions, host models, Unicorn tests | pass for recorded scopes |
| whole-guest simulation | upstream Fenestra/QEMU flows | r31 upstream base reported pass; NikoZ8S combination not run |
| supplier acceptance | Z8 updater accepts package | not tested |
| physical boot and feature test | camera evidence | not tested |
| release acceptance | repeated physical regression and recovery | not tested |

No row may be promoted to `camera_verified=true` without a recorded physical
device result.
