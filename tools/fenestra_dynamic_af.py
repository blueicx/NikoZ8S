#!/usr/bin/env python3
"""Port Dynamic-area AF S/M/L detection into the Pure EL1 a1 image.

The upstream implementation is a Fenestra v4 native card module.  This module
keeps only the dynamic-area gates and the display-append behavior, relocates
the latter into the verified zero tail after the existing a1 AF code, and
rejects any image that is not the reviewed a1 baseline.
"""

from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass


BASE = 0x40160000
A1_MAIN_SHA256 = (
    "ec213ffd44678e4f8125881f7def0eb81487bd29aa0dc009bb676998b658aa55"
)
A1_MAIN_BYTES = 81_856_413
BUILD_ID_AT = 0x9E060
IDENTITY_SITES = (0x14EAA90, 0x4E04954, 0x4E10794)
HOOK_SITE = 0x40380470
HOOK_STOCK_WORD = 0xB9400688
HOOK_CAVE = 0x401DCA20
HOOK_TAIL_END = 0x401E2000
STOCK_LIST_BUILDER = 0x403805BC
STOCK_COMMON_TAIL = 0x40380574
UPSTREAM_MODULE_SHA256 = (
    "3e16bfa60050d183f14b7912776cdf4cedfcabfcf06742ab477ff682ffd62d4b"
)


@dataclass(frozen=True)
class Patch:
    name: str
    site: int
    old_word: int
    new_word: int


DYNAMIC_PATCHES: tuple[Patch, ...] = (
    Patch("D1-publish-387a", 0x40DB588C, 0x52870F41, 0x52870FC1),
    Patch("D2-publish-385a", 0x40DB58D0, 0x52870B49, 0x52870BC9),
    Patch("D3-publish-301a", 0x40DB5C28, 0x52860349, 0x528603C9),
    Patch("D4-valid-type", 0x40F18DE8, 0x52860B49, 0x52860BC9),
    Patch("D5-request-gate", 0x40E3E698, 0x52860B4B, 0x52860BCB),
    Patch("D6-flags-merge", 0x40F2CB34, 0x121F006A, 0x121F046A),
)

EXCLUDED_SITES = {
    0x40E2F7D8: "D7 forced seed write remains unresolved upstream",
    0x40DB0B74: "module-only seed injection hook is not established as required",
    0x40DFF688: "a1 already contains the v36-lite producer shim",
    0x403852C4: "a1 already contains the v36-lite single-point display patch",
}


class DynamicAfError(ValueError):
    """The baseline or relocation contract differs."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise DynamicAfError(message)


def encode_branch(site: int, target: int, *, link: bool = False) -> int:
    delta = target - site
    require(
        delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27),
        f"branch out of range: {site:#x} -> {target:#x}",
    )
    opcode = 0x94000000 if link else 0x14000000
    return opcode | ((delta >> 2) & 0x03FFFFFF)


def encode_cond_branch(
    site: int,
    target: int,
    condition: int,
) -> int:
    delta = target - site
    require(
        delta % 4 == 0 and -(1 << 20) <= delta < (1 << 20),
        f"conditional branch out of range: {site:#x} -> {target:#x}",
    )
    return 0x54000000 | (((delta >> 2) & 0x7FFFF) << 5) | (condition & 0xF)


def encode_cbnz_w(site: int, target: int, register: int) -> int:
    delta = target - site
    require(
        delta % 4 == 0 and -(1 << 20) <= delta < (1 << 20),
        f"CBNZ out of range: {site:#x} -> {target:#x}",
    )
    return 0x35000000 | (((delta >> 2) & 0x7FFFF) << 5) | register


class _Assembler:
    def __init__(self) -> None:
        self.entries: list[int | tuple[str, object]] = []
        self.labels: dict[str, int] = {}

    @property
    def address(self) -> int:
        return HOOK_CAVE + len(self.entries) * 4

    def word(self, value: int) -> None:
        self.entries.append(value & 0xFFFFFFFF)

    def label(self, name: str) -> None:
        require(name not in self.labels, f"duplicate label: {name}")
        self.labels[name] = self.address

    def b(self, label: str) -> None:
        self.entries.append(("b", label))

    def bl_abs(self, target: int) -> None:
        self.entries.append(("bl_abs", target))

    def b_abs(self, target: int) -> None:
        self.entries.append(("b_abs", target))

    def cbnz_w(self, label: str, register: int) -> None:
        self.entries.append(("cbnz", (label, register)))

    def b_cond(self, label: str, condition: int) -> None:
        self.entries.append(("b_cond", (label, condition)))

    def build(self) -> bytes:
        words: list[int] = []
        for index, entry in enumerate(self.entries):
            site = HOOK_CAVE + index * 4
            if isinstance(entry, int):
                words.append(entry)
                continue
            kind, payload = entry
            if kind == "bl_abs":
                words.append(encode_branch(site, int(payload), link=True))
            elif kind == "b_abs":
                words.append(encode_branch(site, int(payload)))
            elif kind == "b":
                words.append(encode_branch(site, self.labels[str(payload)]))
            elif kind == "cbnz":
                label, register = payload  # type: ignore[misc]
                words.append(
                    encode_cbnz_w(site, self.labels[str(label)], int(register))
                )
            elif kind == "b_cond":
                label, condition = payload  # type: ignore[misc]
                words.append(
                    encode_cond_branch(
                        site, self.labels[str(label)], int(condition)
                    )
                )
            else:
                raise DynamicAfError(f"unknown assembler entry: {kind}")
        return b"".join(struct.pack("<I", word) for word in words)


def build_hook_code() -> bytes:
    """Build the adapted native dynamic-handler tail.

    The instruction bodies are derived from the GPL-3.0 upstream module.
    Fenestra-private telemetry stores, D7, the seed hook and the alternate
    single-point patches are omitted.
    """
    code = _Assembler()
    code.word(0xB9432688)  # ldr w8, [x20, #0x324]
    code.cbnz_w("append", 8)

    code.label("zero")
    code.word(0xB9400688)  # ldr w8, [x20, #4]
    code.word(0x528000C9)  # mov w9, #6
    code.word(0xB90002A9)  # str w9, [x21]
    code.word(0x71000D1F)  # cmp w8, #3
    code.b_cond("zero_s3", 0)  # EQ
    code.word(0x7100091F)  # cmp w8, #2
    code.b_cond("zero_check4", 1)  # NE
    code.word(0x52800028)  # mov w8, #1
    code.b("zero_store")
    code.label("zero_s3")
    code.word(0x52800048)  # mov w8, #2
    code.b("zero_store")
    code.label("zero_check4")
    code.word(0x7100111F)  # cmp w8, #4
    code.b_cond("zero_default", 1)  # NE
    code.word(0x52800068)  # mov w8, #3
    code.b("zero_store")
    code.label("zero_default")
    code.word(0x52800008)  # mov w8, #0
    code.label("zero_store")
    code.word(0xB90246A8)  # str w8, [x21, #0x244]
    code.b_abs(STOCK_COMMON_TAIL)

    code.label("append")
    code.word(0xB9401689)  # ldr w9, [x20, #0x14]
    code.word(0xD10083FF)  # sub sp, sp, #0x20
    code.word(0xF90007E9)  # str x9, [sp, #8]
    code.word(0x528000A9)  # mov w9, #5
    code.word(0xB9001689)  # str w9, [x20, #0x14]
    code.word(0x2A1603E1)  # mov w1, w22
    code.word(0x528000E2)  # mov w2, #7
    code.word(0xAA1403E0)  # mov x0, x20
    code.word(0xAA1303E3)  # mov x3, x19
    code.bl_abs(STOCK_LIST_BUILDER)
    code.word(0xF94007E9)  # ldr x9, [sp, #8]
    code.word(0xB9001689)  # str w9, [x20, #0x14]
    code.word(0x910083FF)  # add sp, sp, #0x20
    code.word(0x2A0003F6)  # mov w22, w0
    code.word(0x528000E8)  # mov w8, #7
    code.word(0xB90002A8)  # str w8, [x21]
    code.word(0xB9400688)  # ldr w8, [x20, #4]
    code.word(0x7100091F)  # cmp w8, #2
    code.b_cond("append_s2", 0)  # EQ
    code.word(0x71000D1F)  # cmp w8, #3
    code.b_cond("append_s3", 0)  # EQ
    code.word(0x52800068)  # mov w8, #3
    code.b("append_store")
    code.label("append_s2")
    code.word(0x52800028)  # mov w8, #1
    code.b("append_store")
    code.label("append_s3")
    code.word(0x52800048)  # mov w8, #2
    code.label("append_store")
    code.word(0xB90246A8)  # str w8, [x21, #0x244]
    code.b_abs(STOCK_COMMON_TAIL)
    return code.build()


def read_word(image: bytes, va: int) -> int:
    offset = va - BASE
    require(0 <= offset <= len(image) - 4, f"word outside image: {va:#x}")
    return struct.unpack_from("<I", image, offset)[0]


def write_word(image: bytearray, va: int, value: int) -> None:
    offset = va - BASE
    require(0 <= offset <= len(image) - 4, f"word outside image: {va:#x}")
    struct.pack_into("<I", image, offset, value)


def compute_build_id(image: bytes | bytearray) -> int:
    body = bytearray(image)
    body[BUILD_ID_AT:BUILD_ID_AT + 4] = bytes(4)
    return struct.unpack_from("<I", hashlib.sha256(body).digest(), 0)[0] | 0x01000000


def rewrite_identity(
    image: bytes,
    identity: bytes,
) -> tuple[bytes, int]:
    require(len(image) == A1_MAIN_BYTES, "identity rewrite requires a1 MAIN size")
    require(
        len(identity) == 8 and identity.startswith(b"04.16."),
        "identity must be an eight-byte 04.16 tag",
    )
    output = bytearray(image)
    for site in IDENTITY_SITES:
        require(
            output[site:site + 8] == b"04.16.a1",
            f"identity site differs at {site:#x}",
        )
        output[site:site + 8] = identity
    build_id = compute_build_id(output)
    struct.pack_into("<I", output, BUILD_ID_AT, build_id)
    return bytes(output), build_id


def changed_ranges(before: bytes, after: bytes) -> list[dict[str, int]]:
    require(len(before) == len(after), "changed-range inputs differ in length")
    result: list[dict[str, int]] = []
    start = None
    for index, (left, right) in enumerate(zip(before, after)):
        if left != right and start is None:
            start = index
        elif left == right and start is not None:
            result.append(
                {
                    "start": start,
                    "end_exclusive": index,
                    "bytes": index - start,
                }
            )
            start = None
    if start is not None:
        result.append(
            {
                "start": start,
                "end_exclusive": len(before),
                "bytes": len(before) - start,
            }
        )
    return result


def allowed_change_ranges() -> list[dict[str, int]]:
    values = {
        (patch.site - BASE, patch.site - BASE + 4)
        for patch in DYNAMIC_PATCHES
    }
    values.add((HOOK_SITE - BASE, HOOK_SITE - BASE + 4))
    hook = build_hook_code()
    values.add((HOOK_CAVE - BASE, HOOK_CAVE - BASE + len(hook)))
    values.update((site, site + 8) for site in IDENTITY_SITES)
    values.add((BUILD_ID_AT, BUILD_ID_AT + 4))
    return [
        {"start": start, "end_exclusive": end}
        for start, end in sorted(values)
    ]


def apply(image: bytes) -> tuple[bytes, dict[str, object]]:
    require(len(image) == A1_MAIN_BYTES, "dynamic AF requires the a1 MAIN size")
    digest = hashlib.sha256(image).hexdigest()
    require(digest == A1_MAIN_SHA256, "dynamic AF requires the reviewed a1 MAIN")
    for patch in DYNAMIC_PATCHES:
        current = read_word(image, patch.site)
        require(
            current == patch.old_word,
            f"{patch.name}: expected {patch.old_word:#010x}, got {current:#010x}",
        )
    require(
        read_word(image, HOOK_SITE) == HOOK_STOCK_WORD,
        "dynamic display hook site differs from stock a1",
    )
    hook = build_hook_code()
    require(
        HOOK_CAVE + len(hook) <= HOOK_TAIL_END,
        "dynamic display hook exceeds the zero AF tail",
    )
    cave_start = HOOK_CAVE - BASE
    cave = image[cave_start:cave_start + len(hook)]
    require(not any(cave), "dynamic display hook cave is not zero")

    output = bytearray(image)
    for patch in DYNAMIC_PATCHES:
        write_word(output, patch.site, patch.new_word)
    output[cave_start:cave_start + len(hook)] = hook
    write_word(output, HOOK_SITE, encode_branch(HOOK_SITE, HOOK_CAVE))
    return bytes(output), {
        "status": "DYNAMIC_AF_RELOCATED",
        "baseline_sha256": A1_MAIN_SHA256,
        "upstream_module_sha256": UPSTREAM_MODULE_SHA256,
        "patches": [
            {
                "name": patch.name,
                "site": hex(patch.site),
                "old_word": hex(patch.old_word),
                "new_word": hex(patch.new_word),
            }
            for patch in DYNAMIC_PATCHES
        ],
        "hook_site": hex(HOOK_SITE),
        "hook_stock_word": hex(HOOK_STOCK_WORD),
        "hook_cave": hex(HOOK_CAVE),
        "hook_bytes": len(hook),
        "hook_sha256": hashlib.sha256(hook).hexdigest(),
        "stock_list_builder": hex(STOCK_LIST_BUILDER),
        "stock_common_tail": hex(STOCK_COMMON_TAIL),
        "excluded": {
            hex(site): reason for site, reason in EXCLUDED_SITES.items()
        },
        "camera_verified": False,
        "full_qemu": False,
    }
