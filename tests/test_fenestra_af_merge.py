from __future__ import annotations

import importlib.util
import struct
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "fenestra_af_merge.py"
SPEC = importlib.util.spec_from_file_location("fenestra_af_merge", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
MERGE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MERGE)


class FenestraAfMergeEncodingTests(unittest.TestCase):
    def test_unconditional_and_link_branches_round_trip(self) -> None:
        for site, target, link in (
            (0x4032E130, 0x401DCA00, False),
            (0x401EC698, 0x401DA0CC, True),
        ):
            encoded = MERGE.encode_branch(site, target, link=link)
            word = struct.unpack("<I", encoded)[0]
            self.assertEqual(word >> 26, 0x25 if link else 0x05)
            self.assertEqual(MERGE.branch_target(site, word), target)

    def test_conditional_branch_uses_aarch64_b_cond_opcode(self) -> None:
        site = 0x401DCA04
        target = 0x401DA040
        word = struct.unpack("<I", MERGE.encode_cond_branch(site, target))[0]
        self.assertEqual(word & 0xFF000010, 0x54000000)
        displacement = (word >> 5) & 0x7FFFF
        if displacement & (1 << 18):
            displacement -= 1 << 19
        self.assertEqual(site + displacement * 4, target)

    def test_relocation_layout_fits_before_primary(self) -> None:
        self.assertLess(MERGE.NEW_CORE, MERGE.NEW_ARENA)
        self.assertLess(
            MERGE.NEW_ARENA + 7_600,
            MERGE.TEXT_DISPATCHER,
        )
        self.assertLess(MERGE.TEXT_DISPATCHER + 20, MERGE.EXT_MENU_END)


if __name__ == "__main__":
    unittest.main()
