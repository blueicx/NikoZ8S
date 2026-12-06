#!/usr/bin/env python3
"""Build the pinned Fenestra r31 + relocated single-point AF profile."""

from __future__ import annotations

import argparse
import json
import os
import sys
import zipfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import build_ycx81_profile as base  # noqa: E402


AF_REPO = Path("external/z8-single-point-subject-detection")
AF_COMMIT = "b1abf5553aa2d175ad3d76609f8cd19e3aa5c63b"
AF_BUILD = Path("work/z8-fenestra-r31/build_niko_fenestra_af_c311.py")
AF_VERIFY = Path("work/z8-fenestra-r31/verify_niko_fenestra_af_c311.py")
OUTPUT_NAME = "Z_8_0416.bin"
OUTPUT_IDENTITY = "04.16.a1"
CAMERA_FEATURES = base.CAMERA_FEATURES + (
    "v36-lite single-point AF with relocated core and arena",
    "AF/Fenestra text, system-dispatch and UI continuation bridges",
)


def inspect(root: Path) -> dict[str, object]:
    result = base.inspect(root)
    for name, path in {
        "AF builder": root / AF_BUILD,
        "AF verifier": root / AF_VERIFY,
        "AF source data": root / AF_REPO / "data",
    }.items():
        if not path.exists():
            raise base.ProfileError(f"{name} is missing: {path}")
    af = base.repo_record(root / AF_REPO)
    if not af["exists"]:
        raise base.ProfileError(f"AF checkout is missing: {root / AF_REPO}")
    if af["head"] != AF_COMMIT or af["dirty"]:
        raise base.ProfileError("AF source is not the clean reviewed commit")
    result["profile"] = "ycx81-fenestra-r31-relocated-af-niko-gyro-cardwav"
    result["identity"] = OUTPUT_IDENTITY
    result["af"] = {
        **af,
        "pinned": True,
        "pinned_commit": AF_COMMIT,
        "role": "v36-lite single-point AF source and relocation inputs",
        "core_relocation": "0x401da000",
        "arena_relocation": "0x401dac00",
        "text_dispatcher": "0x401dca00",
    }
    result["camera_features"] = list(CAMERA_FEATURES)
    result["excluded_camera_features"] = []
    return result


def _write_summary(output: Path, record: dict[str, object]) -> None:
    output_record = record["output"]
    assert isinstance(output_record, dict)
    af = record["af"]
    assert isinstance(af, dict)
    lines = [
        "# NikoZ8S Fenestra r31 + relocated AF package",
        "",
        f"- Identity: `{OUTPUT_IDENTITY}`",
        f"- Candidate: `{OUTPUT_NAME}`",
        f"- SHA-256: `{output_record['sha256']}`",
        f"- AF source: `{AF_COMMIT}`",
        "- AF core: `0x401da000`",
        "- AF arena: `0x401dac00`",
        "- Text dispatcher: `0x401dca00`",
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
        *[f"- {feature}" for feature in base.QEMU_ONLY_FEATURES],
        "",
        "Package, hook, dispatcher and Unicorn checks do not prove real-camera "
        "menu behavior or subject detection. Test the untouched Fenestra base "
        "first under separate device-write authorization.",
        "",
    ]
    (output / "功能摘要.md").write_text("\n".join(lines), encoding="utf-8")


def build(root: Path, stock: Path, output: Path) -> dict[str, object]:
    status = inspect(root)
    if output.exists():
        raise base.ProfileError(f"Output already exists: {output}")
    if not stock.is_file():
        raise base.ProfileError(f"Stock package is missing: {stock}")
    root = root.resolve()
    output = output.resolve()
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        str(root / path)
        for path in (
            base.FENESTRA_BUILDER,
            base.CARD_TOOLKIT,
            base.VENDORED_PY,
            base.SUPPORT_PY,
            AF_REPO / "data",
            Path("NikoZ8S/tools"),
            Path("work/z8-c0311-gyro"),
            Path("work/z8-fenestra-r31"),
        )
    ) + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUTF8"] = "1"

    base.run(
        [sys.executable, str(root / AF_BUILD), str(stock), "--output", str(output)],
        cwd=root,
        env=env,
    )
    candidate = output / OUTPUT_NAME
    verification_path = output / "verification.json"
    base.run(
        [
            sys.executable,
            str(root / AF_VERIFY),
            str(candidate),
            "--stock",
            str(stock),
            "--report",
            str(verification_path),
        ],
        cwd=root,
        env=env,
    )
    verification = json.loads(verification_path.read_text(encoding="utf-8"))
    if verification.get("status") != "STATIC_AND_PACKAGE_CHECKS_PASS":
        raise base.ProfileError("Independent verification did not pass")

    card_dir = output / "cardwav-build"
    base.run(
        [
            sys.executable,
            str(root / base.CARD_TOOLKIT / "z8cardwav/verify_integration.py"),
            str(card_dir),
        ],
        cwd=root,
        env=env,
    )
    base.run(
        [
            sys.executable,
            "-m",
            "z8cardwav.verify_staged",
            str(card_dir),
        ],
        cwd=root,
        env=env,
    )
    arm_validation = json.loads(
        (card_dir / "arm-integration-validation.json").read_text(encoding="utf-8")
    )
    staged_validation = json.loads(
        (card_dir / "staged-regression-validation.json").read_text(encoding="utf-8")
    )
    if arm_validation.get("status") != "PASS_BOUNDED_ARM_INTEGRATION":
        raise base.ProfileError("card-WAV ARM integration did not pass")
    if staged_validation.get("status") != "PASS_BOUNDED_ARM_STAGED_REGRESSION":
        raise base.ProfileError("card-WAV staged regression did not pass")

    record: dict[str, object] = {
        **status,
        "status": "BUILT_AND_VERIFIED_OFFLINE",
        "stock": {
            "path": str(stock),
            "bytes": stock.stat().st_size,
            "sha256": base.sha256_file(stock),
        },
        "output": {
            "path": str(candidate),
            "bytes": candidate.stat().st_size,
            "sha256": base.sha256_file(candidate),
        },
        "verification": {
            "path": str(verification_path),
            "sha256": base.sha256_file(verification_path),
            "status": verification["status"],
        },
        "card_wav_validation": {
            "arm_integration": arm_validation["status"],
            "arm_tests": arm_validation["tests"],
            "staged_regression": staged_validation["status"],
            "staged_tests": staged_validation["staged_tests"],
        },
        "camera_verified": False,
        "full_qemu": False,
        "physical_camera_acceptance_required": True,
    }
    (output / "ycx81-af-integration.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    _write_summary(output, record)
    archive = Path(str(output) + ".zip")
    with zipfile.ZipFile(
        archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as handle:
        for path in sorted(output.rglob("*")):
            if path.is_file():
                handle.write(path, path.relative_to(output).as_posix())
    record["archive"] = {
        "path": str(archive),
        "bytes": archive.stat().st_size,
        "sha256": base.sha256_file(archive),
    }
    print(json.dumps(record, ensure_ascii=False, indent=2), flush=True)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--stock", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    root = (args.root or base.default_root()).resolve()
    if args.check_only:
        print(json.dumps(inspect(root), ensure_ascii=False, indent=2))
        return
    if args.stock is None or args.output is None:
        parser.error("--stock and --output are required unless --check-only is used")
    build(root, args.stock, args.output)


if __name__ == "__main__":
    try:
        main()
    except (base.ProfileError, OSError, ValueError, json.JSONDecodeError) as error:
        raise SystemExit(f"ERROR: {error}")
