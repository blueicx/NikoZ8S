#!/usr/bin/env python3
"""Build a Pure EL1 dynamic-area AF candidate from the reviewed a1 package."""

from __future__ import annotations

import argparse
import binascii
import hashlib
import json
from pathlib import Path
import struct
import sys


HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from fenestra_dynamic_af import (  # noqa: E402
    A1_MAIN_SHA256,
    allowed_change_ranges,
    apply,
    changed_ranges,
    rewrite_identity,
)


STOCK_PACKAGE_SHA256 = (
    "d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96"
)
A1_PACKAGE_SHA256 = (
    "8594d09c710f33df956c1af7ca205c6d2dfa996c6f754e4b83b22c25aa33a3df"
)
A1_MODULE = "eg2070_0416a1.bi"
D1_MODULE = "eg2070_0416d1.bi"
D1_IDENTITY = b"04.16.d1"


class BuildError(RuntimeError):
    """A reviewed input or output invariant differs."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise BuildError(message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def configure_imports(root: Path) -> tuple[type[object], object]:
    paths = (
        root / "tools/python",
        root / "work/z8-c0311-gyro/py",
        root / "work/z8-c0311-gyro/Z8_4.52V3功能打包工具/toolkit",
        root / "external/fenestra-z8/research/z8-live/nfp-builder",
    )
    for path in reversed(paths):
        if path.is_dir() and str(path) not in sys.path:
            sys.path.insert(0, str(path))
    try:
        from z8cardwav import stack
        from z8prores.package import Package
    except ImportError as error:
        raise BuildError("Nikon package tooling is unavailable") from error
    return Package, stack


def append_crc(body: bytes) -> bytes:
    return body + binascii.crc_hqx(body, 0).to_bytes(2, "big")


def verify_changed_ranges(
    before: bytes,
    after: bytes,
) -> list[dict[str, int]]:
    ranges = changed_ranges(before, after)
    allowed = allowed_change_ranges()
    for row in ranges:
        start, end = row["start"], row["end_exclusive"]
        require(
            any(
                item["start"] <= start and end <= item["end_exclusive"]
                for item in allowed
            ),
            f"unexpected changed range {start:#x}..{end:#x}",
        )
    return ranges


def build(
    root: Path,
    stock_path: Path,
    a1_path: Path,
    output: Path,
) -> dict[str, object]:
    root = root.resolve()
    stock_path = stock_path.resolve()
    a1_path = a1_path.resolve()
    output = output.resolve()
    require(stock_path.is_file(), f"stock package is missing: {stock_path}")
    require(a1_path.is_file(), f"a1 package is missing: {a1_path}")
    require(not output.exists(), f"output already exists: {output}")
    require(
        not output.parent.exists()
        or not any(output.parent.iterdir()),
        f"output directory is not empty: {output.parent}",
    )

    stock_raw = stock_path.read_bytes()
    a1_raw = a1_path.read_bytes()
    require(sha256(stock_raw) == STOCK_PACKAGE_SHA256, "stock package identity differs")
    require(sha256(a1_raw) == A1_PACKAGE_SHA256, "a1 package identity differs")

    Package, stack = configure_imports(root)
    stock = Package(stock_raw)
    a1_eg = stack.unpack(stock, a1_raw, A1_MODULE)
    require(len(a1_eg) == 81_856_415, "a1 EG length differs")
    require(binascii.crc_hqx(a1_eg, 0) == 0, "a1 EG CRC differs")
    a1_main = a1_eg[:-2]
    require(sha256(a1_main) == A1_MAIN_SHA256, "a1 MAIN identity differs")

    dynamic_main, dynamic_report = apply(a1_main)
    d1_main, build_id = rewrite_identity(dynamic_main, D1_IDENTITY)
    changed = verify_changed_ranges(a1_main, d1_main)
    final_eg = append_crc(d1_main)
    require(binascii.crc_hqx(final_eg, 0) == 0, "d1 EG CRC differs")
    packet = stack.pack(stock, final_eg, D1_MODULE)
    require(stack.unpack(stock, packet, D1_MODULE) == final_eg, "package readback differs")

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(packet)
    require(sha256(output.read_bytes()) == sha256(packet), "output file readback differs")

    report: dict[str, object] = {
        "status": "DYNAMIC_AF_BUILT_AND_LOCALLY_VERIFIED",
        "identity": D1_IDENTITY.decode("ascii"),
        "base_package": {
            "path": str(a1_path),
            "sha256": A1_PACKAGE_SHA256,
            "main_sha256": A1_MAIN_SHA256,
        },
        "dynamic_af": dynamic_report,
        "build_id": hex(build_id),
        "changed_ranges": changed,
        "allowed_changes": allowed_change_ranges(),
        "output_filename": output.name,
        "output_bytes": len(packet),
        "output_sha256": sha256(packet),
        "output_eg_sha256": sha256(final_eg),
        "single_point_af_preserved": True,
        "camera_verified": False,
        "full_qemu": False,
        "same_frame_h265_link_proven": False,
    }
    manifest = output.parent / "manifest.json"
    manifest.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (output.parent / "SHA256SUMS.txt").write_text(
        f"{report['output_sha256']}  {output.name}\n",
        encoding="ascii",
        newline="\n",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(r"D:/NIK"))
    parser.add_argument(
        "--stock",
        type=Path,
        default=Path(r"D:/NIK/work/z8-c0311-raw-pre/evidence/Z_8_0311.bin"),
    )
    parser.add_argument(
        "--a1",
        type=Path,
        default=Path(
            r"D:/NIK/work/z8-fenestra-r31/"
            "output-niko-r31-af-cardwav-gyro-final-wrapper/Z_8_0416.bin"
        ),
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = build(
        args.root.resolve(),
        args.stock.resolve(),
        args.a1.resolve(),
        args.output.resolve(),
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (
        BuildError,
        OSError,
        ValueError,
        KeyError,
        binascii.Error,
        struct.error,
    ) as error:
        raise SystemExit(f"ERROR: {error}")
