#!/usr/bin/env python3
"""Verify the 04.16.d1 dynamic-area AF package against the reviewed a1 input."""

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
    BUILD_ID_AT,
    DYNAMIC_PATCHES,
    EXCLUDED_SITES,
    HOOK_CAVE,
    HOOK_SITE,
    IDENTITY_SITES,
    STOCK_COMMON_TAIL,
    STOCK_LIST_BUILDER,
    allowed_change_ranges,
    build_hook_code,
    changed_ranges,
    compute_build_id,
    encode_branch,
    read_word,
)


STOCK_PACKAGE_SHA256 = (
    "d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96"
)
A1_PACKAGE_SHA256 = (
    "8594d09c710f33df956c1af7ca205c6d2dfa996c6f754e4b83b22c25aa33a3df"
)
D1_PACKAGE_SHA256 = (
    "81f71eb89320ec8d296ddc3b822c2122d7b6fba85befc7794fe8b3c42beaf029"
)
A1_MODULE = "eg2070_0416a1.bi"
D1_MODULE = "eg2070_0416d1.bi"
D1_IDENTITY = b"04.16.d1"


class VerifyError(RuntimeError):
    """A candidate invariant differs."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise VerifyError(message)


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
        raise VerifyError("Nikon package tooling is unavailable") from error
    return Package, stack


def verify(
    root: Path,
    stock_path: Path,
    a1_path: Path,
    candidate_path: Path,
) -> dict[str, object]:
    root = root.resolve()
    stock_path = stock_path.resolve()
    a1_path = a1_path.resolve()
    candidate_path = candidate_path.resolve()
    for path, label in (
        (stock_path, "stock"),
        (a1_path, "a1"),
        (candidate_path, "candidate"),
    ):
        require(path.is_file(), f"{label} package is missing: {path}")

    stock_raw = stock_path.read_bytes()
    a1_raw = a1_path.read_bytes()
    candidate_raw = candidate_path.read_bytes()
    require(sha256(stock_raw) == STOCK_PACKAGE_SHA256, "stock package identity differs")
    require(sha256(a1_raw) == A1_PACKAGE_SHA256, "a1 package identity differs")
    require(sha256(candidate_raw) == D1_PACKAGE_SHA256, "candidate package identity differs")
    require(len(candidate_raw) == 99_099_821, "candidate package length differs")

    Package, stack = configure_imports(root)
    stock = Package(stock_raw)
    a1_eg = stack.unpack(stock, a1_raw, A1_MODULE)
    candidate_eg = stack.unpack(stock, candidate_raw, D1_MODULE)
    require(binascii.crc_hqx(a1_eg, 0) == 0, "a1 EG CRC differs")
    require(binascii.crc_hqx(candidate_eg, 0) == 0, "candidate EG CRC differs")
    a1_main = a1_eg[:-2]
    candidate_main = candidate_eg[:-2]
    require(sha256(a1_main) == A1_MAIN_SHA256, "a1 MAIN identity differs")
    require(len(candidate_main) == len(a1_main), "candidate MAIN length differs")

    for site in IDENTITY_SITES:
        require(candidate_main[site:site + 8] == D1_IDENTITY, f"identity differs at {site:#x}")
    expected_build_id = compute_build_id(candidate_main)
    actual_build_id = struct.unpack_from("<I", candidate_main, BUILD_ID_AT)[0]
    require(actual_build_id == expected_build_id, "Build ID differs")

    for patch in DYNAMIC_PATCHES:
        actual = read_word(candidate_main, patch.site)
        require(actual == patch.new_word, f"{patch.name} differs")
    for site in EXCLUDED_SITES:
        require(
            read_word(candidate_main, site) == read_word(a1_main, site),
            f"excluded site changed: {site:#x}",
        )

    hook = build_hook_code()
    require(
        read_word(candidate_main, HOOK_SITE) == encode_branch(HOOK_SITE, HOOK_CAVE),
        "dynamic display hook branch differs",
    )
    cave_offset = HOOK_CAVE - 0x40160000
    require(
        candidate_main[cave_offset:cave_offset + len(hook)] == hook,
        "dynamic display hook bytes differ",
    )
    ranges = changed_ranges(a1_main, candidate_main)
    require(ranges, "candidate does not differ from a1")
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

    report: dict[str, object] = {
        "status": "STATIC_AND_PACKAGE_CHECKS_PASS",
        "identity": D1_IDENTITY.decode("ascii"),
        "candidate_package_sha256": sha256(candidate_raw),
        "candidate_package_bytes": len(candidate_raw),
        "candidate_eg_sha256": sha256(candidate_eg),
        "candidate_main_sha256": sha256(candidate_main),
        "a1_main_sha256": A1_MAIN_SHA256,
        "build_id": hex(actual_build_id),
        "patches": [patch.name for patch in DYNAMIC_PATCHES],
        "excluded_sites_unchanged": [hex(site) for site in EXCLUDED_SITES],
        "hook_site": hex(HOOK_SITE),
        "hook_cave": hex(HOOK_CAVE),
        "hook_bytes": len(hook),
        "hook_sha256": sha256(hook),
        "stock_list_builder": hex(STOCK_LIST_BUILDER),
        "stock_common_tail": hex(STOCK_COMMON_TAIL),
        "changed_ranges": ranges,
        "allowed_changes": allowed,
        "package_readback": "PASS",
        "crc16": "PASS",
        "single_point_af_baseline_preserved": True,
        "camera_verified": False,
        "full_qemu": False,
        "dynamic_area_camera_effect_proven": False,
    }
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
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    report = verify(
        args.root.resolve(),
        args.stock.resolve(),
        args.a1.resolve(),
        args.candidate.resolve(),
    )
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(text, encoding="utf-8", newline="\n")
    print(text, end="")


if __name__ == "__main__":
    try:
        main()
    except (VerifyError, OSError, ValueError, KeyError, struct.error) as error:
        raise SystemExit(f"ERROR: {error}")
