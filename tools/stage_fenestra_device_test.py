#!/usr/bin/env python3
"""Stage Fenestra device-test directories without writing a memory card.

The staging tree contains reviewed package identities, a neutral WAV format
probe, recovery inputs and a SAFE.FLAG. It does not mount, enumerate or write
any camera or removable card.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import struct
import wave
from pathlib import Path

from fenestra_device_preflight import PreflightError, inspect, sha256_file


STAGE1 = "1-base-04.16.p0"
STAGE2 = "2-combined-04.16.g1"
STAGE3 = "3-af-04.16.a1"
STAGE4 = "4-dynaf-04.16.d1"
RECOVERY_C311 = "recovery-c311"
RECOVERY_C312 = "recovery-c312"
SAFE_PROBE = "safe-probe"


def link_or_copy(source: Path, destination: Path) -> str:
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, destination)
        method = "hardlink"
    except OSError:
        shutil.copyfile(source, destination)
        method = "copy"
    if sha256_file(source) != sha256_file(destination):
        raise PreflightError(f"Staged file differs: {destination}")
    return method


def write_test_wav(path: Path) -> dict[str, object]:
    sample_rate = 48_000
    channels = 2
    duration_seconds = 0.10
    frames = int(sample_rate * duration_seconds)
    fade_frames = int(sample_rate * 0.005)
    amplitude = int(32767 * 0.25)
    samples = bytearray()
    for index in range(frames):
        envelope = 1.0
        if index < fade_frames:
            envelope = index / fade_frames
        elif index >= frames - fade_frames:
            envelope = (frames - index - 1) / fade_frames
        value = int(
            amplitude
            * envelope
            * math.sin(2.0 * math.pi * 440.0 * index / sample_rate)
        )
        samples.extend(struct.pack("<hh", value, value))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(channels)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(bytes(samples))
    return {
        "path": str(path),
        "sample_rate_hz": sample_rate,
        "channels": channels,
        "bits_per_sample": 16,
        "seconds": duration_seconds,
        "pcm_bytes": len(samples),
        "sha256": sha256_file(path),
        "purpose": "neutral card-WAV format and playback-path probe; not a meow",
    }


def stage(root: Path, output: Path) -> dict[str, object]:
    preflight = inspect(root)
    if output.exists():
        raise PreflightError(f"Staging output already exists: {output}")
    artifacts = preflight["artifacts"]
    output.mkdir(parents=True)

    base_dir = output / STAGE1
    combined_dir = output / STAGE2
    af_dir = output / STAGE3
    dynamic_dir = output / STAGE4
    recovery311_dir = output / RECOVERY_C311
    recovery312_dir = output / RECOVERY_C312
    safe_probe_dir = output / SAFE_PROBE
    for directory in (
        base_dir,
        combined_dir,
        af_dir,
        dynamic_dir,
        recovery311_dir,
        recovery312_dir,
        safe_probe_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)
    # Keep activation content out of the exact names the camera reads. The
    # first boot after an update must test the firmware image before any
    # card-configured extension is enabled.
    (base_dir / "FENESTRA.activate-later").mkdir()
    (combined_dir / "FENESTRA.activate-later").mkdir()
    (combined_dir / "CUSTOM_SOUND.activate-later").mkdir()
    (af_dir / "FENESTRA.activate-later").mkdir()
    (af_dir / "CUSTOM_SOUND.activate-later").mkdir()
    (dynamic_dir / "FENESTRA.activate-later").mkdir()
    (dynamic_dir / "CUSTOM_SOUND.activate-later").mkdir()

    base_method = link_or_copy(
        Path(artifacts["fenestra_base"]["path"]),
        base_dir / "Z_8_0416.bin",
    )
    combined_method = link_or_copy(
        Path(artifacts["combined"]["path"]),
        combined_dir / "Z_8_0416.bin",
    )
    af_method = link_or_copy(
        Path(artifacts["combined_af"]["path"]),
        af_dir / "Z_8_0416.bin",
    )
    dynamic_method = link_or_copy(
        Path(artifacts["dynamic_af"]["path"]),
        dynamic_dir / "Z_8_0416.bin",
    )
    recovery_methods = {
        "stock_c311": link_or_copy(
            Path(artifacts["stock_c311"]["path"]),
            recovery311_dir / "Z_8_0311.bin",
        ),
        "stock_c312": link_or_copy(
            Path(artifacts["stock_c312"]["path"]),
            recovery312_dir / "Z_8_0312.bin",
        ),
    }
    (safe_probe_dir / "SAFE.FLAG").write_bytes(b"")
    wav = write_test_wav(
        combined_dir / "CUSTOM_SOUND.activate-later" / "Z8TEST.WAV"
    )
    af_wav = write_test_wav(
        af_dir / "CUSTOM_SOUND.activate-later" / "Z8TEST.WAV"
    )
    dynamic_wav = write_test_wav(
        dynamic_dir / "CUSTOM_SOUND.activate-later" / "Z8TEST.WAV"
    )

    record = {
        "status": "STAGED_OFFLINE_NOT_WRITTEN_TO_CARD",
        "camera_model": "Nikon Z8",
        "device_write_authorized": False,
        "camera_access_performed": False,
        "removable_card_access_performed": False,
        "stages": {
            "base": {
                "directory": str(base_dir),
                "package": artifacts["fenestra_base"],
                "activation_folder": str(base_dir / "FENESTRA.activate-later"),
                "first_boot_mode": "no FENESTRA; card extension dormant",
                "link_method": base_method,
            },
            "combined": {
                "directory": str(combined_dir),
                "package": artifacts["combined"],
                "activation_folder": str(
                    combined_dir / "FENESTRA.activate-later"
                ),
                "first_boot_mode": "no FENESTRA or CUSTOM_SOUND",
                "custom_sound_probe": wav,
                "link_method": combined_method,
            },
            "af": {
                "directory": str(af_dir),
                "package": artifacts["combined_af"],
                "activation_folder": str(af_dir / "FENESTRA.activate-later"),
                "first_boot_mode": "no FENESTRA or CUSTOM_SOUND",
                "custom_sound_probe": af_wav,
                "link_method": af_method,
            },
            "dynamic_af": {
                "directory": str(dynamic_dir),
                "package": artifacts["dynamic_af"],
                "activation_folder": str(
                    dynamic_dir / "FENESTRA.activate-later"
                ),
                "first_boot_mode": "no FENESTRA or CUSTOM_SOUND",
                "custom_sound_probe": dynamic_wav,
                "link_method": dynamic_method,
            },
        },
        "recovery": {
            "stock_c311": {
                "directory": str(recovery311_dir),
                "package": artifacts["stock_c311"],
                "firmware_files_in_root": 1,
                "link_method": recovery_methods["stock_c311"],
            },
            "stock_c312": {
                "directory": str(recovery312_dir),
                "package": artifacts["stock_c312"],
                "firmware_files_in_root": 1,
                "link_method": recovery_methods["stock_c312"],
            },
            "safe_probe": {
                "directory": str(safe_probe_dir),
                "safe_flag": str(safe_probe_dir / "SAFE.FLAG"),
                "firmware_files_in_root": 0,
            },
            "link_methods": recovery_methods,
        },
        "before_any_device_action": [
            "explicitly authorize device and card writes",
            "back up card contents",
            "record current camera settings and firmware version",
            "set photo image area to FX",
            "keep the recovery card separate and untouched",
            "read DEVICE-TEST-PLAN.md and preserve stop conditions",
        ],
    }
    (output / "manifest.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (output / "README.md").write_text(
        "# Fenestra staged device test\n\n"
        "This directory tree was generated offline. No camera or removable card "
        "was accessed.\n\n"
        f"- `{STAGE1}/`: untouched Fenestra 04.16.p0 base. The first boot has "
        "no `FENESTRA/`; rename `FENESTRA.activate-later` only after the base "
        "boots twice.\n"
        f"- `{STAGE2}/`: NikoZ8S 04.16.g1 combination. The first boot has no "
        "`FENESTRA/` or `CUSTOM_SOUND/`; activate them only after the base "
        "boots. The neutral WAV probe is in `CUSTOM_SOUND.activate-later/`.\n"
        f"- `{STAGE3}/`: NikoZ8S 04.16.a1 combination with relocated "
        "single-point AF. Activate `FENESTRA.activate-later/` and "
        "`CUSTOM_SOUND.activate-later/` only after the bare image boots.\n"
        f"- `{STAGE4}/`: NikoZ8S 04.16.d1 dynamic-area AF candidate. Activate "
        "`FENESTRA.activate-later/` and `CUSTOM_SOUND.activate-later/` only "
        "after the bare image boots. Verify dynamic S/M/L frames and assist "
        "points alongside single-point AF.\n"
        f"- `{RECOVERY_C311}/`: one official C3.11 firmware file and nothing "
        "else in the root.\n"
        f"- `{RECOVERY_C312}/`: one official C3.12 firmware file and nothing "
        "else in the root.\n"
        f"- `{SAFE_PROBE}/`: only `SAFE.FLAG`; use it as a separate safety "
        "bypass probe, never combine recovery BIN files on this card.\n\n"
        "Do not copy anything to a card until the separate device-write gate "
        "is authorized. Never merge the stage directories on one card. The "
        "first boot after every update must use the safe, extension-free "
        "layout.\n",
        encoding="utf-8",
        newline="\n",
    )
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(r"D:/NIK"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    record = stage(args.root.resolve(), args.output.resolve())
    print(json.dumps(record, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (PreflightError, OSError, ValueError, json.JSONDecodeError) as error:
        raise SystemExit(f"ERROR: {error}")
