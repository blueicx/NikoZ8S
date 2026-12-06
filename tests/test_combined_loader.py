from __future__ import annotations

import hashlib
import pathlib
import sys
import unittest


REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "tools"))

import audit_combined_loader as combined  # noqa: E402
import meow_selector as selector  # noqa: E402


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def upstream_profile() -> dict[str, object]:
    return {
        "id": "synthetic-upstream-recipe",
        "code_bytes": 0x815d,
        "code_sha256": "1" * 64,
        "loader_input_sha256": [
            sha256(combined.STOCK_LOADER_BYTES),
            sha256(combined.encode_loader_end(combined.UPSTREAM_LOADER_END)),
        ],
        "patches": [
            {
                "offset": "0x800000",
                "bytes": 0x815D,
                "purpose": "compiled capture code and constants",
            },
            {
                "offset": f"0x{combined.SHARED_LOADER_OFFSET:x}",
                "bytes": 8,
                "purpose": "extend text copy to 0x40970000",
                "old_sha256": sha256(combined.STOCK_LOADER_BYTES),
                "new_sha256": sha256(
                    combined.encode_loader_end(combined.UPSTREAM_LOADER_END)
                ),
            },
        ],
    }


def component() -> bytes:
    data = bytearray(combined.SHARED_LOADER_OFFSET + 8)
    data[combined.SHARED_LOADER_OFFSET :] = combined.STOCK_LOADER_BYTES
    return bytes(data)


class LoaderEncodingTests(unittest.TestCase):
    def test_loader_end_values_round_trip(self) -> None:
        for value in (0x40970000, 0x40A20000):
            self.assertEqual(
                combined.decode_loader_end(combined.encode_loader_end(value)),
                value,
            )

    def test_final_loader_patch_is_exact(self) -> None:
        layout = selector.build_firmware_layout()
        patch = next(
            item
            for item in layout.patches
            if item.offset == combined.SHARED_LOADER_OFFSET
        )
        self.assertEqual(
            patch.data,
            combined.encode_loader_end(combined.FINAL_LOADER_END),
        )


class MergeAuditTests(unittest.TestCase):
    def test_shared_loader_is_the_only_resolved_overlap(self) -> None:
        result = combined.analyze(component(), upstream_profile())
        self.assertEqual(len(result["conflicts"]), 1)
        self.assertEqual(
            result["merge_status"],
            "structurally_mergeable_pending_package_tests",
        )
        self.assertEqual(
            result["shared_loader"]["component_input_source"],
            "stock_component_supported_by_recipe",
        )
        self.assertEqual(
            result["shared_loader"]["final_end"],
            "0x40a20000",
        )
        self.assertFalse(result["package_built"])
        self.assertFalse(result["runtime_verified"])

    def test_unknown_component_loader_input_blocks_merge(self) -> None:
        data = bytearray(component())
        data[combined.SHARED_LOADER_OFFSET] ^= 0xFF
        result = combined.analyze(bytes(data), upstream_profile())
        self.assertEqual(
            result["merge_status"],
            "blocked_by_upstream_base_mismatch",
        )
        self.assertTrue(result["blocking_reasons"])


if __name__ == "__main__":
    unittest.main()
