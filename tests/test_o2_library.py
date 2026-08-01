from datetime import datetime
import unittest

import numpy as np
import pandas as pd

from analyzer import O2_LOAD_AXIS, o2_analysis
from library import ARTICLE_BY_ID, ARTICLES, search_articles


class O2AnalysisTests(unittest.TestCase):
    def test_switching_and_hold_detection(self):
        samples = 160
        elapsed = np.arange(samples) * 0.1
        # Switching for ten seconds followed by a three-second rich hold.
        o2 = np.where((np.arange(samples) // 5) % 2, 0.82, 0.12).astype(float)
        o2[125:] = 0.84
        frame = pd.DataFrame({
            "elapsed_s": elapsed,
            "time": pd.date_range(datetime(2026, 1, 1), periods=samples, freq="100ms"),
            "rpm": np.full(samples, 1800),
            "map_psia": np.full(samples, 9.0),
            "throttle": np.full(samples, 15.0),
            "afr": np.where(o2 > 0.5, 14.2, 15.2),
            "o2_bank1": o2,
            "o2_bank2": np.nan,
        })
        summary, cells, events = o2_analysis(frame)
        self.assertGreater(summary.iloc[0]["switch_count"], 10)
        self.assertEqual(cells.iloc[0]["map_cell_psia"], 9)
        self.assertTrue((events["classification"] == "high-voltage rich hold").any())

    def test_o2_axis_has_distinct_17_rows(self):
        self.assertEqual(len(O2_LOAD_AXIS), 17)
        self.assertNotIn(11, O2_LOAD_AXIS)


class LibraryTests(unittest.TestCase):
    def test_library_is_large_and_ids_are_unique(self):
        self.assertGreaterEqual(len(ARTICLES), 100)
        self.assertEqual(len(ARTICLE_BY_ID), len(ARTICLES))

    def test_weighted_search_finds_o2_offset(self):
        results = search_articles("O2 offset")
        self.assertTrue(results)
        self.assertEqual(results[0].article_id, "o2-offset-mode")

    def test_percentile_and_ignition_topics_are_directly_searchable(self):
        self.assertEqual(search_articles("AFR P10")[0].article_id, "afr-p10-p90")
        self.assertEqual(
            search_articles("ignition timing")[0].article_id,
            "ignition-timing-foundations",
        )
        percentile = ARTICLE_BY_ID["afr-p10-p90"].body
        self.assertIn("rich-side tail", percentile)
        self.assertIn("lean-side tail", percentile)
        self.assertIn("does not mean", percentile)

    def test_tablet_mode_is_directly_searchable(self):
        ids = [article.article_id for article in search_articles("surface tablet touch")]
        self.assertIn("tablet-mode", ids)

    def test_related_ids_are_valid(self):
        for article in ARTICLES:
            for related_id in article.related_ids:
                self.assertIn(related_id, ARTICLE_BY_ID)


if __name__ == "__main__":
    unittest.main()
