from __future__ import annotations

import hashlib
import importlib.util
import sys
import tempfile
import unittest
import wave
from pathlib import Path


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
MODULE_PATH = TOOLS / "stage_fenestra_device_test.py"
SPEC = importlib.util.spec_from_file_location("stage_fenestra_device_test", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
STAGE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = STAGE
SPEC.loader.exec_module(STAGE)


class FenestraDeviceStageTests(unittest.TestCase):
    def test_recovery_cards_are_separate_from_safe_probe(self) -> None:
        names = {
            STAGE.RECOVERY_C311,
            STAGE.RECOVERY_C312,
            STAGE.SAFE_PROBE,
        }
        self.assertEqual(
            names,
            {"recovery-c311", "recovery-c312", "safe-probe"},
        )
        self.assertEqual(
            {STAGE.STAGE1, STAGE.STAGE2, STAGE.STAGE3, STAGE.STAGE4},
            {
                "1-base-04.16.p0",
                "2-combined-04.16.g1",
                "3-af-04.16.a1",
                "4-dynaf-04.16.d1",
            },
        )

    def test_neutral_wav_has_required_camera_format(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "Z8TEST.WAV"
            record = STAGE.write_test_wav(path)
            with wave.open(str(path), "rb") as audio:
                self.assertEqual(audio.getframerate(), 48_000)
                self.assertEqual(audio.getnchannels(), 2)
                self.assertEqual(audio.getsampwidth(), 2)
                self.assertEqual(audio.getnframes(), 4_800)
            self.assertEqual(record["pcm_bytes"], 19_200)
            self.assertEqual(
                record["sha256"], hashlib.sha256(path.read_bytes()).hexdigest()
            )

    def test_link_or_copy_keeps_exact_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.bin"
            destination = root / "staged.bin"
            source.write_bytes(b"reviewed package")
            method = STAGE.link_or_copy(source, destination)
            self.assertIn(method, {"hardlink", "copy"})
            self.assertEqual(destination.read_bytes(), source.read_bytes())


if __name__ == "__main__":
    unittest.main()
