from __future__ import annotations

import ast
from pathlib import Path
import unittest


WORKSPACE = Path(__file__).resolve().parents[2]
GUI_PATH = (
    WORKSPACE
    / "work"
    / "z8-c0311-gyro"
    / "Z8_4.52V3功能打包工具"
    / "build_tool.pyw"
)


@unittest.skipUnless(GUI_PATH.is_file(), "local extracted GUI is not present")
class GuiRouteContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = GUI_PATH.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source, filename=str(GUI_PATH))
        cls.constants: dict[str, object] = {}
        for node in cls.tree.body:
            if not isinstance(node, ast.Assign):
                continue
            if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                continue
            try:
                cls.constants[node.targets[0].id] = ast.literal_eval(node.value)
            except (ValueError, TypeError):
                continue

    def test_four_route_selector_is_exposed(self) -> None:
        values: set[str] = set()
        for node in ast.walk(self.tree):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "Radiobutton"
            ):
                continue
            for keyword in node.keywords:
                if (
                    keyword.arg == "value"
                    and isinstance(keyword.value, ast.Constant)
                    and isinstance(keyword.value.value, str)
                ):
                    values.add(keyword.value.value)
        self.assertEqual(
            values,
            {"classic", "ycx81", "ycx81-af", "ycx81-dynaf"},
        )
        self.assertEqual(self.constants["TOOL_LABEL"], "4.52V6")
        self.assertEqual(
            self.constants["YCX81_ROUTES"],
            ("ycx81", "ycx81-af", "ycx81-dynaf"),
        )

    def test_d1_route_uses_reviewed_inputs_and_exact_hash(self) -> None:
        self.assertEqual(
            self.constants["YCX81_DYNAF_SHA256"],
            "81f71eb89320ec8d296ddc3b822c2122d7b6fba85befc7794fe8b3c42beaf029",
        )
        self.assertIn("build_dynamic_af_profile.py", self.source)
        self.assertIn("verify_dynamic_af_profile.py", self.source)
        self.assertIn(
            "output-niko-r31-af-cardwav-gyro-final-wrapper",
            self.source,
        )
        self.assertIn("04.16_d1_ycx81-r31-dynaf-cardwav-gyro", self.source)
        self.assertIn("--a1", self.source)
        self.assertIn("verification.json", self.source)

    def test_d1_route_does_not_reuse_a1_builder_or_tag(self) -> None:
        self.assertIn(
            "'ycx81-dynaf': YCX81_DYNAF_BUILD_PY",
            self.source,
        )
        self.assertIn(
            "self.tag.set('d1' if dynaf_route else "
            "('a1' if af_route else 'g1'))",
            self.source,
        )
        self.assertIn(
            "route in ('ycx81-af', 'ycx81-dynaf')",
            self.source,
        )


if __name__ == "__main__":
    unittest.main()
