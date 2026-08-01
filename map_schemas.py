"""F/IC map schemas, full-table import, setup defaults, and validation.

Every F/IC map has 21 RPM by 17 load cells, but each map owns its own
user-configurable breakpoints.  No analysis code should share an axis merely
because two maps currently look similar.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, field
import csv
import io
import math
import re
from typing import Iterable


FIC_LOAD_COUNT = 17
FIC_RPM_COUNT = 21
DEFAULT_RPM_AXIS = tuple(float(value) for value in range(0, 8001, 400))
GENERIC_MAP_AXIS = (
    3.0, 5.0, 7.0, 9.0, 11.0, 13.0, 14.7, 15.7, 16.7,
    17.7, 18.7, 19.7, 20.7, 21.7, 22.7, 23.7, 24.7,
)
SCION_AXES = {
    # Example vehicle axes. Their differences are intentional data: F/IC
    # breakpoints are independent per map.
    "fuel_map": (3, 4, 5, 7, 9, 11, 13, 14.7, 15.7, 16.7,
                 17.7, 18.7, 19.7, 20.7, 21.7, 23.7, 24.7),
    "maf": (3, 5, 7, 9, 11, 13, 14.7, 15.7, 16.7, 17.7,
            18.7, 19.7, 20.7, 21.7, 22.7, 23.7, 24.7),
    "ignition": (3, 5, 7, 11, 13, 14.7, 15.7, 16.7, 17.7,
                 18.7, 19.7, 20.7, 21.7, 22.7, 23.7, 24.7, 25.7),
    "o2": (3, 5, 7, 9, 13, 14.7, 15.7, 16.7, 17.7,
           18.7, 19.7, 20.7, 21.7, 22.7, 23.7, 24.7, 25.7),
}


MAP_KINDS = {
    "fuel_map": ("Fuel · MAP load", "MAP", "PSIA", "Percent", "% fuel"),
    "fuel_maf": ("Fuel · MAF load", "MAF", "V", "Percent", "% fuel"),
    "ignition": ("Ignition", "MAP", "PSIA", "Retard", "degrees retard"),
    "maf": ("MAF signal", "MAP", "PSIA", "Percent", "% signal"),
    "o2": ("O2 signal", "MAP", "PSIA", "Offset", "volts"),
    "analog_a": ("Analog A", "MAP", "PSIA", "Percent", "% signal"),
    "analog_b": ("Analog B", "Analog B", "V", "Percent", "% signal"),
}


@dataclass
class MapSchema:
    map_id: str
    name: str
    load_axis: list[float]
    rpm_axis: list[float]
    load_source: str = "MAP"
    load_units: str = "PSIA"
    mode: str = "Percent"
    cell_units: str = "%"
    load_descending: bool = True
    configured: bool = True

    def validate(self) -> list[str]:
        issues = []
        issues += validate_axis(self.load_axis, FIC_LOAD_COUNT, f"{self.name} load")
        issues += validate_axis(self.rpm_axis, FIC_RPM_COUNT, f"{self.name} RPM")
        if self.map_id == "ignition" and self.mode != "Retard":
            issues.append("Ignition mode must be Retard; the F/IC does not add timing.")
        return issues

    def displayed_load_axis(self) -> list[float]:
        values = sorted(float(value) for value in self.load_axis)
        return list(reversed(values)) if self.load_descending else values


@dataclass
class ImportedMap:
    values: list[list[float]]
    load_axis: list[float] | None = None
    rpm_axis: list[float] | None = None
    load_rows: bool = True
    included_axes: bool = False


@dataclass
class SetupIssue:
    severity: str
    section: str
    message: str


@dataclass
class CalibrationConfig:
    name: str
    schemas: dict[str, MapSchema]
    setup: dict = field(default_factory=dict)
    channel_aliases: dict[str, str] = field(default_factory=dict)
    maps: dict[str, list[list[float]]] = field(default_factory=dict)
    history: list[dict] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "schemas": {key: asdict(value) for key, value in self.schemas.items()},
            "setup": deepcopy(self.setup),
            "channel_aliases": dict(self.channel_aliases),
            "maps": deepcopy(self.maps),
            "history": deepcopy(self.history),
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "CalibrationConfig":
        schemas = {
            key: MapSchema(**value) for key, value in payload.get("schemas", {}).items()
        }
        defaults = default_schemas()
        defaults.update(schemas)
        setup = default_setup()
        deep_update(setup, payload.get("setup", {}))
        return cls(
            str(payload.get("name", "Custom calibration")),
            defaults,
            setup,
            dict(payload.get("channel_aliases", {})),
            deepcopy(payload.get("maps", {})),
            deepcopy(payload.get("history", [])),
            str(payload.get("notes", "")),
        )


def deep_update(target: dict, update: dict) -> None:
    for key, value in update.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            deep_update(target[key], value)
        else:
            target[key] = deepcopy(value)


def default_schemas(scion=False) -> dict[str, MapSchema]:
    result = {}
    for map_id, (name, source, units, mode, cell_units) in MAP_KINDS.items():
        load_axis = list(SCION_AXES.get(map_id, GENERIC_MAP_AXIS) if scion else GENERIC_MAP_AXIS)
        configured = not (map_id == "fuel_maf" and not scion)
        if map_id == "fuel_maf":
            load_axis = [round(value, 3) for value in _linspace(0, 5, FIC_LOAD_COUNT)]
        elif source == "Analog B":
            load_axis = [round(value, 3) for value in _linspace(0, 5, FIC_LOAD_COUNT)]
        result[map_id] = MapSchema(
            map_id, name, load_axis, list(DEFAULT_RPM_AXIS), source, units,
            mode, cell_units, load_descending=units in {"PSIA", "kPa abs"},
            configured=configured,
        )
    return result


def default_aux_curve():
    return [
        [0.5, 8.50], [1.0, 9.69], [1.5, 10.88], [2.0, 12.06],
        [2.5, 13.25], [3.0, 14.44], [3.5, 15.63], [4.0, 16.81],
        [4.25, 17.41], [4.5, 18.00],
    ]


def default_setup(scion=False) -> dict:
    return {
        "general": {
            "load_display_units": "PSIA",
            "atmospheric_psia": 14.7,
            "user_switch": "Dual Calibration" if scion else "Logger trigger",
            "rpm_calibrated": False,
            "tps_calibrated": False,
            "baseline_saved": False,
        },
        "fuel": {
            "injector_response_us": 607.5 if scion else 500.0,
            "load_input": "MAF" if scion else "MAP",
            "accel_sensitivity_pct": 51 if scion else 0,
            "accel_fuel_pct": 0,
            "accel_limit_pct": 0,
            "accel_duration_ms": 5,
        },
        "ignition": {
            "load_input": "MAP",
            "slew_deg_per_5ms": 0.125,
            "crank_cam_wiring_verified": False,
            "knock_monitoring": False,
            "fuel_pressure_monitoring": False,
            "max_retard_attention_deg": 12.0,
        },
        "maf": {"load_input": "MAP", "mode": "Percent", "max_voltage_clamp": 4.5},
        "o2": {
            "load_input": "MAP", "mode": "Offset", "period_ms": 200,
            "start_delay_s": 0, "bank1_hi_v": 0.95, "bank1_lo_v": 0.10,
            "bank2_hi_v": 0.95, "bank2_lo_v": 0.10,
            "high_level_drive": False, "view_as_afr": False,
        },
        "analog_a": {"load_input": "MAP", "mode": "Percent"},
        "analog_b": {"load_input": "Analog B", "mode": "Percent"},
        "logger": {
            "load_above": 1.0, "tps_above_pct": 10.0, "rpm_above": 1000,
            "sample_rate_ms": 50, "mode": "PC",
        },
        "switched_12v": {
            "on_load_above": 7.0, "on_tps_above": 0.0, "on_rpm_above": 700,
            "off_load_below": 0.0, "off_tps_below": 0.0, "off_rpm_below": 100,
        },
        "aux_gauge": {
            "face_name": "AFR", "units": "AFR", "digit_dp": 1, "scale_dp": 0,
            "scale_min": 10.0, "scale_max": 20.0, "major_ticks": 1.0,
            "minor_ticks": 0.5, "yellow_start": 17.0, "red_start": 18.0,
            "alarm": 15.0, "curve": default_aux_curve() if scion else [],
        },
    }


def default_config(name="Generic F/IC6", scion=False) -> CalibrationConfig:
    return CalibrationConfig(name, default_schemas(scion), default_setup(scion))


def _linspace(start, end, count):
    if count <= 1:
        return [float(start)]
    return [start + (end - start) * index / (count - 1) for index in range(count)]


def parse_axis(text: str, expected: int, label="Axis") -> list[float]:
    tokens = [token for token in re.split(r"[\s,;\t]+", text.strip()) if token]
    try:
        values = [float(token) for token in tokens]
    except ValueError as exc:
        raise ValueError(f"{label} contains a non-numeric breakpoint.") from exc
    issues = validate_axis(values, expected, label)
    if issues:
        raise ValueError(" ".join(issues))
    return values


def validate_axis(values: Iterable[float], expected: int, label="Axis") -> list[str]:
    values = [float(value) for value in values]
    issues = []
    if len(values) != expected:
        issues.append(f"{label} requires exactly {expected} breakpoints; found {len(values)}.")
        return issues
    if not all(math.isfinite(value) for value in values):
        issues.append(f"{label} contains a non-finite breakpoint.")
        return issues
    differences = [right - left for left, right in zip(values, values[1:])]
    if not (all(value > 0 for value in differences) or all(value < 0 for value in differences)):
        issues.append(f"{label} must be strictly ascending or descending with no duplicates.")
    return issues


def _rows(text: str) -> list[list[str]]:
    text = text.strip("\ufeff\r\n ")
    if not text:
        raise ValueError("Paste a map or table first.")
    first = next((line for line in text.splitlines() if line.strip()), "")
    delimiter = "\t" if "\t" in first else "," if "," in first else None
    if delimiter:
        return [
            [cell.strip() for cell in row]
            for row in csv.reader(io.StringIO(text), delimiter=delimiter)
            if any(cell.strip() for cell in row)
        ]
    return [[cell for cell in line.split()] for line in text.splitlines() if line.strip()]


def _float(cell):
    try:
        return float(str(cell).strip())
    except (TypeError, ValueError):
        return None


def parse_fic_table(text: str, expected_load=FIC_LOAD_COUNT,
                    expected_rpm=FIC_RPM_COUNT) -> ImportedMap:
    """Parse values-only or full F/IC tables in either orientation."""
    rows = _rows(text)
    widths = {len(row) for row in rows}
    if len(widths) != 1:
        raise ValueError("The pasted table is not rectangular.")
    height, width = len(rows), len(rows[0])

    def numeric_block(block):
        converted = []
        for row in block:
            values = [_float(cell) for cell in row]
            if any(value is None for value in values):
                raise ValueError("The map contains a non-numeric cell value.")
            converted.append([float(value) for value in values])
        return converted

    if (height, width) == (expected_load, expected_rpm):
        return ImportedMap(numeric_block(rows))
    if (height, width) == (expected_rpm, expected_load):
        return ImportedMap(numeric_block(rows), load_rows=False)

    if (height, width) == (expected_load + 1, expected_rpm + 1):
        rpm = [_float(cell) for cell in rows[0][1:]]
        load = [_float(row[0]) for row in rows[1:]]
        if any(value is None for value in rpm + load):
            raise ValueError("Full-table RPM/load headers must be numeric.")
        validate = validate_axis(load, expected_load, "Load") + validate_axis(rpm, expected_rpm, "RPM")
        if validate:
            raise ValueError(" ".join(validate))
        return ImportedMap(
            numeric_block([row[1:] for row in rows[1:]]),
            [float(value) for value in load],
            [float(value) for value in rpm],
            True, True,
        )
    if (height, width) == (expected_rpm + 1, expected_load + 1):
        load = [_float(cell) for cell in rows[0][1:]]
        rpm = [_float(row[0]) for row in rows[1:]]
        if any(value is None for value in rpm + load):
            raise ValueError("Full-table RPM/load headers must be numeric.")
        validate = validate_axis(load, expected_load, "Load") + validate_axis(rpm, expected_rpm, "RPM")
        if validate:
            raise ValueError(" ".join(validate))
        return ImportedMap(
            numeric_block([row[1:] for row in rows[1:]]),
            [float(value) for value in load],
            [float(value) for value in rpm],
            False, True,
        )
    raise ValueError(
        f"Expected {expected_load}×{expected_rpm} values or a "
        f"{expected_load + 1}×{expected_rpm + 1} full table; found {height}×{width}."
    )


def load_channel_for_schema(schema: MapSchema) -> str:
    return {
        "MAP": "map_psia", "MAF": "maf_in", "TPS": "throttle",
        "O2 Bank 1": "o2_bank1", "O2 Bank 2": "o2_bank2",
        "Analog A": "analog_a", "Analog B": "analog_b",
    }.get(schema.load_source, "map_psia")


def convert_pressure_axis(values, from_units, to_units):
    values = [float(value) for value in values]
    if from_units == to_units:
        return values
    if from_units == "PSIA" and to_units == "kPa abs":
        return [value * 6.894757293 for value in values]
    if from_units == "kPa abs" and to_units == "PSIA":
        return [value / 6.894757293 for value in values]
    raise ValueError(f"Cannot convert {from_units} to {to_units}.")


def interpolate_curve(points, voltage):
    points = sorted((float(x), float(y)) for x, y in points)
    if len(points) < 2:
        raise ValueError("Auxiliary gauge conversion needs at least two points.")
    if any(right[0] <= left[0] for left, right in zip(points, points[1:])):
        raise ValueError("Auxiliary gauge voltages must be strictly increasing.")
    if voltage <= points[0][0]:
        return points[0][1]
    if voltage >= points[-1][0]:
        return points[-1][1]
    for left, right in zip(points, points[1:]):
        if left[0] <= voltage <= right[0]:
            fraction = (voltage - left[0]) / (right[0] - left[0])
            return left[1] + fraction * (right[1] - left[1])
    return float("nan")


def validate_setup(config: CalibrationConfig) -> list[SetupIssue]:
    issues = []
    for schema in config.schemas.values():
        for message in schema.validate():
            issues.append(SetupIssue("stop", "Map axes", message))
        if not schema.configured:
            issues.append(SetupIssue(
                "review", "Map axes",
                f"{schema.name} is marked unconfigured and will not be assumed ready.",
            ))
    general = config.setup["general"]
    fuel = config.setup["fuel"]
    ignition = config.setup["ignition"]
    maf = config.setup["maf"]
    o2 = config.setup["o2"]
    logger = config.setup["logger"]
    aux = config.setup["aux_gauge"]
    if not general.get("baseline_saved"):
        issues.append(SetupIssue("review", "Calibration", "Save a named baseline calibration before editing."))
    if not general.get("rpm_calibrated"):
        issues.append(SetupIssue("stop", "Calibration", "Verify F/IC RPM calibration before ignition analysis."))
    if not general.get("tps_calibrated"):
        issues.append(SetupIssue("review", "Calibration", "Verify TPS calibration after loading a calibration from another source."))
    if not ignition.get("crank_cam_wiring_verified"):
        issues.append(SetupIssue("stop", "Ignition", "Crank/cam sensor type and intercept wiring are not confirmed."))
    if not ignition.get("knock_monitoring"):
        issues.append(SetupIssue("stop", "Ignition", "No appropriate knock-monitoring method is confirmed."))
    if not ignition.get("fuel_pressure_monitoring"):
        issues.append(SetupIssue("review", "Ignition", "Fuel-pressure behavior under load is not confirmed."))
    if float(ignition.get("slew_deg_per_5ms", 0)) <= 0:
        issues.append(SetupIssue("stop", "Ignition", "Ignition slew rate must be greater than zero."))
    if float(general.get("atmospheric_psia", 0)) <= 0:
        issues.append(SetupIssue("stop", "Calibration", "Atmospheric pressure must be greater than zero."))
    if float(fuel.get("injector_response_us", 0)) <= 0:
        issues.append(SetupIssue("stop", "Fuel", "Injector response time must be greater than zero."))
    if not 0 < float(maf.get("max_voltage_clamp", 0)) <= 5.5:
        issues.append(SetupIssue("review", "MAF", "MAF voltage clamp is outside the typical 0–5.5 V signal range."))
    if float(o2.get("period_ms", 0)) <= 0:
        issues.append(SetupIssue("stop", "O2", "O2 period must be greater than zero."))
    if float(o2.get("start_delay_s", 0)) < 0:
        issues.append(SetupIssue("stop", "O2", "O2 start delay cannot be negative."))
    if float(logger.get("sample_rate_ms", 0)) <= 0:
        issues.append(SetupIssue("stop", "Logger", "Logger sample interval must be greater than zero."))
    for map_id, section in (
        ("ignition", ignition), ("maf", maf), ("o2", o2),
        ("analog_a", config.setup["analog_a"]), ("analog_b", config.setup["analog_b"]),
    ):
        selected = section.get("load_input")
        schema = config.schemas[map_id]
        if selected and selected != schema.load_source:
            issues.append(SetupIssue(
                "stop", "Load routing",
                f"{schema.name} schema uses {schema.load_source}, while Setup records {selected}. "
                "Synchronize them before cell analysis.",
            ))
    if logger.get("mode") == "Internal" and (
        float(logger.get("tps_above_pct", 0)) > 0 or float(logger.get("rpm_above", 0)) > 700
    ):
        issues.append(SetupIssue(
            "info", "Logger",
            "Current internal-logger trip conditions exclude some idle and deceleration operation.",
        ))
    curve = aux.get("curve", [])
    if curve:
        if len(curve) != 10:
            issues.append(SetupIssue(
                "review", "Aux gauge",
                f"Auxiliary gauge curve has {len(curve)} point(s); the F/IC editor provides ten.",
            ))
        try:
            interpolate_curve(curve, float(curve[0][0]))
            values = [float(point[1]) for point in sorted(curve)]
            differences = [right - left for left, right in zip(values, values[1:])]
            if not (all(value >= 0 for value in differences) or all(value <= 0 for value in differences)):
                issues.append(SetupIssue("review", "Aux gauge", "Meter values are not monotonic."))
        except (TypeError, ValueError) as exc:
            issues.append(SetupIssue("stop", "Aux gauge", str(exc)))
    else:
        issues.append(SetupIssue(
            "review", "Aux gauge",
            "No auxiliary-gauge transfer curve is stored; engineering-unit display cannot be verified.",
        ))
    if "ignition" in config.maps:
        try:
            map_issues, _ = validate_ignition_map(
                config.maps["ignition"], config.schemas["ignition"],
                float(general.get("atmospheric_psia", 14.7)),
                float(ignition.get("max_retard_attention_deg", 12)),
            )
            issues.extend(map_issues)
        except (TypeError, ValueError) as exc:
            issues.append(SetupIssue("stop", "Ignition map", str(exc)))
    return issues


def validate_ignition_map(values, schema: MapSchema, atmospheric_psia=14.7,
                          attention_limit_deg=12.0) -> tuple[list[SetupIssue], dict]:
    if len(values) != FIC_LOAD_COUNT or any(len(row) != FIC_RPM_COUNT for row in values):
        raise ValueError("Ignition map must contain exactly 17 load rows by 21 RPM columns.")
    matrix = [[float(value) for value in row] for row in values]
    flat = [value for row in matrix for value in row]
    if not all(math.isfinite(value) for value in flat):
        raise ValueError("Ignition map contains a non-finite value.")
    issues = []
    positive = sum(value > 0 for value in flat)
    if positive:
        issues.append(SetupIssue(
            "stop", "Ignition map",
            f"{positive} positive cell(s) are invalid: the F/IC ignition map is retard-only.",
        ))
    minimum = min(flat)
    if minimum < -abs(attention_limit_deg):
        issues.append(SetupIssue(
            "review", "Ignition map",
            f"Maximum retard is {abs(minimum):.1f}°, beyond the configured {attention_limit_deg:.1f}° attention threshold.",
        ))
    horizontal = max(
        (abs(row[index + 1] - row[index]) for row in matrix for index in range(FIC_RPM_COUNT - 1)),
        default=0,
    )
    vertical = max(
        (abs(matrix[row + 1][column] - matrix[row][column])
         for row in range(FIC_LOAD_COUNT - 1) for column in range(FIC_RPM_COUNT)),
        default=0,
    )
    largest_step = max(horizontal, vertical)
    if largest_step > 2.0:
        issues.append(SetupIssue(
            "review", "Ignition map",
            f"Largest adjacent timing step is {largest_step:.1f}°. Review the transition and slew behavior.",
        ))
    load_rows = schema.displayed_load_axis()
    if schema.load_units == "PSIA":
        vacuum_retard = [
            matrix[row][column]
            for row, load in enumerate(load_rows) if load < atmospheric_psia - 0.5
            for column in range(FIC_RPM_COUNT)
            if matrix[row][column] < 0
        ]
        if vacuum_retard:
            issues.append(SetupIssue(
                "info", "Ignition map",
                f"{len(vacuum_retard)} vacuum/low-load cells contain retard; confirm this is intentional.",
            ))
        high_rows = [
            row for row, load in enumerate(load_rows)
            if load >= atmospheric_psia + 1.0
        ]
        high_zeroes = sum(
            matrix[row][column] == 0 for row in high_rows
            for column in range(FIC_RPM_COUNT)
        )
        if high_rows and high_zeroes:
            issues.append(SetupIssue(
                "review", "Ignition map",
                f"{high_zeroes} boosted cells contain zero F/IC retard. This is not automatically unsafe, but base ECU timing and knock margin must be established.",
            ))
    metrics = {
        "minimum_value": minimum,
        "maximum_value": max(flat),
        "positive_cells": positive,
        "nonzero_cells": sum(value != 0 for value in flat),
        "largest_adjacent_step_deg": largest_step,
    }
    return issues, metrics


def build_retard_scaffold(schema: MapSchema, atmospheric_psia: float,
                          start_psig: float, retard_per_psi: float,
                          maximum_retard_deg: float, ramp_start_rpm: float = 0,
                          full_retard_rpm: float = 0) -> list[list[float]]:
    if schema.load_source != "MAP" or schema.load_units not in {"PSIA", "kPa abs"}:
        raise ValueError("Pressure-based retard scaffold requires an ignition MAP load axis.")
    if retard_per_psi < 0 or maximum_retard_deg < 0:
        raise ValueError("Retard rate and cap are entered as positive magnitudes.")
    loads = schema.displayed_load_axis()
    if schema.load_units == "kPa abs":
        loads = convert_pressure_axis(loads, "kPa abs", "PSIA")
    result = []
    for load_psia in loads:
        boost_psig = load_psia - atmospheric_psia
        base = -min(maximum_retard_deg, max(0.0, boost_psig - start_psig) * retard_per_psi)
        row = []
        for rpm in sorted(schema.rpm_axis):
            if full_retard_rpm > ramp_start_rpm and rpm < full_retard_rpm:
                factor = max(0.0, min(1.0, (rpm - ramp_start_rpm) / (full_retard_rpm - ramp_start_rpm)))
            else:
                factor = 1.0
            row.append(round(base * factor, 2))
        result.append(row)
    return result


def retard_only_overlay(current, scaffold):
    """Preserve or add retard; never reduce existing retard automatically."""
    if len(current) != len(scaffold) or any(len(a) != len(b) for a, b in zip(current, scaffold)):
        raise ValueError("Current map and scaffold dimensions differ.")
    return [
        [min(float(current_value), float(scaffold_value))
         for current_value, scaffold_value in zip(current_row, scaffold_row)]
        for current_row, scaffold_row in zip(current, scaffold)
    ]


def compare_configs(left: CalibrationConfig, right: CalibrationConfig) -> list[dict]:
    rows = []

    def walk(prefix, a, b):
        keys = sorted(set(a) | set(b))
        for key in keys:
            path = f"{prefix}.{key}" if prefix else key
            av, bv = a.get(key), b.get(key)
            if isinstance(av, dict) and isinstance(bv, dict):
                walk(path, av, bv)
            elif av != bv:
                rows.append({"setting": path, "earlier": av, "later": bv})

    walk("setup", left.setup, right.setup)
    for map_id in sorted(set(left.schemas) | set(right.schemas)):
        a, b = left.schemas.get(map_id), right.schemas.get(map_id)
        if a is None or b is None:
            rows.append({"setting": f"schemas.{map_id}", "earlier": bool(a), "later": bool(b)})
            continue
        walk(f"schemas.{map_id}", asdict(a), asdict(b))
    walk("channel_aliases", left.channel_aliases, right.channel_aliases)
    for map_id in sorted(set(left.maps) | set(right.maps)):
        a, b = left.maps.get(map_id), right.maps.get(map_id)
        if a is None or b is None:
            rows.append({
                "setting": f"maps.{map_id}",
                "earlier": "present" if a is not None else "not stored",
                "later": "present" if b is not None else "not stored",
            })
            continue
        try:
            if len(a) != len(b) or any(len(x) != len(y) for x, y in zip(a, b)):
                rows.append({
                    "setting": f"maps.{map_id}.dimensions",
                    "earlier": f"{len(a)}×{len(a[0]) if a else 0}",
                    "later": f"{len(b)}×{len(b[0]) if b else 0}",
                })
                continue
            deltas = [
                float(right_value) - float(left_value)
                for left_row, right_row in zip(a, b)
                for left_value, right_value in zip(left_row, right_row)
            ]
            changed = [value for value in deltas if abs(value) > 1e-12]
            if changed:
                rows.append({
                    "setting": f"maps.{map_id}.cell_changes",
                    "earlier": f"{len(changed)} changed cell(s)",
                    "later": (
                        f"range {min(changed):+.3g} to {max(changed):+.3g}; "
                        f"mean {sum(changed) / len(changed):+.3g}"
                    ),
                })
        except (TypeError, ValueError):
            rows.append({
                "setting": f"maps.{map_id}",
                "earlier": "stored values could not be compared",
                "later": "review source JSON",
            })
    return rows
