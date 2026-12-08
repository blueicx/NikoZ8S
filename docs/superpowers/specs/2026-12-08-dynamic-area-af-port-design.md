# Dynamic-area AF Pure EL1 port

## Intent

Extend the existing `04.16.a1` single-point AF candidate with subject
detection for Dynamic-area AF S/M/L while retaining the native dynamic AF
frame and assist points.

The upstream proof is South-Bridge's `af_detect-dynmode-v10.wlm`, SHA-256
`3e16bfa60050d183f14b7912776cdf4cedfcabfcf06742ab477ff682ffd62d4b`.
It is a Fenestra v4 card module and cannot run on the r31 Pure EL1 image.

## Confirmed upstream contract

- The v4 outer container embeds one `WLMNAT1` native image.
- The native image is built from 14 LZSS-compressed sections and expands to
  `0x4e78` bytes.
- Its patch table contains 23 four-byte records.
- The dynamic display append fragment is at native-image offset
  `0x2b5c..0x2c94`.
- The fragment reads detection count `R+0x324`, calls the stock list builder
  at `0x403805bc`, temporarily sets `R+0x14` to 5, emits record kind 7, and
  returns through the stock common tail `0x40380574`.

## Proposed implementation

Keep `04.16.a1` as the baseline and add only the behavior supported by the
dynamic module:

- apply D1, D2 and D3 so the three detection publish masks accept mode 2;
- apply D4 and D5 so the AF-23 valid-type and request gates accept mode 2;
- apply D6 so the AF-14 flags merge propagates the dynamic candidate;
- replace only the `0x40380470` tail of the native dynamic handler with a
  relocated display-append fragment;
- place the fragment at `0x401dca20`, inside the verified zero tail after the
  existing AF core, arena and text dispatcher.

The candidate deliberately excludes:

- D7 at `0x40e2f7d8`, whose necessity is unresolved upstream;
- the module-only seed hook at `0x40db0b74`;
- module debug writes to Fenestra-private telemetry addresses;
- the module's alternate single-point producer and state patches, because
  `04.16.a1` already contains the physically verified v36-lite behavior.

## Hook behavior

For a zero detection count, reproduce the original state mapping:

- group kind 6;
- dynamic S -> subtype 1;
- dynamic M -> subtype 2;
- dynamic L -> subtype 3;
- unknown state -> subtype 0.

For a nonzero count:

1. save `R+0x14`;
2. set it to 5;
3. call `0x403805bc(R, current_count, 7, out)`;
4. restore `R+0x14`;
5. update the returned count, group kind 7 and subtype;
6. continue through `0x40380574`.

## Safety boundaries

- The candidate remains `camera_verified=false`.
- Static package checks and Unicorn hook execution do not prove the dynamic
  detection box, assist-point coexistence, persistence or AF reliability.
- The whole-guest QEMU gate remains mandatory before physical device writes.
- The L-size face-level box remains an upstream open issue.
