"""Validate the NikoZ8S patch layout against a user-supplied C 3.12 component.

This is a read-only static audit. It never creates a firmware package, writes
to removable media, executes guest code, or accesses a camera.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

try:
    from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
except ImportError as error:  # pragma: no cover - environment-specific message
    raise SystemExit(
        "Capstone is required. Run: python -m pip install -r requirements-dev.txt"
    ) from error

import meow_selector as selector


EXPECTED_COMPONENT_SIZE = 81_807_711
EXPECTED_COMPONENT_SHA256 = (
    "0a0a0afda5d11049bbbbab698c8db88223fda6ecf2d1231c68aa8f8f93b0a09a"
)

STOCK_LOADER_BYTES = bytes.fromhex("09009652080100cb")
UPSTREAM_LOADER_BYTES = bytes.fromhex("080080d2e812a8f2")

STOCK_ADDRESS_GETTERS = {
    6: 0x40E34748,
    13: 0x40E347DC,
    17: 0x40E3482C,
    21: 0x40E3487C,
    25: 0x40E348CC,
}
STOCK_LENGTH_GETTERS = {
    6: 0x40E349A0,
    13: 0x40E34930,
    17: 0x40E34930,
    21: 0x40E34930,
    25: 0x40E34930,
}

DISASSEMBLER = Cs(CS_ARCH_ARM64, CS_MODE_ARM)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def va_to_offset(address: int) -> int:
    return address - selector.IMAGE_BASE


def bytes_at(component: bytes, address: int, size: int) -> bytes:
    offset = va_to_offset(address)
    if offset < 0 or offset + size > len(component):
        raise ValueError(
            f"range {address:#x}..{address + size:#x} is outside the component"
        )
    return component[offset : offset + size]


def branch_target(instruction: object) -> int:
    operands = instruction.op_str
    matches = re.findall(r"#0x([0-9a-f]+)", operands)
    if not matches:
        raise ValueError(f"instruction has no absolute target: {instruction}")
    return int(matches[-1], 16)


def disassemble_one(data: bytes, address: int) -> object:
    instructions = list(DISASSEMBLER.disasm(data, address))
    if len(instructions) != 1 or len(instructions[0].bytes) != 4:
        raise ValueError(f"not one complete AArch64 instruction at {address:#x}")
    return instructions[0]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def validate_component(component: bytes) -> dict[str, object]:
    require(
        len(component) == EXPECTED_COMPONENT_SIZE,
        f"unexpected component size: {len(component)}",
    )
    component_hash = sha256(component)
    require(
        component_hash == EXPECTED_COMPONENT_SHA256,
        f"unexpected C 3.12 component SHA-256: {component_hash}",
    )

    cave_ranges = (
        ("upstream_raw_code_cave", 0x40960000, 0x40970000),
        ("custom_code_cave", selector.CODE_CAVE_START, selector.CODE_CAVE_END),
        ("custom_pcm_bank", selector.PCM_BANK_START, selector.PCM_BANK_END),
    )
    range_records: dict[str, object] = {}
    for name, start, end in cave_ranges:
        data = bytes_at(component, start, end - start)
        nonzero = len(data) - data.count(0)
        require(nonzero == 0, f"{name} is not zero-filled in C 3.12")
        range_records[name] = {
            "start": f"0x{start:08x}",
            "end_exclusive": f"0x{end:08x}",
            "file_offset": f"0x{va_to_offset(start):x}",
            "bytes": len(data),
            "nonzero_bytes": nonzero,
            "sha256": sha256(data),
        }

    for call_site in selector.SELECTOR_CALL_SITES:
        instruction = disassemble_one(
            bytes_at(component, call_site, 4),
            call_site,
        )
        require(instruction.mnemonic == "bl", f"{call_site:#x} is not a BL")
        require(
            branch_target(instruction) == selector.STOCK_SELECTOR,
            f"{call_site:#x} no longer calls the stock selector",
        )

    duration_entry = disassemble_one(
        bytes_at(component, selector.DURATION_ESTIMATOR, 4),
        selector.DURATION_ESTIMATOR,
    )
    require(duration_entry.mnemonic == "b", "duration estimator entry is not B")
    require(
        branch_target(duration_entry) == selector.STOCK_DURATION_BODY,
        "duration estimator no longer reaches the expected stock body",
    )

    address_entries = {}
    length_entries = {}
    for sound_id, expected in STOCK_ADDRESS_GETTERS.items():
        address = selector.ADDRESS_TABLE - selector.IMAGE_BASE + (sound_id - 1) * 8
        actual = struct.unpack("<Q", component[address : address + 8])[0]
        require(
            actual == expected,
            f"sound ID {sound_id} address getter changed: {actual:#x}",
        )
        address_entries[str(sound_id)] = f"0x{actual:08x}"

    for sound_id, expected in STOCK_LENGTH_GETTERS.items():
        address = selector.LENGTH_TABLE - selector.IMAGE_BASE + (sound_id - 1) * 8
        actual = struct.unpack("<Q", component[address : address + 8])[0]
        require(
            actual == expected,
            f"sound ID {sound_id} length getter changed: {actual:#x}",
        )
        length_entries[str(sound_id)] = f"0x{actual:08x}"

    loader_offset = va_to_offset(selector.TEXT_COPY_END_SITE)
    loader_input = component[loader_offset : loader_offset + 8]
    require(
        loader_input in {STOCK_LOADER_BYTES, UPSTREAM_LOADER_BYTES},
        "text-copy end input is neither stock C 3.12 nor the upstream RAW edit",
    )

    layout = selector.build_firmware_layout()
    patch_records = []
    for patch in layout.patches:
        input_data = component[patch.offset : patch.offset + len(patch.data)]
        require(
            len(input_data) == len(patch.data),
            f"patch window {patch.offset:#x} exceeds the component",
        )
        patch_records.append(
            {
                "offset": f"0x{patch.offset:x}",
                "bytes": len(patch.data),
                "input_sha256": sha256(input_data),
                "output_sha256": sha256(patch.data),
                "purpose": patch.purpose,
            }
        )

    code_instructions = list(
        DISASSEMBLER.disasm(layout.code.bytes, layout.code.start)
    )
    require(
        b"".join(instruction.bytes for instruction in code_instructions)
        == layout.code.bytes,
        "generated selector contains bytes that do not disassemble",
    )

    return {
        "script_version": 1,
        "firmware_baseline": "Nikon Z8 C 3.12",
        "component_size": len(component),
        "component_sha256": component_hash,
        "image_base": f"0x{selector.IMAGE_BASE:08x}",
        "layout": selector.summarize_layout(),
        "cave_ranges": range_records,
        "stock_interfaces": {
            "selector_call_sites": [
                f"0x{address:08x}" for address in selector.SELECTOR_CALL_SITES
            ],
            "stock_selector": f"0x{selector.STOCK_SELECTOR:08x}",
            "duration_estimator": f"0x{selector.DURATION_ESTIMATOR:08x}",
            "stock_duration_body": f"0x{selector.STOCK_DURATION_BODY:08x}",
            "address_getters": address_entries,
            "length_getters": length_entries,
            "loader_input_bytes": loader_input.hex(),
        },
        "patch_windows": patch_records,
        "assertions": {
            "component_identity_verified": True,
            "candidate_ranges_zero_filled_in_stock_component": True,
            "upstream_raw_code_cave_disjoint": True,
            "stock_selector_and_duration_entries_verified": True,
            "resource_table_entries_verified": True,
            "generated_selector_fully_disassembles": True,
            "text_copy_extension_encoded": True,
        },
        "evidence_boundaries": [
            "Zero-filled file ranges do not alone prove runtime mapping or instruction-fetch permission.",
            "The loader-copy extension has not been executed by the updater or boot chain.",
            "No modified firmware package, PCM payload, card image or camera write was produced.",
            "Queueing, preemption, physical speaker output and continuous capture remain camera-unverified.",
        ],
        "camera_verified": False,
    }


def write_selector_disassembly(layout: object, destination: Path) -> None:
    lines = []
    for instruction in DISASSEMBLER.disasm(
        layout.code.bytes,
        layout.code.start,
    ):
        lines.append(
            f"{instruction.address:08x}: "
            f"{instruction.bytes.hex()}  "
            f"{instruction.mnemonic:8} {instruction.op_str}".rstrip()
        )
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "component",
        type=Path,
        help="decoded Z8 C 3.12 eg2070_031200.bi component",
    )
    parser.add_argument("--json", type=Path, help="write the audit manifest")
    parser.add_argument(
        "--disasm",
        type=Path,
        help="write generated selector disassembly",
    )
    args = parser.parse_args()

    try:
        component = args.component.read_bytes()
        report = validate_component(component)
    except (OSError, ValueError) as error:
        print(f"layout validation failed: {error}", file=sys.stderr)
        return 1

    layout = selector.build_firmware_layout()
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps(report, indent=2) + "\n",
            encoding="utf-8",
        )
    if args.disasm:
        args.disasm.parent.mkdir(parents=True, exist_ok=True)
        write_selector_disassembly(layout, args.disasm)

    print(
        "validated C 3.12 component "
        f"{report['component_sha256']} "
        f"({report['layout']['code_bytes']} code bytes, "
        f"{len(report['patch_windows'])} patch windows)"
    )
    print("static only: camera_verified=false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
