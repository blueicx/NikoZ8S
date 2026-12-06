#!/usr/bin/env python3
"""Compose v36-lite single-point AF onto a Fenestra r31 C 3.11 EG image.

The AF core and arena are moved into a zeroed linker tail inside Fenestra's
ext_menu bank. AF hooks are retargeted, while shared Fenestra hooks remain in
place and call through AF trampolines. Menu text gets a three-way dispatcher:
card custom text remains in its existing chain, AF IDs go to its text stub and
everything else falls through to Fenestra.
"""

from __future__ import annotations

import binascii
import hashlib
import json
import struct
from pathlib import Path


BASE = 0x40160000
STOCK_EG_SHA256 = "f85e0138e2f5e660ece8560de62e0d12cb795e0e14983e50f20b61dce906c46c"
OLD_CORE = 0x401A0000
OLD_ARENA = 0x401E4000
NEW_CORE = 0x401DA000
NEW_ARENA = 0x401DAC00
TEXT_DISPATCHER = 0x401DCA00
EXT_MENU_END = 0x401E2000
FENESTRA_TEXT = 0x401EC470
SHARED_HOOKS = {
    0x4032E130,
    0x40D60EC8,
    0x40618B84,
    0x40618BE0,
}
SHARED_CONTINUATIONS = {
    # Fenestra system dispatcher -> AF system veneer after its event handling.
    0x401EC698: (0x401FDE40, NEW_CORE + 0xCC),
    # Fenestra wait wrapper -> AF wait trampoline -> stock wait.
    0x40196D50: (0x403D7350, NEW_CORE + 0xDC),
    # Fenestra poll wrapper -> AF poll trampoline -> stock poll.
    0x40196750: (0x403D71D4, NEW_CORE + 0xD0),
}
Q3_ORIGIN_SITE = 0xDDE78C
Q3_RELOC_SITE = 0xDDD814
Q3_STORE_WORD = 0xB9037A60
Q3_DISPLACED_CONFLICT = 0x40F3E78C
IDENTITY = (
    (0xEB29FC, 0xEB2A08),
    (0x14EAA90, 0x14EAA98),
    (0x4E04954, 0x4E0495C),
    (0x311C6B8, 0x311C6C0),
)
SKIP_PATCH = {"public_version", "identity_runtime", "identity_trailer"}
SKIP_SPAN = {0xEB29FC, 0x14EAA90, 0x4E04954}
MSGID_OLD = 0x0C41
MSGID_NEW = 0x0CB2
MSGID_SITES = (0x311A15C, 0x311A60C, 0x393A0C4, 0x393A0CC, 0x393AE2C, 0x393AE34)


class MergeError(ValueError):
    """An input changed or a merge invariant failed."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise MergeError(message)


def branch_target(va: int, word: int) -> int:
    require(word >> 26 in (0x05, 0x25), f"not a B/BL at {va:#x}")
    displacement = word & 0x03FFFFFF
    if displacement & 0x02000000:
        displacement -= 0x04000000
    return va + displacement * 4


def encode_branch(site: int, target: int, link: bool = False) -> bytes:
    delta = target - site
    require(
        delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27),
        f"branch out of range: {site:#x} -> {target:#x}",
    )
    opcode = 0x94000000 if link else 0x14000000
    return struct.pack("<I", opcode | ((delta >> 2) & 0x03FFFFFF))


def encode_cond_branch(site: int, target: int, condition: int = 0) -> bytes:
    delta = target - site
    require(
        delta % 4 == 0 and -(1 << 20) <= delta < (1 << 20),
        f"conditional branch out of range: {site:#x} -> {target:#x}",
    )
    immediate = (delta >> 2) & 0x7FFFF
    return struct.pack("<I", 0x54000000 | (immediate << 5) | (condition & 0xF))


def encode_cmp_w1(immediate: int) -> bytes:
    return struct.pack("<I", 0x71000000 | (immediate << 10) | (1 << 5) | 31)


def append_crc(body: bytes | bytearray) -> bytes:
    value = bytes(body)
    return value + binascii.crc_hqx(value, 0).to_bytes(2, "big")


class AfSource:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.spans = json.loads(
            (data_dir / "af0447-spans-lite.json").read_text(encoding="utf-8")
        )["spans"]
        self.patches = json.loads(
            (data_dir / "patches-lite.json").read_text(encoding="utf-8")
        )["patches"]
        hooks_doc = json.loads(
            (data_dir / "core-lite-hooks.json").read_text(encoding="utf-8")
        )
        self.hooks = hooks_doc["hooks"]
        self.core = (data_dir / "core_lite.bin").read_bytes()
        self.arena = (data_dir / "arena_v35.bin").read_bytes()
        require(len(self.core) == 1_552, "AF core size changed")
        require(len(self.arena) == 7_600, "AF arena size changed")
        require(sha256(self.core) == hooks_doc["code_sha256"], "AF core SHA-256 changed")
        require(len(self.hooks) == 33, "AF hook count changed")


def _identity_offsets() -> set[int]:
    return {
        offset
        for start, end in IDENTITY
        for offset in range(start, end)
    }


def _forced_offsets() -> set[int]:
    result = _identity_offsets()
    result.update(
        offset
        for va in SHARED_HOOKS
        for offset in range(va - BASE, va - BASE + 4)
    )
    return result


def _detect_q3(eg: bytes) -> dict[str, int] | None:
    site = Q3_ORIGIN_SITE
    word = struct.unpack_from("<I", eg, site)[0]
    if word >> 26 != 0x05:
        return None
    stub = branch_target(site + BASE, word)
    expected = site + BASE + 4
    start = stub - BASE
    for index in range(0, 0x40, 4):
        candidate = struct.unpack_from("<I", eg, start + index)[0]
        if candidate >> 26 == 0x05 and branch_target(stub + index, candidate) == expected:
            return {
                "site": site,
                "stub": stub,
                "ret_va": stub + index,
                "ret_target": expected,
            }
    raise MergeError("AF Q3 hook has no return branch")


def _relocate_q3(eg: bytearray, q3: dict[str, int]) -> dict[str, object]:
    site = Q3_RELOC_SITE
    word = struct.unpack_from("<I", eg, site)[0]
    require(word == Q3_STORE_WORD, "Q3 relocation site changed")
    eg[site:site + 4] = encode_branch(site + BASE, q3["stub"])
    eg[q3["ret_va"] - BASE:q3["ret_va"] - BASE + 4] = encode_branch(
        q3["ret_va"], site + BASE + 4
    )
    return {
        "site": hex(site + BASE),
        "stub": hex(q3["stub"]),
        "return_site": hex(q3["ret_va"]),
        "return_target": hex(site + BASE + 4),
    }


def _write_checked(
    output: bytearray,
    base_image: bytes,
    stock_eg: bytes,
    start: int,
    expected: bytes,
    replacement: bytes,
    forced: set[int],
    label: str,
    touched: set[int],
    overwrite: set[int] | None = None,
) -> None:
    require(len(expected) == len(replacement), f"{label}: unequal replacement")
    overwrite = overwrite or set()
    for index, new_byte in enumerate(replacement):
        at = start + index
        old_byte = expected[index]
        base_byte = base_image[at]
        if at in overwrite:
            if output[at] != new_byte:
                output[at] = new_byte
                touched.add(at)
            continue
        if new_byte == old_byte or at in forced:
            continue
        if base_byte == new_byte:
            continue
        require(
            base_byte == old_byte,
            f"{label}: Fenestra changed byte {BASE + at:#x} "
            f"from {old_byte:02x} to {base_byte:02x}; AF wants {new_byte:02x}",
        )
        output[at] = new_byte
        touched.add(at)


def _retarget_arena_entries(
    patches: list[dict[str, object]],
) -> dict[str, bytes]:
    targets = {}
    for patch in patches:
        if patch["name"] not in {"entry_S2_dualbox_E", "entry_S1_producer", "toggle_hook"}:
            continue
        site = int(str(patch["va"]), 16)
        word = int.from_bytes(bytes.fromhex(str(patch["new_hex"])), "little")
        target = branch_target(site, word)
        require(
            OLD_ARENA <= target < OLD_ARENA + 7_600,
            f"{patch['name']}: AF entry does not target the old arena",
        )
        targets[str(patch["name"])] = encode_branch(
            site,
            NEW_ARENA + (target - OLD_ARENA),
            link=(word >> 26 == 0x25),
        )
    require(len(targets) == 3, "AF arena entry count changed")
    return targets


def _retarget_hooks(hooks: list[dict[str, object]], core_size: int) -> dict[int, bytes]:
    result = {}
    for hook in hooks:
        site = int(str(hook["va"]), 16)
        if site in SHARED_HOOKS:
            continue
        word = int.from_bytes(bytes.fromhex(str(hook["after"])), "little")
        target = branch_target(site, word)
        require(
            OLD_CORE <= target < OLD_CORE + core_size,
            f"{hook['symbol']}: hook target is outside AF core",
        )
        result[site] = encode_branch(
            site,
            NEW_CORE + (target - OLD_CORE),
            link=(word >> 26 == 0x25),
        )
    require(len(result) == 29, "non-shared AF hook count changed")
    return result


def _remap_message_id(core: bytearray) -> dict[str, object]:
    old_cmp = encode_cmp_w1(MSGID_OLD)
    new_cmp = encode_cmp_w1(MSGID_NEW)
    hits = [
        offset
        for offset in range(0, len(core) - 3, 4)
        if core[offset:offset + 4] == old_cmp
    ]
    require(len(hits) == 1, "AF core message-ID compare changed")
    core[hits[0]:hits[0] + 4] = new_cmp
    table_hits = 0
    for index in range(3):
        offset = 0x5C8 + index * 4
        if struct.unpack_from("<I", core, offset)[0] == MSGID_OLD:
            struct.pack_into("<I", core, offset, MSGID_NEW)
            table_hits += 1
    require(table_hits == 1, "AF core message-ID table changed")
    return {
        "old": hex(MSGID_OLD),
        "new": hex(MSGID_NEW),
        "compare_va": hex(NEW_CORE + hits[0]),
        "table_entries": table_hits,
    }


def _map_old_address(value: int, core_size: int, arena_size: int) -> int | None:
    if OLD_CORE <= value < OLD_CORE + core_size:
        return NEW_CORE + value - OLD_CORE
    if OLD_ARENA <= value < OLD_ARENA + arena_size:
        return NEW_ARENA + value - OLD_ARENA
    return None


def _retarget_embedded_addresses(
    eg: bytearray, touched: set[int], core_size: int, arena_size: int
) -> list[dict[str, str]]:
    changes = []
    excluded = set(range(NEW_CORE - BASE, NEW_CORE - BASE + core_size))
    excluded.update(range(NEW_ARENA - BASE, NEW_ARENA - BASE + arena_size))
    for offset in sorted(touched):
        if offset in excluded:
            continue
        if offset % 4:
            continue
        word = struct.unpack_from("<I", eg, offset)[0]
        if word >> 26 in (0x05, 0x25):
            site = BASE + offset
            target = branch_target(site, word)
            mapped = _map_old_address(target, core_size, arena_size)
            if mapped is not None:
                eg[offset:offset + 4] = encode_branch(
                    site, mapped, link=(word >> 26 == 0x25)
                )
                changes.append(
                    {"kind": "branch", "site": hex(site), "from": hex(target), "to": hex(mapped)}
                )
        if offset % 8 == 0 and offset + 8 <= len(eg):
            pointer = struct.unpack_from("<Q", eg, offset)[0]
            mapped = _map_old_address(pointer, core_size, arena_size)
            if mapped is not None:
                struct.pack_into("<Q", eg, offset, mapped)
                changes.append(
                    {
                        "kind": "pointer",
                        "site": hex(BASE + offset),
                        "from": hex(pointer),
                        "to": hex(mapped),
                    }
                )
    return changes


def _text_dispatch_bytes() -> bytes:
    af_text = NEW_CORE + 0x40
    return b"".join(
        (
            encode_cmp_w1(0x0C40),
            encode_cond_branch(TEXT_DISPATCHER + 4, af_text),
            encode_cmp_w1(0x0CB2),
            encode_cond_branch(TEXT_DISPATCHER + 0xC, af_text),
            encode_branch(TEXT_DISPATCHER + 0x10, FENESTRA_TEXT),
        )
    )


def _validate_shared_continuations(eg: bytearray) -> None:
    for site, (expected_target, _) in SHARED_CONTINUATIONS.items():
        word = struct.unpack_from("<I", eg, site - BASE)[0]
        require(word >> 26 == 0x25, f"shared continuation {site:#x} is not BL")
        target = branch_target(site, word)
        require(target == expected_target, f"shared continuation {site:#x} target changed")
    text_word = struct.unpack_from("<I", eg, 0x4032E130 - BASE)[0]
    require(
        branch_target(0x4032E130, text_word) == FENESTRA_TEXT,
        "Fenestra text hook target changed",
    )


def merge(stock_eg: bytes, fenestra_eg: bytes, af_data: Path) -> tuple[bytes, dict[str, object]]:
    require(len(stock_eg) == 81_807_711, "stock EG length changed")
    require(len(fenestra_eg) == len(stock_eg), "Fenestra EG length changed")
    require(sha256(stock_eg) == STOCK_EG_SHA256, "stock EG identity changed")
    af = AfSource(af_data)
    base_image = bytes(fenestra_eg[:-2])
    output = bytearray(base_image)
    forced = _forced_offsets()
    touched: set[int] = set()
    q3_overwrite = {
        offset
        for offset in range(
            Q3_DISPLACED_CONFLICT - BASE,
            Q3_DISPLACED_CONFLICT - BASE + 4,
        )
    }

    # Apply only bytes that AF changes relative to stock. Existing Fenestra
    # values that equal stock are compatible; forced overlaps are bridged later.
    for span in af.spans:
        start = int(str(span["file_offset"]), 16)
        if start in SKIP_SPAN:
            continue
        replacement = bytes.fromhex(str(span["bytes"]))
        expected = stock_eg[start:start + len(replacement)]
        _write_checked(
            output,
            base_image,
            stock_eg,
            start,
            expected,
            replacement,
            forced,
            f"span {span.get('purpose', start)}",
            touched,
            overwrite=q3_overwrite,
        )

    arena_entries = _retarget_arena_entries(af.patches)
    for patch in af.patches:
        if patch["name"] in SKIP_PATCH:
            continue
        start = int(str(patch["file_offset"]), 16)
        expected = bytes.fromhex(str(patch["old_hex"]))
        replacement = arena_entries.get(str(patch["name"]), bytes.fromhex(str(patch["new_hex"])))
        _write_checked(
            output,
            base_image,
            stock_eg,
            start,
            expected,
            replacement,
            forced,
            f"patch {patch['name']}",
            touched,
        )

    hooks = _retarget_hooks(af.hooks, len(af.core))
    for hook in af.hooks:
        site = int(str(hook["va"]), 16)
        if site in SHARED_HOOKS:
            continue
        expected = bytes.fromhex(str(hook["before"]))
        _write_checked(
            output,
            base_image,
            stock_eg,
            site - BASE,
            expected,
            hooks[site],
            forced,
            f"hook {hook['symbol']}",
            touched,
        )

    for start, blob in ((NEW_CORE, af.core), (NEW_ARENA, af.arena)):
        offset = start - BASE
        require(not any(output[offset:offset + len(blob)]), f"relocation target {start:#x} is not zero")
        output[offset:offset + len(blob)] = blob

    relocated_core = bytearray(af.core)
    msgid = _remap_message_id(relocated_core)
    output[NEW_CORE - BASE:NEW_CORE - BASE + len(af.core)] = relocated_core

    q3 = _detect_q3(base_image)
    require(q3 is not None, "Fenestra/NFP Q3 hook is missing")
    q3_report = _relocate_q3(output, q3)
    touched.update(range(q3["ret_va"] - BASE, q3["ret_va"] - BASE + 4))
    touched.update(range(Q3_RELOC_SITE, Q3_RELOC_SITE + 4))

    _validate_shared_continuations(output)
    dispatcher = _text_dispatch_bytes()
    dispatcher_offset = TEXT_DISPATCHER - BASE
    require(
        not any(output[dispatcher_offset:dispatcher_offset + len(dispatcher)]),
        "text dispatcher region is not zero",
    )
    output[dispatcher_offset:dispatcher_offset + len(dispatcher)] = dispatcher
    output[0x4032E130 - BASE:0x4032E130 - BASE + 4] = encode_branch(
        0x4032E130, TEXT_DISPATCHER
    )

    continuation_changes = {}
    for site, (_, target) in SHARED_CONTINUATIONS.items():
        output[site - BASE:site - BASE + 4] = encode_branch(site, target, link=True)
        continuation_changes[hex(site)] = hex(target)

    embedded = _retarget_embedded_addresses(
        output, touched, len(af.core), len(af.arena)
    )
    final_eg = append_crc(output)
    require(binascii.crc_hqx(final_eg, 0) == 0, "merged EG CRC is invalid")
    require(
        not (
            OLD_CORE <= NEW_CORE < OLD_CORE + len(af.core)
            or OLD_ARENA <= NEW_CORE < OLD_ARENA + len(af.arena)
            or OLD_CORE <= NEW_ARENA < OLD_CORE + len(af.core)
            or OLD_ARENA <= NEW_ARENA < OLD_ARENA + len(af.arena)
        ),
        "relocation target overlaps an AF source range",
    )

    report = {
        "status": "FENESTRA_R31_AF_RELOCATED",
        "stock_eg_sha256": sha256(stock_eg),
        "input_fenestra_eg_sha256": sha256(fenestra_eg),
        "output_eg_sha256": sha256(final_eg),
        "af_data_dir": str(af_data),
        "core": {
            "old": hex(OLD_CORE),
            "new": hex(NEW_CORE),
            "bytes": len(af.core),
            "internal_relative_references_preserved": True,
        },
        "arena": {
            "old": hex(OLD_ARENA),
            "new": hex(NEW_ARENA),
            "bytes": len(af.arena),
            "internal_relative_references_preserved": True,
        },
        "text_dispatcher": {
            "va": hex(TEXT_DISPATCHER),
            "af_ids": ["0x0c40", "0x0cb2"],
            "af_target": hex(NEW_CORE + 0x40),
            "fallback": hex(FENESTRA_TEXT),
        },
        "shared_hooks_preserved": [hex(va) for va in sorted(SHARED_HOOKS)],
        "shared_continuations": continuation_changes,
        "nfp_q3": q3_report,
        "message_id": msgid,
        "touched_bytes": len(touched),
        "embedded_address_retargets": embedded,
        "crc16": "PASS",
        "camera_verified": False,
        "full_qemu": False,
        "single_point_af_included": True,
    }
    return final_eg, report
