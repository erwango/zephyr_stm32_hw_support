import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from scan_zephyr import load_boards_by_soc, resolve_binding_category


class BindingCategoryTest(unittest.TestCase):
    def test_graphics_compatibles_override_display_binding_category(self):
        for compatible in ("st,neochrom-gpu2d", "st,stm32-dma2d"):
            with self.subTest(compatible=compatible):
                self.assertEqual(
                    resolve_binding_category(compatible, "display"),
                    ("multimedia", "graphics"),
                )


class BoardCatalogTest(unittest.TestCase):
    def test_board_names_are_grouped_by_soc(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, contents in {
                "boards/st/a/board.yml": """
board:
  name: multi_soc
  socs:
    - name: soc_a
      variants:
        - name: variant
    - name: soc_b
""",
                "boards/other/b/board.yml": """
boards:
  - name: other_board
    socs:
      - name: soc_a
  - extend: multi_soc
    variants:
      - name: extra
        qualifier: soc_a
""",
            }.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(contents)

            self.assertEqual(
                load_boards_by_soc(root),
                {"soc_a": ["multi_soc", "other_board"], "soc_b": ["multi_soc"]},
            )

    def test_missing_board_directory_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                load_boards_by_soc(Path(tmp))


if __name__ == "__main__":
    unittest.main()
