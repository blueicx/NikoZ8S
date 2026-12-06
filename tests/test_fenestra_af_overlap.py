from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


MODULE_PATH = (
    Path(__file__).resolve().parents[1] / "tools" / "analyze_fenestra_af_overlap.py"
)
SPEC = importlib.util.spec_from_file_location("analyze_fenestra_af_overlap", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
ANALYZER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ANALYZER)


class FenestraAfOverlapTests(unittest.TestCase):
    def test_changed_ranges_coalesce_adjacent_offsets(self) -> None:
        ranges = ANALYZER.changed_ranges({1, 2, 3, 8, 10, 11})
        self.assertEqual(
            ranges,
            [
                {
                    "start": "0x40160001",
                    "end_exclusive": "0x40160004",
                    "bytes": 3,
                },
                {
                    "start": "0x40160008",
                    "end_exclusive": "0x40160009",
                    "bytes": 1,
                },
                {
                    "start": "0x4016000a",
                    "end_exclusive": "0x4016000c",
                    "bytes": 2,
                },
            ],
        )

    def test_zero_tail_can_hold_core_and_arena(self) -> None:
        capacity = (
            ANALYZER.RELOCATION_REGION[1] - ANALYZER.RELOCATION_REGION[0]
        )
        required = ANALYZER.CORE_BYTES + ANALYZER.ARENA_BYTES
        self.assertEqual(capacity, 0x8000)
        self.assertEqual(required, 0x23c0)
        self.assertGreater(capacity, required)


if __name__ == "__main__":
    unittest.main()
