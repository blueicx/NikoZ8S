"""Audit NikoZ8S and upstream RAW edits for a deterministic merge.

This is a static planning tool.  It reads an unmodified C 3.12 component and
the pinned upstream recipe, rejects unexpected overlaps, and defines the one
shared loader window that the future combined builder must write once.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
import struct

import meow_selector as selector


SHARED_LOADER_OFFSET = selector.TEXT_COPY_END_SITE - selector.IMAGE_BASE
UPSTREAM_LOADER_END = selector.UPSTREAM_RAW_CODE_CAVE_END
FINAL_LOADER_END = selector.PCM_BANK_END
STOCK_LOADER_BYTES = bytes.fromhex("09009652080100cb")


@dataclass(frozen=True)
class Span:
    source: str
    offset: int
    length: int
    purpose: str

    @property
    def end(self) -> int:
        return self.offset + self.length

    def overlaps(self, other: "Span") -> bool:
        return self.offset < other.end and other.offset < self.end


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def encode_loader_end(address: int) -> bytes:
    """Encode the two-instruction MOVZ/MOVK sequence used by both recipes."""

    require(0 < address <= 0xFFFFFFFF, "loader end does not fit a 32-bit VA")
    movz = 0xD2800000 | ((address & 0xFFFF) << 5) | 8
    movk = 0xF2A00000 | (((address >> 16) & 0xFFFF) << 5) | 8
    return struct.pack("<II", movz, movk)


def decode_loader_end(data: bytes) -> int:
    require(len(data) == 8, "loader window must be eight bytes")
    movz, movk = struct.unpack("<II", data)
    require(
        movz & 0xFFE0001F == 0xD2800008,
        "loader window does not begin with MOVZ x8",
    )
    require(
        movk & 0xFFE0001F == 0xF2A00008,
        "loader window does not continue with MOVK x8, lsl #16",
    )
    return (movz >> 5 & 0xFFFF) | ((movk >> 5 & 0xFFFF) << 16)


def _upstream_loader_row(profile: dict[str, object]) -> dict[str, object]:
    matches = [
        row
        for row in profile["patches"]
        if int(str(row["offset"]), 16) == SHARED_LOADER_OFFSET
    ]
    require(len(matches) == 1, "upstream profile must contain one shared loader row")
    row = matches[0]
    require(int(row["bytes"]) == 8, "upstream shared loader row must be eight bytes")
    return row


def analyze(
    component: bytes,
    upstream_profile: dict[str, object],
) -> dict[str, object]:
    """Resolve the shared edit and reject every other patch overlap."""

    layout = selector.build_firmware_layout()
    local_loader = next(
        patch
        for patch in layout.patches
        if patch.offset == SHARED_LOADER_OFFSET
    )
    require(
        local_loader.data == encode_loader_end(FINAL_LOADER_END),
        "NikoZ8S loader output changed",
    )
    require(
        decode_loader_end(local_loader.data) == FINAL_LOADER_END,
        "NikoZ8S loader output does not decode to the final endpoint",
    )

    upstream_loader = _upstream_loader_row(upstream_profile)
    upstream_expected = encode_loader_end(UPSTREAM_LOADER_END)
    require(
        sha256(upstream_expected) == upstream_loader["new_sha256"],
        "upstream loader output differs from the pinned 0x40970000 recipe",
    )
    local_c0312_stock_matches_upstream = (
        sha256(STOCK_LOADER_BYTES) == upstream_loader["old_sha256"]
    )

    loader_input = component[
        SHARED_LOADER_OFFSET : SHARED_LOADER_OFFSET + 8
    ]
    require(len(loader_input) == 8, "component ends before the shared loader")
    allowed_inputs = {
        str(item) for item in upstream_profile["loader_input_sha256"]
    }
    upstream_base_compatible = sha256(loader_input) in allowed_inputs

    upstream_spans: list[Span] = []
    for row in upstream_profile["patches"]:
        upstream_spans.append(
            Span(
                source="upstream",
                offset=int(str(row["offset"]), 16),
                length=int(row["bytes"]),
                purpose=str(row["purpose"]),
            )
        )

    local_spans = [
        Span(
            source="niko",
            offset=patch.offset,
            length=len(patch.data),
            purpose=patch.purpose,
        )
        for patch in layout.patches
    ]
    local_spans.append(
        Span(
            source="niko-reserved",
            offset=selector.PCM_BANK_START - selector.IMAGE_BASE,
            length=selector.PCM_BANK_END - selector.PCM_BANK_START,
            purpose="reserved custom PCM bank",
        )
    )

    conflicts: list[dict[str, object]] = []
    for upstream_span in upstream_spans:
        for local_span in local_spans:
            if upstream_span.overlaps(local_span):
                conflicts.append(
                    {
                        "upstream_offset": f"0x{upstream_span.offset:x}",
                        "upstream_bytes": upstream_span.length,
                        "upstream_purpose": upstream_span.purpose,
                        "niko_offset": f"0x{local_span.offset:x}",
                        "niko_bytes": local_span.length,
                        "niko_purpose": local_span.purpose,
                    }
                )

    expected_conflict = (
        SHARED_LOADER_OFFSET,
        SHARED_LOADER_OFFSET + 8,
    )
    require(
        len(conflicts) == 1,
        f"expected one shared-loader conflict, found {len(conflicts)}",
    )
    only = conflicts[0]
    require(
        int(str(only["upstream_offset"]), 16) == expected_conflict[0]
        and int(str(only["niko_offset"]), 16) == expected_conflict[0],
        "unexpected patch-window overlap",
    )

    merge_status = (
        "structurally_mergeable_pending_package_tests"
        if upstream_base_compatible
        else "blocked_by_upstream_base_mismatch"
    )
    return {
        "merge_status": merge_status,
        "upstream_base_compatible": upstream_base_compatible,
        "shared_loader": {
            "offset": f"0x{SHARED_LOADER_OFFSET:x}",
            "va": f"0x{selector.TEXT_COPY_END_SITE:08x}",
            "bytes": 8,
            "component_input_sha256": sha256(loader_input),
            "component_input_source": (
                "stock_component_supported_by_recipe"
                if sha256(loader_input) == upstream_loader["old_sha256"]
                else "upstream_raw_c0312"
                if upstream_base_compatible
                else "component_not_supported_by_upstream_recipe"
            ),
            "upstream_end": f"0x{UPSTREAM_LOADER_END:08x}",
            "upstream_output_sha256": sha256(upstream_expected),
            "final_end": f"0x{FINAL_LOADER_END:08x}",
            "final_output_bytes": local_loader.data.hex(),
            "final_output_sha256": sha256(local_loader.data),
            "resolution": (
                "write the NikoZ8S endpoint once after applying every "
                "non-loader upstream edit"
            ),
        },
        "upstream": {
            "profile_id": str(upstream_profile["id"]),
            "patches": len(upstream_spans),
            "code_bytes": int(upstream_profile["code_bytes"]),
            "code_sha256": str(upstream_profile["code_sha256"]),
            "c0312_stock_loader_matches_recipe": (
                local_c0312_stock_matches_upstream
            ),
            "raw_code_cave": {
                "start": f"0x{selector.UPSTREAM_RAW_CODE_CAVE_START:08x}",
                "end_exclusive": f"0x{selector.UPSTREAM_RAW_CODE_CAVE_END:08x}",
            },
        },
        "niko": {
            "patch_windows": len(layout.patches),
            "code_start": f"0x{layout.code.start:08x}",
            "code_end": f"0x{layout.code.end:08x}",
            "pcm_bank_start": f"0x{selector.PCM_BANK_START:08x}",
            "pcm_bank_end": f"0x{selector.PCM_BANK_END:08x}",
        },
        "conflicts": conflicts,
        "unexpected_conflicts": [],
        "blocking_reasons": (
            []
            if upstream_base_compatible
            else [
                (
                    "the pinned upstream recipe does not accept this "
                    "component's reviewed loader input"
                )
            ]
        ),
        "merge_order": [
            "apply every upstream RAW edit",
            "apply every NikoZ8S edit at its reviewed offset",
            "write the shared loader endpoint last with 0x40a20000",
        ],
        "package_built": False,
        "runtime_verified": False,
        "camera_verified": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("component", type=Path)
    parser.add_argument("--upstream-profile", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    args = parser.parse_args()

    component = args.component.read_bytes()
    profile = json.loads(args.upstream_profile.read_text(encoding="utf-8"))
    result = analyze(component, profile)
    result["component"] = {
        "path": str(args.component),
        "bytes": len(component),
        "sha256": sha256(component),
    }
    result["upstream_profile"] = str(args.upstream_profile)
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "json": str(args.json),
                "json_sha256": sha256(args.json.read_bytes()),
                "shared_loader": result["shared_loader"],
                "merge_status": result["merge_status"],
                "conflicts": len(result["conflicts"]),
                "camera_verified": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
