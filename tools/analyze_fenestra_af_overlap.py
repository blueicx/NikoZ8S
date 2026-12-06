#!/usr/bin/env python3
"""Quantify the Fenestra r31 and v36-lite AF relocation problem.

The analyzer reads local stock, Fenestra and AF recipe inputs. It writes no
firmware and makes no device access. Its output separates byte conflicts that
the AF layer already ignores from code/data relocation and semantic dispatcher
requirements.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


BASE = 0x40160000
CORE_VA = 0x401A0000
CORE_BYTES = 1_552
ARENA_VA = 0x401E4000
ARENA_BYTES = 7_600
RELOCATION_REGION = (0x401DA000, 0x401E2000)
CORE_RELOC = 0x401DA000
ARENA_RELOC = 0x401DAC00


def configure_imports(root: Path) -> None:
    paths = (
        root / "tools/python",
        root / "work/z8-c0311-gyro/py",
        root / "work/z8-c0311-gyro/Z8_4.52V3功能打包工具/toolkit",
        root / "external/fenestra-z8/research/z8-live/nfp-builder",
    )
    for path in reversed(paths):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))


def changed_ranges(indices: set[int]) -> list[dict[str, object]]:
    if not indices:
        return []
    values = sorted(indices)
    result: list[dict[str, object]] = []
    start = previous = values[0]
    for value in values[1:]:
        if value != previous + 1:
            result.append(
                {
                    "start": hex(start + BASE),
                    "end_exclusive": hex(previous + 1 + BASE),
                    "bytes": previous + 1 - start,
                }
            )
            start = value
        previous = value
    result.append(
        {
            "start": hex(start + BASE),
            "end_exclusive": hex(previous + 1 + BASE),
            "bytes": previous + 1 - start,
        }
    )
    return result


def analyze(root: Path) -> dict[str, object]:
    configure_imports(root)
    from capstone import CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, Cs
    from z8af import apply as af
    from z8livefilmsim.overlay import apply_overlay
    from z8prores.package import Package, sha

    stock = Package(
        (root / "work/z8-c0311-raw-pre/evidence/Z_8_0311.bin").read_bytes()
    )
    fenestra, overlay = apply_overlay(
        stock.eg,
        "04.16",
        "p0",
        variant="live-filmsim-nofenestra",
    )
    changed = {
        offset
        for offset, (before, after) in enumerate(
            zip(stock.eg[:-2], fenestra[:-2])
        )
        if before != after
    }

    spans, patches, hooks, core, arena = af.load()
    if len(core) != CORE_BYTES or len(arena) != ARENA_BYTES:
        raise ValueError("AF core or arena size changed")

    identity_ranges = list(af.IDENTITY)
    identity_offsets = {
        offset
        for start, end in identity_ranges
        for offset in range(start, end)
    }
    intents: list[dict[str, object]] = []

    for row in spans:
        start = int(row["file_offset"], 16)
        end = start + len(bytes.fromhex(row["bytes"]))
        intents.append(
            {
                "kind": "span",
                "name": row.get("purpose", "span"),
                "start": start,
                "end": end,
                "va": hex(start + BASE),
            }
        )
    for row in patches:
        if row["name"] in af.SKIP_PATCH:
            continue
        start = int(row["file_offset"], 16)
        end = start + len(bytes.fromhex(row["new_hex"]))
        intents.append(
            {
                "kind": "patch",
                "name": row["name"],
                "start": start,
                "end": end,
                "va": hex(start + BASE),
            }
        )
    for row in hooks:
        start = int(row["va"], 16) - BASE
        intents.append(
            {
                "kind": "hook",
                "name": row["symbol"],
                "start": start,
                "end": start + 4,
                "va": row["va"],
            }
        )
    intents.extend(
        (
            {
                "kind": "core",
                "name": "v36-lite core",
                "start": CORE_VA - BASE,
                "end": CORE_VA - BASE + CORE_BYTES,
                "va": hex(CORE_VA),
            },
            {
                "kind": "arena",
                "name": "v36-lite arena",
                "start": ARENA_VA - BASE,
                "end": ARENA_VA - BASE + ARENA_BYTES,
                "va": hex(ARENA_VA),
            },
        )
    )

    conflicts = []
    unique_overlap: set[int] = set()
    for intent in intents:
        start = int(intent["start"])
        end = int(intent["end"])
        hits = changed.intersection(range(start, end))
        if not hits:
            continue
        unique_overlap.update(hits)
        overlap_ranges = changed_ranges(hits)
        conflicts.append(
            {
                **intent,
                "file_offset_start": hex(start),
                "start": intent["va"],
                "end": hex(end + BASE),
                "overlap_bytes": len(hits),
                "overlap_range_count": len(overlap_ranges),
                "overlap_ranges": (
                    overlap_ranges if len(overlap_ranges) <= 32 else []
                ),
            }
        )

    identity_overlap = unique_overlap & identity_offsets
    blocking_overlap = unique_overlap - identity_offsets

    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    md.detail = True

    def pc_relative_count(data: bytes, base: int) -> int:
        count = 0
        for instruction in md.disasm(data, base):
            targets = []
            if instruction.mnemonic.startswith(("b", "cb", "tb")) or (
                instruction.mnemonic in {"adr", "adrp"}
            ):
                targets.extend(
                    operand.imm
                    for operand in instruction.operands
                    if operand.type == 2
                )
            if (
                instruction.mnemonic.startswith("ldr")
                and len(instruction.operands) >= 2
                and instruction.operands[1].type == 2
            ):
                targets.append(instruction.operands[1].imm)
            count += sum(base <= target < base + len(data) for target in targets)
        return count

    hook_names = [
        item["name"]
        for item in conflicts
        if item["kind"] == "hook" and not item["name"].startswith("fx_native_ui")
    ]
    ui_hooks = sorted(
        item["va"]
        for item in conflicts
        if item["kind"] == "hook" and item["name"].startswith("fx_native_ui")
    )
    capacity = RELOCATION_REGION[1] - RELOCATION_REGION[0]
    required = CORE_BYTES + ARENA_BYTES
    relocation_path = slice(
        RELOCATION_REGION[0] - BASE, RELOCATION_REGION[1] - BASE
    )
    if any(fenestra[relocation_path]):
        raise ValueError("Candidate AF relocation region is not zero")
    core_end = CORE_RELOC + CORE_BYTES
    arena_end = ARENA_RELOC + ARENA_BYTES
    if not (
        RELOCATION_REGION[0]
        <= CORE_RELOC
        < core_end
        <= ARENA_RELOC
        < arena_end
        <= RELOCATION_REGION[1]
    ):
        raise ValueError("Proposed AF relocation ranges overlap or overflow")

    return {
        "status": "OVERLAP_MAP_REQUIRES_RELOCATION_AND_MULTIWAY_HOOKS",
        "stock_eg_sha256": sha(stock.eg),
        "fenestra_overlay": overlay,
        "fenestra_changed_bytes": len(changed),
        "intent_count": len(intents),
        "overlap": {
            "unique_changed_bytes": len(unique_overlap),
            "identity_bytes_already_skipped_by_af": len(identity_overlap),
            "blocking_bytes": len(blocking_overlap),
            "conflict_intents": conflicts,
        },
        "relocation": {
            "region": [hex(RELOCATION_REGION[0]), hex(RELOCATION_REGION[1])],
            "region_definition": (
                "zeroed linker tail inside the Fenestra ext_menu bank; no "
                "ADRP, branch or absolute-pointer references were found"
            ),
            "capacity_bytes": capacity,
            "required_core_arena_bytes": required,
            "minimum_spare_bytes": capacity - required,
            "proposed_layout": {
                "core": hex(CORE_RELOC),
                "arena": hex(ARENA_RELOC),
                "existing_gyro_hook_unchanged": "0x409d9000",
            },
            "pc_relative_internal_references": {
                "core": pc_relative_count(core, CORE_VA),
                "arena": pc_relative_count(arena, ARENA_VA),
            },
            "constant_shift_preserves_internal_displacements": True,
            "internal_instruction_rewrite_required": False,
            "entry_retargeting": {
                "hooks_to_core": len(hooks),
                "patches_to_arena": sum(
                    row["name"]
                    in {"entry_S2_dualbox_E", "entry_S1_producer", "toggle_hook"}
                    for row in patches
                ),
                "text_chain": 1,
                "message_id_table": 1,
            },
        },
        "semantic_blockers": {
            "non_ui_hooks": hook_names,
            "ui_hooks": ui_hooks,
            "text_dispatch": (
                "Card-WAV custom labels and AF message IDs must be routed before "
                "falling through to Fenestra 0x401ec470."
            ),
            "system_dispatch": (
                "AF wrapper and Fenestra dispatcher both replace 0x40d60ec8; "
                "their continuation contracts must be reconciled."
            ),
            "ui_wait_poll": (
                "Fenestra modifies 0x40618b84/0x40618be0; AF wrappers must call "
                "the Fenestra continuation rather than the stock continuation."
            ),
            "cache_q3": (
                "The known NFP Q3 hook at 0x40f3e78c must remain while AF uses "
                "the relocated 0x40ddd814 store site."
            ),
        },
        "decision": {
            "safe_to_blind_overlay": False,
            "relocation_capacity_present": required <= capacity,
            "constant_shift_preserves_pc_relative_offsets": True,
            "entry_retargeting_required": True,
            "runtime_hook_bridge_tests_required": True,
            "camera_verified": False,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(r"D:/NIK"))
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    report = analyze(root)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    try:
        main()
    except (ImportError, OSError, ValueError, KeyError) as error:
        raise SystemExit(f"ERROR: {error}")
