from datetime import datetime, timedelta
from pathlib import Path
import tempfile
import unittest

from session_discovery import pair_sessions


class SessionDiscoveryTests(unittest.TestCase):
    def test_pairs_two_fic_sessions_to_one_long_torque_log(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            header = "Time/s\tEngine Speed\tFuel trim\n"
            (root / "log 7_29_2026 16_22_35.txt").write_text(
                header + "0\t900\t0\n600\t2500\t0\n", encoding="utf-8"
            )
            (root / "log 7_29_2026 16_39_41.txt").write_text(
                header + "0\t900\t0\n600\t2500\t0\n", encoding="utf-8"
            )
            start = datetime(2026, 7, 29, 16, 10)
            rows = ["Device Time,Engine RPM(rpm)"]
            for index in range(200):
                stamp = start + timedelta(seconds=index * 10)
                rows.append(f"{stamp:%d-%b-%Y %H:%M:%S}.000,{900 + index}")
            (root / "trackLog.csv").write_text("\n".join(rows), encoding="utf-8")

            pairs, warnings = pair_sessions(root)
            self.assertEqual(len(pairs), 2)
            self.assertFalse(warnings)
            self.assertEqual(pairs[0].torque_path, pairs[1].torque_path)
            self.assertIn(pairs[0].confidence, {"high", "medium"})


if __name__ == "__main__":
    unittest.main()
