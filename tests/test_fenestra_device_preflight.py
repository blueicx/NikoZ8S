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
                "combined_af": artifact(Path("combined-af.bin"), "combined AF", b"combined-af"),
                "dynamic_af": artifact(Path("dynamic-af.bin"), "dynamic AF", b"dynamic-af"),
            },
            "pre_device_qualification": {
                "qualification_level": "STATIC_AND_PACKAGE_ONLY",
                "package_identity_and_integrity": "PASS",
                "bounded_instruction_and_io_tests": "PASS",
                "whole_guest_qemu": "NOT_RUN",
                "qemu_system_aarch64_found": False,
                "firmware_updater_acceptance": "NOT_TESTED",
                "physical_boot": "NOT_TESTED",
            },
            "recovery_capabilities": {
                "safe_flag_bypasses_card_configured_extensions": True,
                "safe_flag_reverts_patched_firmware": False,
                "confirmed_usb_recovery_after_application_boot_failure": False,
                "confirmed_button_recovery_after_application_boot_failure": False,
                "nikon_service_required_if_updater_unreachable": True,
            },
        }
        plan = PREFLIGHT.render_plan(report)
        self.assertIn("第零阶段：确认官方 C 3.11 基线", plan)
        self.assertIn("第一阶段：只验证 YCX81 r31 底座", plan)
        self.assertIn("第二阶段：验证 g1 `04.16.g1`", plan)
        self.assertIn("第三阶段：验证 a1 `04.16.a1`", plan)
        self.assertIn("第四阶段：验证 d1 `04.16.d1`", plan)
        self.assertIn("动态区域 AF S、M、L", plan)
        self.assertIn("SAFE.FLAG", plan)
        self.assertIn("图像区域** 设为 **FX", plan)
        self.assertIn("原厂 C 3.12 恢复输入", plan)
        self.assertIn("出现上述情况时先断电", plan)
        self.assertIn("猫叫或其他自定义音色候选不在本次测试范围内", plan)
        self.assertNotIn("技术链通过后再测试自然长度猫叫候选", plan)
        self.assertIn("初装卡不要建立 `FENESTRA/`", plan)
        self.assertIn("`SAFE.FLAG` 的真实边界", plan)
        self.assertIn("不是卸载固件", plan)
        self.assertIn("尚无已确认的应用层启动失败 USB 恢复", plan)
        self.assertIn("相机无法进入菜单或更新器", plan)
        self.assertIn("run_qemu_preflash_gate.py", plan)
        self.assertIn("SAFE.FLAG` 和活动扩展卡", plan)

    def test_pinned_sources_include_relocated_af(self) -> None:
        self.assertEqual(
            PREFLIGHT.AF_COMMIT,
            "b1abf5553aa2d175ad3d76609f8cd19e3aa5c63b",
        )
        self.assertEqual(PREFLIGHT.AF_IDENTITY, "04.16.a1")
        self.assertEqual(PREFLIGHT.DYNAMIC_IDENTITY, "04.16.d1")

    def test_evidence_template_starts_unverified(self) -> None:
        report = {
            "artifacts": {
                "fenestra_base": {"sha256": "base"},
                "combined": {"sha256": "combined"},
                "combined_af": {"sha256": "combined-af"},
                "dynamic_af": {"sha256": "dynamic-af"},
            }
        }
        template = PREFLIGHT.evidence_template(report)
        self.assertFalse(template["camera_verified"])
        self.assertFalse(template["full_qemu"])
        self.assertFalse(template["rollback_required"])
        self.assertFalse(template["first_boot_without_fenestra"])
        self.assertFalse(template["firmware_update_menu_reachable"])
        self.assertFalse(template["risk_acceptance"]["accepted_by_user"])
        self.assertFalse(template["risk_acceptance"]["whole_guest_qemu_waived"])
        self.assertEqual(
            template["qualification_level"], "STATIC_AND_PACKAGE_ONLY"
        )
        self.assertEqual(template["expected_packages"]["base"], "base")
        self.assertEqual(template["expected_packages"]["g1"], "combined")
        self.assertEqual(template["expected_packages"]["a1"], "combined-af")
        self.assertEqual(template["expected_packages"]["d1"], "dynamic-af")


if __name__ == "__main__":
    unittest.main()
