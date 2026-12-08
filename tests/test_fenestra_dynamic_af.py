from __future__ import annotations

import importlib.util
from pathlib import Path
import struct
import sys
import unittest


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
UNICORN_PATH = Path(__file__).resolve().parents[2] / "work/z8-c0311-gyro/py"
if UNICORN_PATH.is_dir():
    sys.path.insert(0, str(UNICORN_PATH))

MODULE_PATH = TOOLS / "fenestra_dynamic_af.py"
SPEC = importlib.util.spec_from_file_location("fenestra_dynamic_af", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
DYNAF = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = DYNAF
SPEC.loader.exec_module(DYNAF)

from capstone import CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, Cs
from unicorn import (
    UC_ARCH_ARM64,
    UC_HOOK_CODE,
    UC_MODE_ARM,
    Uc,
)
from unicorn.arm64_const import (
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X19,
    UC_ARM64_REG_X20,
    UC_ARM64_REG_X21,
    UC_ARM64_REG_X22,
    UC_ARM64_REG_X30,
)


class DynamicAfContractTests(unittest.TestCase):
    def test_patch_contract_contains_only_d1_through_d6(self) -> None:
        expected = {
            0x40DB588C: (0x52870F41, 0x52870FC1),
            0x40DB58D0: (0x52870B49, 0x52870BC9),
            0x40DB5C28: (0x52860349, 0x528603C9),
            0x40F18DE8: (0x52860B49, 0x52860BC9),
            0x40E3E698: (0x52860B4B, 0x52860BCB),
            0x40F2CB34: (0x121F006A, 0x121F046A),
        }
        actual = {
            row.site: (row.old_word, row.new_word)
            for row in DYNAF.DYNAMIC_PATCHES
        }
        self.assertEqual(actual, expected)
        self.assertNotIn(0x40E2F7D8, actual)
        self.assertNotIn(0x40DB0B74, actual)

    def test_allowed_ranges_cover_every_declared_change(self) -> None:
        ranges = DYNAF.allowed_change_ranges()
        for patch in DYNAF.DYNAMIC_PATCHES:
            offset = patch.site - DYNAF.BASE
            self.assertTrue(
                any(
                    row["start"] <= offset
                    and offset + 4 <= row["end_exclusive"]
                    for row in ranges
                )
            )
        hook = DYNAF.build_hook_code()
        self.assertIn(
            {
                "start": DYNAF.HOOK_CAVE - DYNAF.BASE,
                "end_exclusive": DYNAF.HOOK_CAVE - DYNAF.BASE + len(hook),
            },
            ranges,
        )

    def test_hook_code_branches_to_native_builder_and_common_tail(self) -> None:
        code = DYNAF.build_hook_code()
        self.assertLess(len(code), 0x200)
        self.assertEqual(len(code) % 4, 0)
        disassembler = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
        instructions = list(
            disassembler.disasm(code, DYNAF.HOOK_CAVE)
        )
        calls = [
            ins for ins in instructions if ins.mnemonic == "bl"
        ]
        tails = [
            ins
            for ins in instructions
            if ins.mnemonic == "b"
            and ins.op_str == f"#{DYNAF.STOCK_COMMON_TAIL:#x}"
        ]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].op_str, f"#{DYNAF.STOCK_LIST_BUILDER:#x}")
        self.assertGreaterEqual(len(tails), 2)
        self.assertEqual(instructions[0].mnemonic, "ldr")
        self.assertIn("[x20, #0x324]", instructions[0].op_str)
        self.assertFalse(
            any(
                "#0x408c" in ins.op_str
                or "#0xa0" in ins.op_str.lower()
                for ins in instructions
            ),
            "adapted hook must not write Fenestra-private telemetry",
        )

    def test_identity_rewrite_updates_all_sites_and_build_id(self) -> None:
        image = bytearray(DYNAF.A1_MAIN_BYTES)
        for site in DYNAF.IDENTITY_SITES:
            image[site:site + 8] = b"04.16.a1"
        image[DYNAF.BUILD_ID_AT:DYNAF.BUILD_ID_AT + 4] = b"\x11\x22\x33\x44"
        result, build_id = DYNAF.rewrite_identity(bytes(image), b"04.16.d1")
        for site in DYNAF.IDENTITY_SITES:
            self.assertEqual(result[site:site + 8], b"04.16.d1")
        self.assertEqual(
            struct.unpack_from("<I", result, DYNAF.BUILD_ID_AT)[0],
            build_id,
        )
        self.assertNotEqual(build_id, 0x44332211)

    def test_changed_ranges_coalesces_adjacent_bytes(self) -> None:
        before = bytes(16)
        after = bytearray(before)
        after[3:5] = b"\x01\x02"
        after[8] = 9
        ranges = DYNAF.changed_ranges(before, bytes(after))
        self.assertEqual(
            ranges,
            [
                {"start": 3, "end_exclusive": 5, "bytes": 2},
                {"start": 8, "end_exclusive": 9, "bytes": 1},
            ],
        )


class DynamicAfHookTests(unittest.TestCase):
    R = 0x10000000
    OUT = 0x10001000
    GROUP = 0x10002000
    STACK = 0x10003000

    def _emulator(self):
        emu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        emu.mem_map(DYNAF.HOOK_CAVE & ~0xFFF, 0x1000)
        emu.mem_map(0x40380000, 0x1000)
        emu.mem_map(0x10000000, 0x4000)
        emu.mem_write(DYNAF.HOOK_CAVE, DYNAF.build_hook_code())
        emu.mem_write(DYNAF.STOCK_LIST_BUILDER, struct.pack("<I", 0xD65F03C0))
        emu.reg_write(UC_ARM64_REG_SP, self.STACK + 0x800)
        emu.reg_write(UC_ARM64_REG_X19, self.OUT)
        emu.reg_write(UC_ARM64_REG_X20, self.R)
        emu.reg_write(UC_ARM64_REG_X21, self.GROUP)
        emu.reg_write(UC_ARM64_REG_X30, 0)
        return emu

    def test_zero_count_preserves_native_dynamic_subtype_mapping(self) -> None:
        for state, subtype in ((2, 1), (3, 2), (4, 3), (9, 0)):
            with self.subTest(state=state):
                emu = self._emulator()
                emu.mem_write(self.R + 0x324, struct.pack("<I", 0))
                emu.mem_write(self.R + 4, struct.pack("<I", state))
                emu.mem_write(self.GROUP, bytes(0x248))
                emu.emu_start(DYNAF.HOOK_CAVE, DYNAF.STOCK_COMMON_TAIL, count=100)
                self.assertEqual(
                    struct.unpack("<I", emu.mem_read(self.GROUP, 4))[0],
                    6,
                )
                self.assertEqual(
                    struct.unpack(
                        "<I", emu.mem_read(self.GROUP + 0x244, 4)
                    )[0],
                    subtype,
                )

    def test_nonzero_count_appends_kind_7_and_restores_r14(self) -> None:
        for state, subtype in ((2, 1), (3, 2), (4, 3)):
            with self.subTest(state=state):
                emu = self._emulator()
                emu.mem_write(self.R + 0x324, struct.pack("<I", 1))
                emu.mem_write(self.R + 4, struct.pack("<I", state))
                emu.mem_write(self.R + 0x14, struct.pack("<I", 3))
                emu.reg_write(UC_ARM64_REG_X22, 1)
                captured: dict[str, int] = {}

                def builder_hook(uc, address, size, user_data) -> None:
                    if address != DYNAF.STOCK_LIST_BUILDER:
                        return
                    captured.update(
                        x0=uc.reg_read(UC_ARM64_REG_X0),
                        w1=uc.reg_read(UC_ARM64_REG_X1),
                        w2=uc.reg_read(UC_ARM64_REG_X2),
                        x3=uc.reg_read(UC_ARM64_REG_X3),
                        temporary=struct.unpack(
                            "<I", uc.mem_read(self.R + 0x14, 4)
                        )[0],
                    )
                    uc.reg_write(UC_ARM64_REG_X0, 10)

                emu.hook_add(UC_HOOK_CODE, builder_hook)
                emu.emu_start(
                    DYNAF.HOOK_CAVE,
                    DYNAF.STOCK_COMMON_TAIL,
                    count=200,
                )
                self.assertEqual(
                    captured,
                    {
                        "x0": self.R,
                        "w1": 1,
                        "w2": 7,
                        "x3": self.OUT,
                        "temporary": 5,
                    },
                )
                self.assertEqual(
                    struct.unpack(
                        "<I", emu.mem_read(self.R + 0x14, 4)
                    )[0],
                    3,
                )
                self.assertEqual(
                    struct.unpack("<I", emu.mem_read(self.GROUP, 4))[0],
                    7,
                )
                self.assertEqual(
                    struct.unpack(
                        "<I", emu.mem_read(self.GROUP + 0x244, 4)
                    )[0],
                    subtype,
                )
                self.assertEqual(emu.reg_read(UC_ARM64_REG_X22), 10)
                self.assertEqual(
                    emu.reg_read(UC_ARM64_REG_SP),
                    self.STACK + 0x800,
                )


if __name__ == "__main__":
    unittest.main()
