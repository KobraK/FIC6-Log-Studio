import unittest

from map_schemas import (
    build_retard_scaffold,
    compare_configs,
    convert_pressure_axis,
    default_config,
    parse_fic_table,
    retard_only_overlay,
    validate_ignition_map,
)


class MapSchemaTests(unittest.TestCase):
    def test_scion_maps_keep_independent_axes(self):
        config = default_config("Scion", scion=True)
        self.assertEqual(len(config.schemas["fuel_map"].load_axis), 17)
        self.assertEqual(len(config.schemas["maf"].load_axis), 17)
        self.assertNotEqual(
            config.schemas["fuel_map"].load_axis,
            config.schemas["ignition"].load_axis,
        )

    def test_full_table_import_keeps_headers(self):
        rpm = list(range(0, 8001, 400))
        loads = list(range(17, 0, -1))
        rows = [["Load/RPM", *rpm]]
        rows += [[load, *([load] * 21)] for load in loads]
        text = "\n".join("\t".join(map(str, row)) for row in rows)
        imported = parse_fic_table(text)
        self.assertTrue(imported.included_axes)
        self.assertTrue(imported.load_rows)
        self.assertEqual(imported.load_axis, loads)
        self.assertEqual(imported.rpm_axis, rpm)
        self.assertEqual(imported.values[0][0], 17)

    def test_positive_ignition_cell_is_stop(self):
        config = default_config("test")
        values = [[0.0] * 21 for _ in range(17)]
        values[2][3] = 1.0
        issues, metrics = validate_ignition_map(
            values, config.schemas["ignition"]
        )
        self.assertEqual(metrics["positive_cells"], 1)
        self.assertTrue(any(issue.severity == "stop" for issue in issues))

    def test_retard_overlay_never_removes_retard(self):
        current = [[-3.0, 0.0], [-1.0, -5.0]]
        scaffold = [[-2.0, -2.0], [0.0, -4.0]]
        result = retard_only_overlay(current, scaffold)
        self.assertEqual(result, [[-3.0, -2.0], [-1.0, -5.0]])

    def test_scaffold_is_never_positive(self):
        config = default_config("test")
        values = build_retard_scaffold(
            config.schemas["ignition"], 14.7, 0.0, 0.5, 6.0, 1600, 3000
        )
        self.assertEqual((len(values), len(values[0])), (17, 21))
        self.assertLessEqual(max(max(row) for row in values), 0.0)

    def test_pressure_conversion_round_trip(self):
        psia = [3.0, 14.7, 24.7]
        kpa = convert_pressure_axis(psia, "PSIA", "kPa abs")
        restored = convert_pressure_axis(kpa, "kPa abs", "PSIA")
        for left, right in zip(psia, restored):
            self.assertAlmostEqual(left, right, places=6)

    def test_calibration_compare_summarizes_map_cells(self):
        left = default_config("left")
        right = default_config("right")
        left.maps["maf"] = [[0.0] * 21 for _ in range(17)]
        right.maps["maf"] = [[0.0] * 21 for _ in range(17)]
        right.maps["maf"][4][5] = -2.5
        differences = compare_configs(left, right)
        row = next(item for item in differences if item["setting"] == "maps.maf.cell_changes")
        self.assertIn("1 changed", row["earlier"])
        self.assertIn("-2.5", row["later"])


if __name__ == "__main__":
    unittest.main()
