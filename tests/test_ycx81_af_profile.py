from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
MODULE_PATH = TOOLS / "build_ycx81_af_profile.py"
SPEC = importlib.util.spec_from_file_location("build_ycx81_af_profile", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
PROFILE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = PROFILE
SPEC.loader.exec_module(PROFILE)


class Ycx81AfProfileTests(unittest.TestCase):
    def test_profile_pins_reviewed_af_source_and_identity(self) -> None:
        self.assertEqual(
            PROFILE.AF_COMMIT,
            "b1abf5553aa2d175ad3d76609f8cd19e3aa5c63b",
        )
        self.assertEqual(PROFILE.OUTPUT_IDENTITY, "04.16.a1")

    def test_camera_feature_list_includes_relocated_single_point_af(self) -> None:
        text = "\n".join(PROFILE.CAMERA_FEATURES)
        self.assertIn("single-point AF", text)
        self.assertEqual(PROFILE.OUTPUT_NAME, "Z_8_0416.bin")


if __name__ == "__main__":
    unittest.main()
