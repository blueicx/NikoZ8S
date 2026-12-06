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
RECOVERY = "recovery"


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
    recovery_dir = output / RECOVERY
    for directory in (base_dir, combined_dir, af_dir, recovery_dir):
        directory.mkdir(parents=True, exist_ok=True)
    (base_dir / "FENESTRA").mkdir()
    (combined_dir / "FENESTRA").mkdir()
    (combined_dir / "CUSTOM_SOUND").mkdir()
    (af_dir / "FENESTRA").mkdir()
    (af_dir / "CUSTOM_SOUND").mkdir()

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
    recovery_methods = {
        "stock_c311": link_or_copy(
            Path(artifacts["stock_c311"]["path"]),
            recovery_dir / "Z_8_0311.bin",
        ),
        "stock_c312": link_or_copy(
            Path(artifacts["stock_c312"]["path"]),
            recovery_dir / "Z_8_0312.bin",
        ),
    }
    (recovery_dir / "SAFE.FLAG").write_bytes(b"")
    wav = write_test_wav(combined_dir / "CUSTOM_SOUND" / "Z8TEST.WAV")
    af_wav = write_test_wav(af_dir / "CUSTOM_SOUND" / "Z8TEST.WAV")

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
                "activation_folder": str(base_dir / "FENESTRA"),
                "link_method": base_method,
            },
            "combined": {
                "directory": str(combined_dir),
                "package": artifacts["combined"],
                "activation_folder": str(combined_dir / "FENESTRA"),
                "custom_sound_probe": wav,
                "link_method": combined_method,
            },
            "af": {
                "directory": str(af_dir),
                "package": artifacts["combined_af"],
                "activation_folder": str(af_dir / "FENESTRA"),
                "custom_sound_probe": af_wav,
                "link_method": af_method,
            },
        },
        "recovery": {
            "directory": str(recovery_dir),
            "stock_c311": artifacts["stock_c311"],
            "stock_c312": artifacts["stock_c312"],
            "safe_flag": str(recovery_dir / "SAFE.FLAG"),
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
        f"- `{STAGE1}/`: untouched Fenestra 04.16.p0 base and empty "
        "`FENESTRA/` activation folder.\n"
        f"- `{STAGE2}/`: NikoZ8S 04.16.g1 combination, empty `FENESTRA/`, "
        "and `CUSTOM_SOUND/Z8TEST.WAV` neutral 48 kHz stereo s16le probe.\n"
        f"- `{STAGE3}/`: NikoZ8S 04.16.a1 combination with relocated "
        "single-point AF and the same neutral WAV probe.\n"
        f"- `{RECOVERY}/`: official C3.11/C3.12 inputs and `SAFE.FLAG`.\n\n"
        "Do not copy anything to a card until the separate device-write gate "
        "is authorized. Never merge the stage directories on one card.\n",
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
