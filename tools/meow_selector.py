"""Generate and describe the Z8 C 3.12 mode/speed-aware selector layout.

This module emits AArch64 words for offline inspection and creates a precise
patch manifest. It never reads Nikon firmware, writes a firmware package, or
executes target code.
"""

from __future__ import annotations

from dataclasses import dataclass
import struct

from meow_policy import (
    AUDIO_CLASS_TO_SOUND_ID,
    AudioClass,
    SCHEDULER_DURATION_US,
)


IMAGE_BASE = 0x40160000
CODE_CAVE_START = 0x40980000
CODE_CAVE_END = 0x40990000
PCM_BANK_START = 0x409A0000
PCM_BANK_END = 0x40A20000

UPSTREAM_RAW_CODE_CAVE_START = 0x40960000
UPSTREAM_RAW_CODE_CAVE_END = 0x40970000
TEXT_COPY_END_SITE = 0x41184D8C

SELECTOR_CALL_SITES = (0x40F80C64, 0x40F80F14)
STOCK_SELECTOR = 0x40F9CE08
DISPATCH = 0x40F9CEC8
PLAYBACK_STATE_GETTER = 0x40F9D0EC
PROPERTY_GETTER = 0x41012CEC
SETTING_GETTER = 0x408564EC
CLOCK_GETTER = 0x40C7C778
DURATION_ESTIMATOR = 0x40E31718
STOCK_DURATION_BODY = 0x40E34D2C

PROPERTY_CONTEXT = 0x0A029CAE6C
SOUND_SETTING_PROPERTY = 0x02006101
RELEASE_MODE_PROPERTY = 0x00002126
LOW_SPEED_PROPERTY = 0x06001721
HIGH_SPEED_PROPERTY = 0x060017BD
LAST_SOUND_ID_GLOBAL = 0x0A03BC700C
PLAYBACK_END_GLOBAL = 0x0A03BC7018

ADDRESS_TABLE = 0x43FB7DA0
LENGTH_TABLE = 0x43FB7E70


DESIGN_PCM_BYTES: dict[AudioClass, int] = {
    AudioClass.FULL_PHRASE: 220_800,
    AudioClass.COMPACT_PHRASE: 154_752,
    AudioClass.SINGLE_MEOW: 59_520,
    AudioClass.SHORT_MEOW: 28_800,
    AudioClass.CHIRP: 9_600,
}


def _imm(value: int, bits: int, signed: bool = False) -> int:
    if signed:
        low = -(1 << (bits - 1))
        high = (1 << (bits - 1)) - 1
    else:
        low = 0
        high = (1 << bits) - 1
    if not low <= value <= high:
        raise ValueError(f"immediate {value:#x} does not fit {bits} bits")
    return value & ((1 << bits) - 1)


class A64Block:
    """Small checked AArch64 encoder for the instructions used by this layout."""

    def __init__(self, va: int) -> None:
        self.va = va
        self.items: list[int | tuple[int, object]] = []
        self.labels: dict[str, int] = {}

    @property
    def here(self) -> int:
        return self.va + 4 * len(self.items)

    def label(self, name: str) -> None:
        if name in self.labels:
            raise ValueError(f"duplicate label: {name}")
        self.labels[name] = self.here

    def _word(self, word: int) -> None:
        self.items.append(word)

    def _relative(self, make: object) -> None:
        self.items.append((self.here, make))

    def _target(self, target: str | int) -> int:
        return self.labels[target] if isinstance(target, str) else target

    def mov_w(self, rd: int, value: int) -> None:
        self._word(0x52800000 | _imm(value, 16) << 5 | rd)

    def movk_w16(self, rd: int, value: int) -> None:
        self._word(0x72A00000 | _imm(value, 16) << 5 | rd)

    def mov_x64(self, rd: int, value: int) -> None:
        self._word(0xD2800000 | (value & 0xFFFF) << 5 | rd)
        for index in (1, 2, 3):
            self._word(
                0xF2800000
                | index << 21
                | ((value >> (16 * index)) & 0xFFFF) << 5
                | rd
            )

    def mov_wr(self, rd: int, rm: int) -> None:
        self._word(0x2A0003E0 | rm << 16 | rd)

    def mov_xr(self, rd: int, rm: int) -> None:
        self._word(0xAA0003E0 | rm << 16 | rd)

    def sub_sp(self, value: int) -> None:
        self._word(0xD1000000 | _imm(value, 12) << 10 | 31 << 5 | 31)

    def add_sp(self, value: int) -> None:
        self._word(0x91000000 | _imm(value, 12) << 10 | 31 << 5 | 31)

    def add_xi(self, rd: int, rn: int, value: int) -> None:
        self._word(
            0x91000000 | _imm(value, 12) << 10 | rn << 5 | rd
        )

    def cmp_wi(self, rn: int, value: int) -> None:
        self._word(0x7100001F | _imm(value, 12) << 10 | rn << 5)

    def cmp_w(self, rn: int, rm: int) -> None:
        self._word(0x6B00001F | rm << 16 | rn << 5)

    def cmp_x(self, rn: int, rm: int) -> None:
        self._word(0xEB00001F | rm << 16 | rn << 5)

    def ldr_x(self, rt: int, rn: int, offset: int = 0) -> None:
        self._word(
            0xF9400000
            | _imm(offset // 8, 12) << 10
            | rn << 5
            | rt
        )

    def str_x(self, rt: int, rn: int, offset: int = 0) -> None:
        self._word(
            0xF9000000
            | _imm(offset // 8, 12) << 10
            | rn << 5
            | rt
        )

    def ldr_w(self, rt: int, rn: int, offset: int = 0) -> None:
        self._word(
            0xB9400000
            | _imm(offset // 4, 12) << 10
            | rn << 5
            | rt
        )

    def stp_x(self, rt: int, rt2: int, offset: int) -> None:
        self._word(
            0xA9000000
            | _imm(offset // 8, 7, True) << 15
            | rt2 << 10
            | 31 << 5
            | rt
        )

    def ldp_x(self, rt: int, rt2: int, offset: int) -> None:
        self._word(
            0xA9400000
            | _imm(offset // 8, 7, True) << 15
            | rt2 << 10
            | 31 << 5
            | rt
        )

    def b(self, target: str | int) -> None:
        self._relative(
            lambda pc: 0x14000000
            | _imm((self._target(target) - pc) >> 2, 26, True)
        )

    def bl(self, target: str | int) -> None:
        self._relative(
            lambda pc: 0x94000000
            | _imm((self._target(target) - pc) >> 2, 26, True)
        )

    def b_cond(self, condition: str, target: str | int) -> None:
        codes = {
            "eq": 0,
            "ne": 1,
            "hs": 2,
            "lo": 3,
            "hi": 8,
            "ls": 9,
        }
        self._relative(
            lambda pc: 0x54000000
            | _imm((self._target(target) - pc) >> 2, 19, True) << 5
            | codes[condition]
        )

    def cbz_w(self, rt: int, target: str | int) -> None:
        self._relative(
            lambda pc: 0x34000000
            | _imm((self._target(target) - pc) >> 2, 19, True) << 5
            | rt
        )

    def cbnz_w(self, rt: int, target: str | int) -> None:
        self._relative(
            lambda pc: 0x35000000
            | _imm((self._target(target) - pc) >> 2, 19, True) << 5
            | rt
        )

    def ret(self) -> None:
        self._word(0xD65F03C0)

    def words(self) -> list[int]:
        result: list[int] = []
        for item in self.items:
            if isinstance(item, int):
                result.append(item)
            else:
                pc, make = item
                result.append(make(pc))
        return result

    def bytes(self) -> bytes:
        return b"".join(struct.pack("<I", word) for word in self.words())


def _emit_property_read(
    block: A64Block,
    property_id: int,
    *,
    generic: bool,
) -> None:
    block.mov_w(0, property_id & 0xFFFF)
    block.movk_w16(0, property_id >> 16)
    if generic:
        block.mov_x64(1, PROPERTY_CONTEXT)
        block.mov_w(2, 0x0122 if property_id == SOUND_SETTING_PROPERTY else 0x0123)
    block.bl(PROPERTY_GETTER if generic else SETTING_GETTER)


@dataclass(frozen=True)
class SelectorCode:
    start: int
    end: int
    bytes: bytes
    labels: dict[str, int]
    resource_address_handlers: dict[AudioClass, int]
    resource_length_handlers: dict[AudioClass, int]
    duration_handler: int
    pcm_slots: dict[AudioClass, tuple[int, int]]


@dataclass(frozen=True)
class PatchWindow:
    offset: int
    data: bytes
    purpose: str


@dataclass(frozen=True)
class FirmwareLayout:
    code: SelectorCode
    patches: tuple[PatchWindow, ...]
    pcm_bank_start: int
    pcm_bank_end: int


def _resource_handlers(
    block: A64Block,
    pcm_slots: dict[AudioClass, tuple[int, int]],
) -> tuple[dict[AudioClass, int], dict[AudioClass, int]]:
    address_handlers: dict[AudioClass, int] = {}
    length_handlers: dict[AudioClass, int] = {}

    for audio_class in AudioClass:
        address_handlers[audio_class] = block.here
        block.label(f"address_{audio_class.value}")
        block.mov_x64(0, pcm_slots[audio_class][0])
        block.ret()

    for audio_class in AudioClass:
        length_handlers[audio_class] = block.here
        block.label(f"length_{audio_class.value}")
        byte_count = pcm_slots[audio_class][1]
        block.mov_w(0, byte_count & 0xFFFF)
        if byte_count > 0xFFFF:
            block.movk_w16(0, byte_count >> 16)
        block.ret()

    return address_handlers, length_handlers


def build_selector_code(
    start: int = CODE_CAVE_START,
) -> SelectorCode:
    """Build the selector, duration trampoline and ten resource getters."""

    if not CODE_CAVE_START <= start < CODE_CAVE_END:
        raise ValueError("selector code must start inside C3.12 cave")

    pcm_slots: dict[AudioClass, tuple[int, int]] = {}
    cursor = PCM_BANK_START
    for audio_class in AudioClass:
        size = DESIGN_PCM_BYTES[audio_class]
        if cursor % 0x100:
            cursor = (cursor + 0xFF) & ~0xFF
        pcm_slots[audio_class] = (cursor, size)
        cursor += size
    if cursor > PCM_BANK_END:
        raise ValueError("custom PCM bank exceeds reserved cave")

    block = A64Block(start)
    block.label("selector_wrapper")
    block.sub_sp(0x20)
    block.stp_x(19, 30, 0x10)

    # Repeat the stock busy check. The two original callers already perform
    # this check, but the wrapper must remain safe if either surrounding path
    # changes or another hook reaches it.
    block.bl(PLAYBACK_STATE_GETTER)
    block.cbnz_w(0, "return")

    _emit_property_read(block, SOUND_SETTING_PROPERTY, generic=True)
    block.cmp_wi(0, 5)
    block.b_cond("hs", "stock")

    _emit_property_read(block, RELEASE_MODE_PROPERTY, generic=True)
    block.cmp_wi(0, 6)
    block.b_cond("hi", "stock")
    block.cmp_wi(0, 0)
    block.b_cond("eq", "continuous_low")
    block.cmp_wi(0, 1)
    block.b_cond("eq", "continuous_high")
    block.cmp_wi(0, 2)
    block.b_cond("eq", "select_full")
    block.b("select_chirp")

    # ReleaseSpeedContLow stored code.
    block.label("continuous_low")
    _emit_property_read(block, LOW_SPEED_PROPERTY, generic=False)
    block.cbz_w(0, "select_compact")
    block.cmp_wi(0, 3)
    block.b_cond("lo", "select_single")
    block.cmp_wi(0, 6)
    block.b_cond("lo", "select_short")
    block.cmp_wi(0, 7)
    block.b_cond("eq", "select_chirp")
    block.cmp_wi(0, 9)
    block.b_cond("eq", "select_chirp")
    block.b("stock")

    # ReleaseSpeedContHigh stored codes 9/11/14/19 all share chirp. The
    # actual speed still controls cadence because frames arrive at 100, 83.3,
    # 66.7 or 50 ms while the scheduler window remains 100 ms.
    block.label("continuous_high")
    _emit_property_read(block, HIGH_SPEED_PROPERTY, generic=False)
    block.cmp_wi(0, 9)
    block.b_cond("eq", "select_chirp")
    block.cmp_wi(0, 11)
    block.b_cond("eq", "select_chirp")
    block.cmp_wi(0, 14)
    block.b_cond("eq", "select_chirp")
    block.cmp_wi(0, 19)
    block.b_cond("eq", "select_chirp")
    block.b("stock")

    for name, audio_class in (
        ("select_full", AudioClass.FULL_PHRASE),
        ("select_compact", AudioClass.COMPACT_PHRASE),
        ("select_single", AudioClass.SINGLE_MEOW),
        ("select_short", AudioClass.SHORT_MEOW),
        ("select_chirp", AudioClass.CHIRP),
    ):
        block.label(name)
        block.mov_w(19, AUDIO_CLASS_TO_SOUND_ID[audio_class])
        if audio_class is AudioClass.FULL_PHRASE:
            block.b("dispatch")
        else:
            block.b("deadline_guard")

    # A change of sound class starts a new burst immediately. Within one
    # class, the absolute playback end stored by the stock dispatcher is the
    # cadence gate. This avoids adding another mutable global.
    block.label("deadline_guard")
    block.mov_x64(8, LAST_SOUND_ID_GLOBAL)
    block.ldr_w(8, 8)
    block.cmp_w(8, 19)
    block.b_cond("ne", "dispatch")

    block.str_x(31, 31)
    block.add_xi(0, 31, 0)
    block.bl(CLOCK_GETTER)
    block.ldr_x(8, 31)
    block.mov_x64(9, PLAYBACK_END_GLOBAL)
    block.ldr_x(9, 9)
    block.cmp_x(8, 9)
    block.b_cond("lo", "return")

    block.label("dispatch")
    block.mov_wr(0, 19)
    block.mov_wr(1, 31)
    block.bl(DISPATCH)
    block.b("return")

    block.label("stock")
    block.bl(STOCK_SELECTOR)

    block.label("return")
    block.ldp_x(19, 30, 0x10)
    block.add_sp(0x20)
    block.ret()

    duration_handler = block.here
    block.label("duration_handler")
    for audio_class in AudioClass:
        block.cmp_wi(0, AUDIO_CLASS_TO_SOUND_ID[audio_class])
        block.b_cond("eq", f"duration_{audio_class.value}")
    block.b(STOCK_DURATION_BODY)
    for audio_class in AudioClass:
        block.label(f"duration_{audio_class.value}")
        duration_ms = SCHEDULER_DURATION_US[audio_class] // 1_000
        block.mov_w(0, duration_ms)
        block.ret()

    address_handlers, length_handlers = _resource_handlers(
        block,
        pcm_slots,
    )
    code = block.bytes()
    end = start + len(code)
    if end > PCM_BANK_START:
        raise ValueError("selector code overlaps the PCM bank")

    return SelectorCode(
        start=start,
        end=end,
        bytes=code,
        labels=dict(block.labels),
        resource_address_handlers=address_handlers,
        resource_length_handlers=length_handlers,
        duration_handler=duration_handler,
        pcm_slots=pcm_slots,
    )


def _branch_word(at: int, target: int, *, link: bool) -> bytes:
    delta = target - at
    if delta % 4:
        raise ValueError("AArch64 branch target is not 4-byte aligned")
    opcode = 0x94000000 if link else 0x14000000
    return struct.pack(
        "<I",
        opcode | _imm(delta >> 2, 26, True),
    )


def _loader_end_words(end_va: int) -> bytes:
    """Encode the same two-instruction absolute-address form as upstream."""

    if not 0 < end_va <= 0xFFFFFFFF:
        raise ValueError("loader end address must fit in a 32-bit VA")
    movz = 0xD2800000 | ((end_va & 0xFFFF) << 5) | 8
    movk = (
        0xF2A00000
        | (((end_va >> 16) & 0xFFFF) << 5)
        | 8
    )
    return struct.pack("<II", movz, movk)


def build_firmware_layout() -> FirmwareLayout:
    """Return all code/data windows for a future local firmware build."""

    code = build_selector_code()
    patches: list[PatchWindow] = [
        PatchWindow(
            code.start - IMAGE_BASE,
            code.bytes,
            "mode/speed selector, duration trampoline and resource getters",
        ),
        PatchWindow(
            TEXT_COPY_END_SITE - IMAGE_BASE,
            _loader_end_words(PCM_BANK_END),
            "extend loaded text/data copy through the custom PCM bank",
        ),
        PatchWindow(
            DURATION_ESTIMATOR - IMAGE_BASE,
            _branch_word(
                DURATION_ESTIMATOR,
                code.duration_handler,
                link=False,
            ),
            "redirect custom sound IDs to per-class scheduler durations",
        ),
    ]
    for call_site in SELECTOR_CALL_SITES:
        patches.append(
            PatchWindow(
                call_site - IMAGE_BASE,
                _branch_word(
                    call_site,
                    code.labels["selector_wrapper"],
                    link=True,
                ),
                f"redirect shutter selector call at {call_site:#x}",
            )
        )

    for audio_class in AudioClass:
        sound_id = AUDIO_CLASS_TO_SOUND_ID[audio_class]
        table_index = sound_id - 1
        patches.append(
            PatchWindow(
                ADDRESS_TABLE - IMAGE_BASE + table_index * 8,
                struct.pack(
                    "<Q",
                    code.resource_address_handlers[audio_class],
                ),
                f"sound ID {sound_id} address getter",
            )
        )
        patches.append(
            PatchWindow(
                LENGTH_TABLE - IMAGE_BASE + table_index * 8,
                struct.pack(
                    "<Q",
                    code.resource_length_handlers[audio_class],
                ),
                f"sound ID {sound_id} length getter",
            )
        )

    if not (
        UPSTREAM_RAW_CODE_CAVE_END <= CODE_CAVE_START
        or CODE_CAVE_END <= UPSTREAM_RAW_CODE_CAVE_START
    ):
        raise ValueError("layout overlaps upstream RAW pre-capture cave")

    return FirmwareLayout(
        code=code,
        patches=tuple(patches),
        pcm_bank_start=PCM_BANK_START,
        pcm_bank_end=max(
            address + size
            for address, size in code.pcm_slots.values()
        ),
    )


def summarize_layout() -> dict[str, object]:
    layout = build_firmware_layout()
    return {
        "image_base": f"0x{IMAGE_BASE:08x}",
        "code_start": f"0x{layout.code.start:08x}",
        "code_end": f"0x{layout.code.end:08x}",
        "code_bytes": len(layout.code.bytes),
        "duration_handler": f"0x{layout.code.duration_handler:08x}",
        "text_copy_end_site": f"0x{TEXT_COPY_END_SITE:08x}",
        "text_copy_end": f"0x{PCM_BANK_END:08x}",
        "pcm_slots": {
            audio_class.value: {
                "address": f"0x{address:08x}",
                "bytes": size,
            }
            for audio_class, (address, size) in layout.code.pcm_slots.items()
        },
        "patch_windows": [
            {
                "offset": f"0x{window.offset:x}",
                "bytes": len(window.data),
                "purpose": window.purpose,
            }
            for window in layout.patches
        ],
        "upstream_raw_cave": {
            "start": f"0x{UPSTREAM_RAW_CODE_CAVE_START:08x}",
            "end_exclusive": f"0x{UPSTREAM_RAW_CODE_CAVE_END:08x}",
            "disjoint": True,
        },
        "camera_verified": False,
    }
