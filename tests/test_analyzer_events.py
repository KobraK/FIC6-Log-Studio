from datetime import datetime
import unittest

import numpy as np
import pandas as pd

from analyzer import boost_events, low_rpm_events


class AnalyzerEventTests(unittest.TestCase):
    def test_continuous_boost_event(self):
        time = pd.date_range(datetime(2026, 1, 1), periods=10, freq="100ms")
        frame = pd.DataFrame({
            "time": time, "map_psia": [14.0, 15.2, 16, 17, 17, 16, 15.5, 14, 14, 14],
            "rpm": [1800, 2000, 2200, 2400, 2600, 2800, 2900, 2900, 2800, 2700],
            "throttle": [10, 35, 40, 45, 45, 40, 35, 10, 10, 10],
            "afr": [14.7, 13.0, 12.5, 12.0, 11.8, 12.1, 12.8, 14.7, 14.7, 14.7],
            "o2_bank1": [0.5] * 10, "fic_fuel_trim": [8] * 10,
            "injector_duty_pct": np.arange(10, 20),
        })
        events = boost_events(frame, 14.7)
        self.assertEqual(len(events), 1)
        self.assertAlmostEqual(events.iloc[0]["peak_boost_psig"], 2.3)

    def test_engine_off_at_log_start_is_not_called_a_stall(self):
        time = pd.date_range(datetime(2026, 1, 1), periods=5, freq="200ms")
        frame = pd.DataFrame({
            "time": time, "rpm": [0, 0, 0, 800, 800], "map_psia": [14] * 5,
            "afr": [14.7] * 5, "maf_out": [1] * 5, "maf_in": [1] * 5,
            "fic_fuel_trim": [0] * 5,
        })
        fused = pd.DataFrame({
            "time": time, "speed_mps": [0] * 5, "ltft": [0] * 5, "stft": [0] * 5,
        })
        events = low_rpm_events(frame, fused)
        self.assertEqual(events.iloc[0]["classification"], "engine_off_at_log_start")


if __name__ == "__main__":
    unittest.main()
