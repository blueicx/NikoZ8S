from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "tools"
    / "run_qemu_preflash_gate.py"
)
SPEC = importlib.util.spec_from_file_location("run_qemu_preflash_gate", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
GATE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = GATE
SPEC.loader.exec_module(GATE)


class QemuPreflashGateTests(unittest.TestCase):
    def test_stage_order_and_card_modes_are_fixed(self) -> None:
        self.assertEqual(GATE.STAGE_ORDER, ("stock", "p0", "g1", "a1", "d1"))
        self.assertEqual(GATE.stage_by_key("stock").card_modes, ("blank",))
        for key in ("p0", "g1", "a1", "d1"):
            self.assertEqual(
                GATE.stage_by_key(key).card_modes,
                ("blank", "safeflag", "nofenestra"),
            )
        self.assertEqual(
            [stage.key for stage in GATE.selected_stages(["d1", "stock"])],
            ["stock", "d1"],
        )

    def test_fault_counters_must_remain_zero(self) -> None:
        healthy = {
            "z8_unk": 0,
            "z9_unk": 0,
            "panics": 0,
            "diag": {"err_nz": False},
        }
        self.assertEqual(GATE.status_issues(healthy), [])
        broken = {
            "z8_unk": 1,
            "z9_unk": 2,
            "panics": 1,
            "diag": {"err_nz": True},
            "error": "worker failed",
        }
        issues = GATE.status_issues(broken)
        self.assertIn("lab error: worker failed", issues)
        self.assertIn("z8_unk=1", issues)
        self.assertIn("z9_unk=2", issues)
        self.assertIn("panics=1", issues)
        self.assertIn("diag.err_nz=true", issues)

    def test_safe_flag_and_active_card_contracts_are_distinct(self) -> None:
        stage = GATE.stage_by_key("a1")
        safe = {
            "diag": {
                "nofenestra": {
                    "safe_bypass": 1,
                    "bypass_reason": 2,
                    "enabled_mask": "0x0",
                }
            }
        }
        active = {
            "diag": {
                "nofenestra": {
                    "safe_bypass": 0,
                    "bypass_reason": 0,
                    "enabled_mask": "0x81",
                }
            }
        }
        blank = {
            "diag": {
                "nofenestra": {
                    "safe_bypass": 1,
                    "bypass_reason": 1,
                    "enabled_mask": "0x0",
                }
            }
        }
        self.assertEqual(GATE.card_mode_issues(stage, "safeflag", safe), [])
        self.assertEqual(
            GATE.card_mode_issues(stage, "nofenestra", active), []
        )
        self.assertEqual(GATE.card_mode_issues(stage, "blank", blank), [])
        bad = {
            "diag": {
                "nofenestra": {
                    "safe_bypass": 0,
                    "bypass_reason": 0,
                    "enabled_mask": "0x0",
                }
            }
        }
        issues = GATE.card_mode_issues(stage, "safeflag", bad)
        self.assertIn("safeflag: safe_bypass=0, expected 1", issues)
        self.assertIn("expected 2", " ".join(issues))
        self.assertEqual(GATE.card_mode_issues(GATE.stage_by_key("stock"), "blank", {}), [])

    def test_qemu_source_is_pinned(self) -> None:
        self.assertEqual(
            GATE.QEMU_COMMIT,
            "d371ead7b3804a90342a6b57bc5bc3d55124ab62",
        )


if __name__ == "__main__":
    unittest.main()
