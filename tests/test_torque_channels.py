import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from analyzer import (
    canonical_torque, ignition_cell_analysis, torque_channel_inventory,
)


class TorqueChannelTests(unittest.TestCase):
    def _write(self, frame):
        temporary = tempfile.TemporaryDirectory()
        path = Path(temporary.name) / "torque.csv"
        frame.to_csv(path, index=False)
        self.addCleanup(temporary.cleanup)
        return path

    def test_knock_feedback_and_iat_remain_distinct(self):
        count = 25
        frame = pd.DataFrame({
            "Device Time": pd.date_range(
                "2026-07-30 12:00:00", periods=count, freq="100ms"
            ).strftime("%d-%b-%Y %H:%M:%S.%f"),
            "Engine RPM(rpm)": np.linspace(900, 2200, count),
            "Intake Air Temperature(°F)": [87.8] * count,
            "knock feedback sensor(counts)": np.linspace(2.5, 4.5, count),
            "Fuel Rail Pressure(kPa)": [300.0] * count,
            "Intake Manfold Abs Pressure A(psi)": [14.2] * count,
            "O2 Bank 1 Sensor 1 Voltage(V)": [0.72] * count,
            "O2 Bank 1 Sensor 1 Wide Range Equivalence Ratio(λ)": [0.98] * count,
        })
        parsed = canonical_torque(self._write(frame))
        self.assertEqual(len(parsed), count)
        self.assertAlmostEqual(parsed["intake_temp_c"].iloc[0], 31.0, places=2)
        self.assertAlmostEqual(parsed["knock_feedback_counts"].iloc[0], 2.5)
        self.assertEqual(parsed["knock_retard_deg"].notna().sum(), 0)
        self.assertAlmostEqual(
            parsed["fuel_rail_pressure_psi"].iloc[0], 43.5113, places=3
        )
        self.assertAlmostEqual(parsed["torque_map_abs_psi"].iloc[0], 14.2)
        self.assertAlmostEqual(parsed["o2_bank1_sensor1_v"].iloc[0], 0.72)
        self.assertAlmostEqual(parsed["ecu_wideband_lambda"].iloc[0], 0.98)

    def test_inventory_reports_only_populated_optional_channels(self):
        frame = pd.DataFrame({
            "intake_temp_c": [30.0, 31.0, np.nan],
            "knock_feedback_counts": [2.0, 3.0, 4.0],
            "knock_retard_deg": [np.nan, np.nan, np.nan],
        })
        inventory = {
            item["column"]: item for item in torque_channel_inventory(frame)
        }
        self.assertEqual(
            set(inventory), {"intake_temp_c", "knock_feedback_counts"}
        )
        self.assertEqual(inventory["knock_feedback_counts"]["samples"], 3)
        self.assertEqual(inventory["knock_feedback_counts"]["median"], 3.0)

    def test_ignition_summary_retains_feedback_and_iat_coverage(self):
        count = 20
        native = pd.DataFrame({
            "fic_rpm": [2000.0] * count,
            "rpm": [2000.0] * count,
            "map_psia": [15.7] * count,
            "ignition_trim": [-2.0] * count,
            "timing_deg": [12.0] * count,
            "knock_retard_deg": [np.nan] * count,
            "knock_feedback_counts": np.linspace(2.0, 4.0, count),
            "knock_sensor_v": [np.nan] * count,
            "intake_temp_c": [38.0] * count,
            "coolant_c": [88.0] * count,
            "fuel_rail_pressure_psi": [50.0] * count,
            "afr": [12.0] * count,
            "throttle": [45.0] * count,
        })
        cells, overall = ignition_cell_analysis(native)
        self.assertEqual(int(overall.iloc[0]["knock_samples"]), 0)
        self.assertEqual(int(overall.iloc[0]["knock_feedback_samples"]), count)
        self.assertEqual(int(overall.iloc[0]["iat_samples"]), count)
        self.assertAlmostEqual(
            cells.iloc[0]["median_knock_feedback_counts"], 3.0
        )


if __name__ == "__main__":
    unittest.main()
