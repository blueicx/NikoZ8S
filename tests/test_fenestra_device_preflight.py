from __future__ import annotations

import hashlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = (
    Path(__file__).resolve().parents[1] / "tools" / "fenestra_device_preflight.py"
)
SPEC = importlib.util.spec_from_file_location("fenestra_device_preflight", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
PREFLIGHT = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = PREFLIGHT
SPEC.loader.exec_module(PREFLIGHT)


def artifact(path: Path, role: str, data: bytes) -> dict[str, object]:
    return {
        "path": str(path),
        "role": role,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "identity_match": True,
    }


class FenestraDevicePreflightTests(unittest.TestCase):
    def test_artifact_identity_requires_exact_size_and_hash(self) -> None:
        data = b"reviewed package"
        spec = PREFLIGHT.ArtifactSpec(
            "test",
            "artifact.bin",
            "test package",
            len(data),
            hashlib.sha256(data).hexdigest(),
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / spec.relative_path
            path.write_bytes(data)
            self.assertTrue(PREFLIGHT.inspect_artifact(root, spec)["identity_match"])
            path.write_bytes(data + b"x")
            with self.assertRaisesRegex(PREFLIGHT.PreflightError, "length mismatch"):
                PREFLIGHT.inspect_artifact(root, spec)

    def test_plan_preserves_staging_safe_bypass_and_rollback(self) -> None:
        report = {
            "artifacts": {
                "stock_c311": artifact(Path("stock311.bin"), "stock C311", b"311"),
                "stock_c312": artifact(Path("stock312.bin"), "stock C312", b"312"),
                "fenestra_base": artifact(Path("base.bin"), "base", b"base"),
                "combined": artifact(Path("combined.bin"), "combined", b"combined"),
            }
        }
        plan = PREFLIGHT.render_plan(report)
        self.assertIn("第一阶段：只验证 YCX81 r31 底座", plan)
        self.assertIn("第二阶段：验证 `04.16.g1`", plan)
        self.assertIn("SAFE.FLAG", plan)
        self.assertIn("图像区域** 设为 **FX", plan)
        self.assertIn("原厂 C 3.12 恢复输入", plan)
        self.assertIn("出现上述情况时先断电", plan)

    def test_evidence_template_starts_unverified(self) -> None:
        report = {
            "artifacts": {
                "fenestra_base": {"sha256": "base"},
                "combined": {"sha256": "combined"},
            }
        }
        template = PREFLIGHT.evidence_template(report)
        self.assertFalse(template["camera_verified"])
        self.assertFalse(template["full_qemu"])
        self.assertFalse(template["rollback_required"])
        self.assertEqual(template["expected_packages"]["base"], "base")
        self.assertEqual(template["expected_packages"]["combined"], "combined")


if __name__ == "__main__":
    unittest.main()
