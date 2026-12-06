from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = (
    Path(__file__).resolve().parents[1] / "tools" / "build_ycx81_profile.py"
)
SPEC = importlib.util.spec_from_file_location("build_ycx81_profile", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
PROFILE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROFILE)


class Ycx81ProfileTests(unittest.TestCase):
    def test_feature_sets_keep_camera_and_qemu_boundaries_separate(self) -> None:
        camera = set(PROFILE.CAMERA_FEATURES)
        qemu = set(PROFILE.QEMU_ONLY_FEATURES)
        self.assertFalse(camera & qemu)
        self.assertEqual(len(camera), len(PROFILE.CAMERA_FEATURES))
        self.assertEqual(len(qemu), len(PROFILE.QEMU_ONLY_FEATURES))
        self.assertTrue(any("portrait" in value for value in camera))
        self.assertTrue(any("Slow & Quick" in value for value in camera))
        self.assertTrue(any("Gyro" in value for value in camera))

    def test_profile_pins_the_reviewed_upstreams(self) -> None:
        self.assertEqual(
            PROFILE.FENESTRA_COMMIT,
            "a2bd99b4fb63e370a127e4b5fc690d20d4239420",
        )
        self.assertEqual(
            PROFILE.QEMU_COMMIT,
            "34f6977ecfac3ceb642caff4dc927b695c2854a5",
        )

    def test_inspect_marks_qemu_as_verification_only(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            required_files = (
                root / PROFILE.NIKO_BUILD,
                root / PROFILE.NIKO_VERIFY,
            )
            required_dirs = (
                root / PROFILE.FENESTRA_BUILDER,
                root / PROFILE.CARD_TOOLKIT,
                root / PROFILE.FENESTRA_REPO,
                root / PROFILE.QEMU_REPO,
            )
            for path in required_files:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"test")
            for path in required_dirs:
                path.mkdir(parents=True, exist_ok=True)

            status = PROFILE.inspect(root)
            self.assertFalse(status["qemu"]["packaged_into_firmware"])
            self.assertEqual(status["qemu"]["role"], "host-side emulator and verification reference")
            self.assertFalse(status["camera_verified"])
            self.assertFalse(status["full_qemu"])


if __name__ == "__main__":
    unittest.main()
