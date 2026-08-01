import unittest

from map_tools import apply_cell_deltas, parse_grid, to_tsv


class MapToolsTests(unittest.TestCase):
    def test_parse_tsv_and_preserve_unobserved_cells(self):
        grid = parse_grid("1\t2\t3\n4\t5\t6")
        revised = apply_cell_deltas(grid, {(0, 1): -0.5, (1, 2): 2.0})
        self.assertEqual(revised.values, [[1.0, 1.5, 3.0], [4.0, 5.0, 8.0]])
        self.assertEqual(to_tsv(revised), "1\t1.5\t3\n4\t5\t8")

    def test_rejects_non_rectangular_map(self):
        with self.assertRaises(ValueError):
            parse_grid("1\t2\n3")

    def test_clamps_extreme_value(self):
        revised = apply_cell_deltas(parse_grid("99"), {(0, 0): 5})
        self.assertEqual(revised.values[0][0], 100.0)


if __name__ == "__main__":
    unittest.main()
