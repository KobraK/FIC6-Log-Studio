import tempfile
import unittest
from pathlib import Path

import pandas as pd

from analyzer import write_report
from map_schemas import default_config


class ReportWriteupTests(unittest.TestCase):
    def test_report_teaches_statistics_ignition_and_boundaries(self):
        fic = pd.DataFrame({"elapsed_s": [0.0, 12.0]})
        torque = pd.DataFrame({"elapsed_s": [0.0, 1.0]})
        empty = pd.DataFrame()
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "analysis_report.md"
            write_report(
                target, fic, torque, 0.25, 42.0,
                empty, empty, empty, empty, empty, empty, empty,
                empty, empty, empty, default_config(), 14.7, 11.8,
            )
            report = target.read_text(encoding="utf-8")
        self.assertIn("AFR P10", report)
        self.assertIn("rich-side tail", report)
        self.assertIn("AFR P90", report)
        self.assertIn("lean-side tail", report)
        self.assertIn("BTDC", report)
        self.assertIn("MBT", report)
        self.assertIn("retard-only", report)
        self.assertIn("Output-file guide", report)
        self.assertGreater(len(report), 10000)


if __name__ == "__main__":
    unittest.main()
