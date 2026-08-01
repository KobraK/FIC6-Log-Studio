import unittest

import pandas as pd

from studio import (
    clamp_time_view, crop_time_frame, format_chart_value, zoom_time_view,
)


class ChartViewportTests(unittest.TestCase):
    def test_crop_orders_and_clamps_bounds(self):
        self.assertEqual(clamp_time_view(0, 100, 80, 20), (20.0, 80.0))
        self.assertEqual(clamp_time_view(0, 100, -50, 150), (0.0, 100.0))

    def test_zoom_preserves_anchor_ratio(self):
        start, end = zoom_time_view(0, 100, 25, 0.5, 0, 100)
        self.assertAlmostEqual(start, 12.5)
        self.assertAlmostEqual(end, 62.5)

    def test_visible_export_uses_inclusive_elapsed_range(self):
        frame = pd.DataFrame({"elapsed_s": [0, 1, 2, 3], "afr": [14, 13, 12, 11]})
        visible = crop_time_frame(frame, 2, 1)
        self.assertEqual(visible["elapsed_s"].tolist(), [1, 2])

    def test_hover_rpm_never_uses_scientific_notation(self):
        self.assertEqual(format_chart_value("rpm_fic", 3856.4, "RPM"), "3,856")
        self.assertNotIn("e", format_chart_value("rpm_fic", 10000, "RPM").lower())


if __name__ == "__main__":
    unittest.main()
