from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "render_mermaid.py"
SPEC = importlib.util.spec_from_file_location("render_mermaid", SCRIPT_PATH)
assert SPEC and SPEC.loader
render_mermaid = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(render_mermaid)


class RenderMermaidArgumentsTest(unittest.TestCase):
    def test_render_timeout_defaults_to_ten_minutes(self) -> None:
        args = render_mermaid.parse_args(["--stdin", "--output", "diagram.svg"])

        self.assertEqual(args.render_timeout, 600)

    def test_explicit_render_timeout_overrides_default(self) -> None:
        args = render_mermaid.parse_args(
            ["--stdin", "--output", "diagram.svg", "--render-timeout", "120"]
        )

        self.assertEqual(args.render_timeout, 120)


if __name__ == "__main__":
    unittest.main()