import unittest

from spreadsheet import COLOR_PRESETS, blend, contrast_text


class SpreadsheetColorTests(unittest.TestCase):
    def test_blend_endpoints(self):
        self.assertEqual(blend("#000000", "#ffffff", 0), "#000000")
        self.assertEqual(blend("#000000", "#ffffff", 1), "#ffffff")
        self.assertEqual(blend("#000000", "#ffffff", 0.5), "#808080")

    def test_text_contrast(self):
        self.assertEqual(contrast_text("#111111", "#222222"), "#ffffff")
        self.assertEqual(contrast_text("#f5f5f5", "#111827"), "#111827")

    def test_presets_define_every_required_color(self):
        required = {
            "header_bg", "header_fg", "grid", "neutral",
            "low", "high", "selection", "text",
        }
        for preset in COLOR_PRESETS.values():
            self.assertEqual(set(preset), required)


if __name__ == "__main__":
    unittest.main()
