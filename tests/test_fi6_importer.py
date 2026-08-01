import struct
import unittest

from fi6_importer import (
    FI6ImportError, OBFUSCATION_KEY, SNAPSHOT_BYTES, decode_304_maps,
    merge_fi6_import,
)
from map_schemas import default_config


def write_axis(data, offset, values):
    struct.pack_into("<" + "H" * len(values), data, offset, *values)


def encoded_snapshot():
    decoded = bytearray(SNAPSHOT_BYTES)
    rpm = [value * 400 for value in range(21)]
    pressure = [300 + value * 100 for value in range(17)]
    voltage = [value * 300 for value in range(17)]
    raw_rpm = [round(value * 17 / 16) for value in rpm]

    for offset in (0x34, 0x1F6, 0x3B4, 0x58E):
        write_axis(decoded, offset, rpm)
    for offset in (0x5E, 0x220, 0x3DE, 0x5B8):
        write_axis(decoded, offset, pressure)
    for offset in (0x5DA, 0x93A, 0xAF8):
        write_axis(decoded, offset, raw_rpm)
    for offset in (0x604, 0x964, 0xB22):
        write_axis(decoded, offset, voltage)

    decoded[0x87] = 246          # signed -10 -> -0.048 V
    decoded[0x243] = 88          # -11 degrees
    decoded[0x404] = 247         # signed -9 -> -7.0%
    decoded[0x627] = 237         # signed -19 -> -14.8%
    decoded[0x78C] = 10          # +7.8%
    decoded[0x986] = 128         # -100%
    decoded[0xB44] = 3           # +2.3%
    return bytes(
        (value + OBFUSCATION_KEY[index % len(OBFUSCATION_KEY)]) & 0xFF
        for index, value in enumerate(decoded)
    )


class FI6DecoderTests(unittest.TestCase):
    def test_decodes_all_map_blocks_and_units(self):
        maps = decode_304_maps(encoded_snapshot())
        self.assertEqual(
            set(maps),
            {"o2", "ignition", "maf", "fuel_map", "fuel_maf", "analog_a", "analog_b"},
        )
        self.assertEqual(maps["fuel_map"].values[0][0], -14.8)
        self.assertEqual(maps["maf"].values[0][0], -7.0)
        self.assertEqual(maps["o2"].values[0][0], -0.048)
        self.assertEqual(maps["ignition"].values[0][0], -11.0)
        self.assertEqual(maps["fuel_maf"].values[0][0], 7.8)
        self.assertEqual(maps["analog_a"].values[0][0], -100.0)
        self.assertEqual(maps["analog_b"].values[0][0], 2.3)
        self.assertEqual(maps["fuel_map"].load_axis[:2], [3.0, 4.0])
        self.assertEqual(maps["fuel_map"].rpm_axis[-1], 8000.0)

    def test_selective_merge_preserves_unselected_map(self):
        maps = decode_304_maps(encoded_snapshot())

        class Imported:
            source_path = type("PathName", (), {"stem": "sample", "name": "sample.fi6"})()
            source_sha256 = "ABC"
            database_version = "3.04"
            snapshot_id = 1
            snapshot_count = 2
            safe_general = {"load_display_units": "PSIA"}
            aux_gauge = {}
            mode_hints = {}

        imported = Imported()
        imported.maps = maps
        current = default_config()
        current.maps["maf"] = [[99.0]]
        merged = merge_fi6_import(
            current, imported, {"fuel_map"}, import_aux=False
        )
        self.assertEqual(merged.maps["fuel_map"][-1][0], -14.8)
        self.assertEqual(
            merged.schemas["fuel_map"].displayed_load_axis()[0], 19.0
        )
        self.assertEqual(merged.maps["maf"], [[99.0]])
        self.assertEqual(merged.schemas["fuel_map"].load_axis[:2], [3.0, 4.0])
        self.assertIn("sample.fi6", merged.notes)
        with self.assertRaises(FI6ImportError):
            merge_fi6_import(
                current, imported, {"fuel_map"},
                import_axes=False, import_aux=False,
            )


if __name__ == "__main__":
    unittest.main()
