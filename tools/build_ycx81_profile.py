#!/usr/bin/env python3
"""Build the pinned YCX81 Fenestra r31 profile with NikoZ8S additions.

The camera-side code comes from YCX81/fenestra-z8. YCX81/z8-qemu remains a
separate host-side verification environment and is never written into an
update package. This wrapper performs offline source checks, invokes the
existing Fenestra/NikoZ8S builders, writes provenance, verifies the result and
creates the distributable ZIP.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Iterable


FENESTRA_REPO = Path("external/fenestra-z8")
FENESTRA_COMMIT = "a2bd99b4fb63e370a127e4b5fc690d20d4239420"
QEMU_REPO = Path("external/YCX81-z8-qemu")
QEMU_COMMIT = "34f6977ecfac3ceb642caff4dc927b695c2854a5"
FENESTRA_BUILDER = FENESTRA_REPO / "research/z8-live/nfp-builder"
NIKO_BUILD = Path("work/z8-fenestra-r31/build_niko_fenestra_c311.py")
NIKO_VERIFY = Path("work/z8-fenestra-r31/verify_niko_fenestra_c311.py")
CARD_TOOLKIT = Path(
    "work/z8-c0311-gyro/Z8_4.52V3功能打包工具/toolkit"
)
VENDORED_PY = Path("work/z8-c0311-gyro/py")
SUPPORT_PY = Path("tools/python")
DEFAULT_STOCK = Path("work/z8-c0311-raw-pre/evidence/Z_8_0311.bin")
OUTPUT_NAME = "Z_8_0416.bin"
OUTPUT_IDENTITY = "04.16.g1"

CAMERA_FEATURES = (
    "NikonFirmwarePatch v0.5.1: video-recording",
    "NikonFirmwarePatch v0.5.1: log-colour",
    "NikonFirmwarePatch v0.5.1: still-photo-tools",
    "NikonFirmwarePatch v0.5.1: raw-precapture",
    "Live Photo with PAIRQ recovery",
    "FilmSim, three-style HDF and dynamic film grain",
    "native 3D LUT and live-view preview",
    "C64 dual-card picture-control slots",
    "persistent portrait video with OSD and histogram fixes",
    "native dual-pipeline Slow & Quick motion",
    "read-only USB PTP diagnostics",
    "card CUSTOM_SOUND WAV shutter sound",
    "stock Gyro affine-matrix gain",
)

QEMU_ONLY_FEATURES = (
    "Z8 guest machine and EXPEED peripheral models",
    "Wave5 H.264/HEVC and RAW capture models",
    "virtual CFexpress/NAND/media and card hotplug experiments",
    "MCU, IMU, lens, USB and display device models",
    "Bayer/live-view injection and browser Lab",
    "trace plugins and whole-guest test drivers",
    "derived simulation MAIN images",
)

EXCLUDED_CAMERA_FEATURES = (
    (
        "single-point AF subject detection",
        "The v36-lite core and text dispatcher overlap Fenestra r31 code "
        "windows and require relocation before a safe merge.",
    ),
)


class ProfileError(RuntimeError):
    """An input or dependency does not match the pinned profile."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run(command: list[str], *, cwd: Path, env: dict[str, str]) -> None:
    print("> " + subprocess.list2cmdline(command), flush=True)
    completed = subprocess.run(command, cwd=cwd, env=env)
    if completed.returncode:
        raise ProfileError(
            f"command failed with exit code {completed.returncode}: "
            + subprocess.list2cmdline(command)
        )


def git_value(repo: Path, *args: str) -> str | None:
    if not repo.is_dir():
        return None
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode:
        return None
    return completed.stdout.strip()


def repo_record(repo: Path) -> dict[str, object]:
    dirty = git_value(repo, "status", "--porcelain")
    return {
        "path": str(repo),
        "exists": repo.is_dir(),
        "head": git_value(repo, "rev-parse", "HEAD"),
        "dirty": bool(dirty),
    }


def default_root() -> Path:
    override = os.environ.get("NIKO_ROOT")
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override))
    here = Path(__file__).resolve()
    candidates.extend(here.parents)
    for candidate in candidates:
        if (
            (candidate / NIKO_BUILD).is_file()
            and (candidate / FENESTRA_BUILDER).is_dir()
        ):
            return candidate.resolve()
    raise ProfileError(
        "Cannot locate the D:\\NIK workspace. Pass --root or set NIKO_ROOT."
    )


def inspect(root: Path) -> dict[str, object]:
    root = root.resolve()
    required = {
        "fenestra_builder": root / NIKO_BUILD,
        "fenestra_verifier": root / NIKO_VERIFY,
        "fenestra_toolkit": root / FENESTRA_BUILDER,
        "card_toolkit": root / CARD_TOOLKIT,
    }
    missing = [name for name, path in required.items() if not path.exists()]
    if missing:
        raise ProfileError("Missing profile dependencies: " + ", ".join(missing))

    fenestra = repo_record(root / FENESTRA_REPO)
    qemu = repo_record(root / QEMU_REPO)
    return {
        "profile": "ycx81-fenestra-r31-niko-gyro-cardwav",
        "identity": OUTPUT_IDENTITY,
        "root": str(root),
        "fenestra": {
            **fenestra,
            "pinned": fenestra["head"] == FENESTRA_COMMIT,
            "pinned_commit": FENESTRA_COMMIT,
            "role": "camera-side overlay and offline builder",
        },
        "qemu": {
            **qemu,
            "pinned": qemu["head"] == QEMU_COMMIT,
            "pinned_commit": QEMU_COMMIT,
            "role": "host-side emulator and verification reference",
            "packaged_into_firmware": False,
        },
        "camera_features": list(CAMERA_FEATURES),
        "qemu_only_features": list(QEMU_ONLY_FEATURES),
        "excluded_camera_features": [
            {"feature": name, "reason": reason}
            for name, reason in EXCLUDED_CAMERA_FEATURES
        ],
        "camera_verified": False,
        "full_qemu": False,
    }


def _zip_tree(output: Path) -> Path:
    archive = Path(str(output) + ".zip")
    with zipfile.ZipFile(
        archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as handle:
        for path in sorted(output.rglob("*")):
            if path.is_file():
                handle.write(path, path.relative_to(output).as_posix())
    return archive


def _write_summary(output: Path, record: dict[str, object]) -> None:
    output_record = record["output"]
    assert isinstance(output_record, dict)
    lines = [
        "# NikoZ8S YCX81 Fenestra r31 package",
        "",
        f"- Identity: `{OUTPUT_IDENTITY}`",
        f"- Candidate: `{OUTPUT_NAME}`",
        f"- SHA-256: `{output_record['sha256']}`",
        "- Status: offline build and independent package verification passed",
        "- `camera_verified`: `false`",
        "- `full_qemu`: `false`",
        "",
        "## Camera-side features",
        "",
        *[f"- {feature}" for feature in CAMERA_FEATURES],
        "",
        "## QEMU-only scope",
        "",
        "The following remain in YCX81/z8-qemu and are not firmware code:",
        "",
        *[f"- {feature}" for feature in QEMU_ONLY_FEATURES],
        "",
        "## Excluded camera-side feature",
        "",
        *[
            f"- {name}: {reason}"
            for name, reason in EXCLUDED_CAMERA_FEATURES
        ],
        "",
        "A package CRC, Unicorn test or QEMU boot is not physical-camera "
        "acceptance. Validate the untouched Fenestra r31 base before this "
        "combined candidate under separate device-write authorization.",
        "",
    ]
    (output / "功能摘要.md").write_text("\n".join(lines), encoding="utf-8")


def build(
    root: Path,
    stock: Path,
    output: Path,
    *,
    allow_fenestra_drift: bool = False,
    allow_qemu_drift: bool = False,
) -> dict[str, object]:
    status = inspect(root)
    if output.exists():
        raise ProfileError(f"Output already exists: {output}")
    if not stock.is_file():
        raise ProfileError(f"Stock C 3.11 package is missing: {stock}")

    fenestra = status["fenestra"]
    if not allow_fenestra_drift and not fenestra["pinned"]:
        raise ProfileError(
            "Fenestra HEAD changed; review it before building. "
            f"Expected {FENESTRA_COMMIT}, found {fenestra['head']}."
        )
    qemu = status["qemu"]
    if not qemu["exists"]:
        raise ProfileError(f"YCX81/z8-qemu checkout is missing: {QEMU_REPO}")
    if not allow_qemu_drift and not qemu["pinned"]:
        raise ProfileError(
            "YCX81/z8-qemu HEAD changed; review the emulator update before "
            f"recording it. Expected {QEMU_COMMIT}, found {qemu['head']}."
        )

    root = root.resolve()
    stock = stock.resolve()
    output = output.resolve()
    env = os.environ.copy()
    python_path: Iterable[Path] = (
        root / FENESTRA_BUILDER,
        root / CARD_TOOLKIT,
        root / VENDORED_PY,
        root / SUPPORT_PY,
        root / "work/z8-fenestra-r31",
    )
    env["PYTHONPATH"] = os.pathsep.join(
        [str(path) for path in python_path] + [env.get("PYTHONPATH", "")]
    )
    env["PYTHONUTF8"] = "1"

    run(
        [
            sys.executable,
            str(root / NIKO_BUILD),
            str(stock),
            "--output",
            str(output),
        ],
        cwd=root,
        env=env,
    )
    candidate = output / OUTPUT_NAME
    if not candidate.is_file():
        raise ProfileError(f"Builder did not create {candidate}")

    report = output / "verification.json"
    run(
        [
            sys.executable,
            str(root / NIKO_VERIFY),
            str(candidate),
            "--stock",
            str(stock),
            "--report",
            str(report),
        ],
        cwd=root,
        env=env,
    )
    verification = json.loads(report.read_text(encoding="utf-8"))
    if verification.get("status") != "STATIC_AND_PACKAGE_CHECKS_PASS":
        raise ProfileError("Independent verification did not pass")

    record: dict[str, object] = {
        **status,
        "status": "BUILT_AND_VERIFIED_OFFLINE",
        "stock": {
            "path": str(stock),
            "bytes": stock.stat().st_size,
            "sha256": sha256_file(stock),
        },
        "output": {
            "path": str(candidate),
            "bytes": candidate.stat().st_size,
            "sha256": sha256_file(candidate),
        },
        "verification": {
            "path": str(report),
            "sha256": sha256_file(report),
            "status": verification["status"],
        },
        "camera_verified": False,
        "full_qemu": False,
        "physical_camera_acceptance_required": True,
    }
    integration = output / "ycx81-integration.json"
    integration.write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    _write_summary(output, record)
    archive = _zip_tree(output)
    record["archive"] = {
        "path": str(archive),
        "bytes": archive.stat().st_size,
        "sha256": sha256_file(archive),
    }
    print(json.dumps(record, ensure_ascii=False, indent=2), flush=True)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--stock", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--allow-fenestra-drift", action="store_true")
    parser.add_argument("--allow-qemu-drift", action="store_true")
    args = parser.parse_args()

    root = (args.root or default_root()).resolve()
    if args.check_only:
        print(json.dumps(inspect(root), ensure_ascii=False, indent=2))
        return
    if args.stock is None or args.output is None:
        parser.error("--stock and --output are required unless --check-only is used")
    build(
        root,
        args.stock,
        args.output,
        allow_fenestra_drift=args.allow_fenestra_drift,
        allow_qemu_drift=args.allow_qemu_drift,
    )


if __name__ == "__main__":
    try:
        main()
    except (ProfileError, OSError, ValueError, json.JSONDecodeError) as error:
        raise SystemExit(f"ERROR: {error}")
