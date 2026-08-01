"""Read-only importer for AEM F/IC 6 ``.fi6`` calibration databases.

AEM FI6 3.04 files are Microsoft Jet databases.  Their ordinary metadata and
gauge tables are readable through the 32-bit Access ODBC driver.  The active
calibration is stored in a 3,255-byte obfuscated EEPROM snapshot.  This module
decodes the validated 3.04 layout without ever opening the source for writing.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import base64
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
from typing import Callable

from map_schemas import CalibrationConfig, MapSchema


JET_SIGNATURE = b"\x00\x01\x00\x00Standard Jet DB"
FI6_DATABASE_VERSION = "3.04"
SNAPSHOT_BYTES = 3255
OBFUSCATION_KEY = b"567735570"
LOAD_COUNT = 17
RPM_COUNT = 21
MAP_CELLS = LOAD_COUNT * RPM_COUNT


@dataclass(frozen=True)
class FI6Map:
    map_id: str
    name: str
    load_source: str
    load_units: str
    mode: str
    cell_units: str
    load_axis: list[float]
    rpm_axis: list[float]
    values: list[list[float]]
    storage_offset: int
    nonzero_cells: int
    minimum: float
    maximum: float
    confidence: str = "high"
    note: str = ""


@dataclass
class FI6Import:
    source_path: Path
    source_sha256: str
    database_version: str
    database_user: str
    snapshot_id: int
    snapshot_count: int
    maps: dict[str, FI6Map]
    metadata: dict
    safe_general: dict
    aux_gauge: dict
    mode_hints: dict
    warnings: list[str] = field(default_factory=list)


class FI6ImportError(ValueError):
    pass


_JET_READER_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$dbPath = $env:FIC6_IMPORT_PATH
if (-not $dbPath) { throw 'FIC6_IMPORT_PATH is missing.' }
$connection = New-Object System.Data.Odbc.OdbcConnection(
    'Driver={Microsoft Access Driver (*.mdb)};Dbq=' + $dbPath + ';Readonly=1;'
)
$connection.Open()
try {
    $command = $connection.CreateCommand()
    $command.CommandText = @'
SELECT users,database_versions,com_ports,load_display_units,max_rpm,
       undo_last,ee2_data_changed,ee2_update_count,map_lo_cal_pressure,
       map_hi_cal_pressure,view_as_afr
FROM config_data
'@
    $reader = $command.ExecuteReader()
    if (-not $reader.Read()) { throw 'config_data has no row.' }
    $config = [ordered]@{
        users = [string]$reader.GetValue(0)
        database_versions = [string]$reader.GetValue(1)
        com_ports = [int]$reader.GetValue(2)
        load_display_units = [int]$reader.GetValue(3)
        max_rpm = [int]$reader.GetValue(4)
        undo_last = [int]$reader.GetValue(5)
        ee2_data_changed = [bool]$reader.GetValue(6)
        ee2_update_count = [int]$reader.GetValue(7)
        map_lo_cal_pressure = [double]$reader.GetValue(8)
        map_hi_cal_pressure = [double]$reader.GetValue(9)
        view_as_afr = [bool]$reader.GetValue(10)
    }
    $reader.Close()

    $command.CommandText = 'SELECT * FROM gauge_afr'
    $reader = $command.ExecuteReader()
    if (-not $reader.Read()) { throw 'gauge_afr has no row.' }
    $gauge = [ordered]@{
        drop_down_name = [string]$reader.GetValue(0)
        name = [string]$reader.GetValue(1)
        units = [string]$reader.GetValue(2)
        afr_max_scale = [double]$reader.GetValue(3)
        afr_min_scale = [double]$reader.GetValue(4)
        digit_dp = [int]$reader.GetValue(5)
        scale_dp = [int]$reader.GetValue(6)
        afr_yellow = [double]$reader.GetValue(7)
        afr_red = [double]$reader.GetValue(8)
        afr_hi_alarm = [double]$reader.GetValue(9)
        major_ticks = [double]$reader.GetValue(10)
        minor_ticks = [double]$reader.GetValue(11)
        curve = @()
    }
    for ($index = 0; $index -lt 10; $index++) {
        $gauge.curve += ,@(
            [double]$reader.GetValue(12 + $index),
            [double]$reader.GetValue(22 + $index)
        )
    }
    $reader.Close()

    $command.CommandText = 'SELECT undos,user_type FROM ignition ORDER BY undos'
    $reader = $command.ExecuteReader()
    $snapshots = @()
    while ($reader.Read()) {
        $blob = [byte[]]$reader.GetValue(1)
        $snapshots += [ordered]@{
            id = [int]$reader.GetValue(0)
            bytes = $blob.Length
            base64 = [Convert]::ToBase64String($blob)
        }
    }
    $reader.Close()

    [ordered]@{
        config = $config
        gauge = $gauge
        snapshots = $snapshots
    } | ConvertTo-Json -Depth 8 -Compress
}
finally {
    $connection.Close()
}
"""


def _powershell32() -> Path:
    windows = Path(os.environ.get("WINDIR", r"C:\Windows"))
    candidates = (
        windows / "SysWOW64" / "WindowsPowerShell" / "v1.0" / "powershell.exe",
        windows / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe",
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FI6ImportError("Windows PowerShell could not be found.")


def read_jet_payload(path: str | Path) -> dict:
    """Read FI6 tables through the 32-bit Jet driver without modifying them."""
    source = Path(path).resolve()
    if not source.is_file():
        raise FI6ImportError(f"FI6 file does not exist: {source}")
    with source.open("rb") as stream:
        signature = stream.read(len(JET_SIGNATURE))
    if signature != JET_SIGNATURE:
        raise FI6ImportError(
            "This file does not have the Microsoft Jet signature used by AEM FI6 files."
        )
    environment = dict(os.environ)
    environment["FIC6_IMPORT_PATH"] = str(source)
    try:
        process = subprocess.run(
            [
                str(_powershell32()), "-NoProfile", "-NonInteractive",
                "-ExecutionPolicy", "Bypass", "-Command", _JET_READER_SCRIPT,
            ],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", env=environment, timeout=45, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise FI6ImportError(f"Could not start the read-only Jet bridge: {exc}") from exc
    if process.returncode:
        detail = (process.stderr or process.stdout).strip()
        raise FI6ImportError(
            "The 32-bit Microsoft Access/Jet driver could not read this FI6 file. "
            f"{detail}"
        )
    try:
        return json.loads(process.stdout)
    except json.JSONDecodeError as exc:
        raise FI6ImportError(
            "The Jet bridge returned data that could not be decoded."
        ) from exc


def decode_snapshot(obfuscated: bytes) -> bytes:
    if len(obfuscated) != SNAPSHOT_BYTES:
        raise FI6ImportError(
            f"Expected a {SNAPSHOT_BYTES:,}-byte FI6 snapshot; found "
            f"{len(obfuscated):,} bytes."
        )
    return bytes(
        (byte - OBFUSCATION_KEY[index % len(OBFUSCATION_KEY)]) & 0xFF
        for index, byte in enumerate(obfuscated)
    )


def _u16_axis(data: bytes, offset: int, count: int, divisor=1.0) -> list[float]:
    values = struct.unpack_from("<" + "H" * count, data, offset)
    result = [round(value / divisor, 4) for value in values]
    if any(right <= left for left, right in zip(result, result[1:])):
        raise FI6ImportError(f"Invalid or unordered FI6 axis at 0x{offset:X}.")
    return result


def _signed(byte: int) -> int:
    return byte - 256 if byte >= 128 else byte


def _percent(byte: int) -> float:
    return round(_signed(byte) * 100.0 / 128.0, 1)


def _o2_offset(byte: int) -> float:
    # FI6 3.04's displayed Offset table uses approximately 4.84 mV/count.
    return round(_signed(byte) * 0.00484, 3)


def _retard(byte: int) -> float:
    return round(-float(byte) / 8.0, 3)


def _map_grid(
    data: bytes, offset: int, converter: Callable[[int], float]
) -> list[list[float]]:
    raw = data[offset:offset + MAP_CELLS]
    if len(raw) != MAP_CELLS:
        raise FI6ImportError(f"Map at 0x{offset:X} is truncated.")
    # FI6 stores one 17-load column for each of 21 RPM breakpoints.  Studio
    # stores the transposed, human-facing form: 17 load rows × 21 RPM columns.
    return [
        [converter(raw[rpm * LOAD_COUNT + load]) for rpm in range(RPM_COUNT)]
        for load in range(LOAD_COUNT)
    ]


def _build_map(
    data: bytes, map_id: str, name: str, load_source: str, load_units: str,
    mode: str, cell_units: str, load_axis: list[float], rpm_axis: list[float],
    offset: int, converter: Callable[[int], float], confidence="high", note="",
) -> FI6Map:
    values = _map_grid(data, offset, converter)
    flattened = [value for row in values for value in row]
    return FI6Map(
        map_id, name, load_source, load_units, mode, cell_units,
        load_axis, rpm_axis, values, offset,
        sum(abs(value) > 1e-12 for value in flattened),
        min(flattened), max(flattened), confidence, note,
    )


def decode_304_maps(snapshot: bytes) -> dict[str, FI6Map]:
    """Decode the map and breakpoint portions of an AEM FI6 3.04 snapshot."""
    data = decode_snapshot(snapshot)
    rpm_scale = 16.0 / 17.0
    maps = {}
    maps["o2"] = _build_map(
        data, "o2", "O2 signal", "MAP", "PSIA", "Offset", "volts",
        _u16_axis(data, 0x5E, LOAD_COUNT, 100.0),
        _u16_axis(data, 0x34, RPM_COUNT),
        0x87, _o2_offset,
        note="Offset-mode conversion validated against the supplied FI6 screenshot.",
    )
    maps["ignition"] = _build_map(
        data, "ignition", "Ignition", "MAP", "PSIA", "Retard",
        "degrees retard",
        _u16_axis(data, 0x220, LOAD_COUNT, 100.0),
        _u16_axis(data, 0x1F6, RPM_COUNT),
        0x243, _retard,
        note="Positive stored eighth-degree counts are displayed as negative retard.",
    )
    maps["maf"] = _build_map(
        data, "maf", "MAF signal", "MAP", "PSIA", "Percent", "% signal",
        _u16_axis(data, 0x3DE, LOAD_COUNT, 100.0),
        _u16_axis(data, 0x3B4, RPM_COUNT),
        0x404, _percent,
    )
    maps["fuel_map"] = _build_map(
        data, "fuel_map", "Fuel · MAP load", "MAP", "PSIA", "Percent", "% fuel",
        _u16_axis(data, 0x5B8, LOAD_COUNT, 100.0),
        _u16_axis(data, 0x58E, RPM_COUNT),
        0x627, _percent,
    )
    maps["fuel_maf"] = _build_map(
        data, "fuel_maf", "Fuel · MAF load", "MAF", "V", "Percent", "% fuel",
        _u16_axis(data, 0x604, LOAD_COUNT, 1000.0),
        [round(value * rpm_scale, 2)
         for value in _u16_axis(data, 0x5DA, RPM_COUNT)],
        0x78C, _percent,
        note="The FI6 stores these RPM breakpoints in calibrated raw units.",
    )
    maps["analog_a"] = _build_map(
        data, "analog_a", "Analog A", "Analog A", "V", "Percent", "% signal",
        _u16_axis(data, 0x964, LOAD_COUNT, 1000.0),
        [round(value * rpm_scale, 2)
         for value in _u16_axis(data, 0x93A, RPM_COUNT)],
        0x986, _percent, confidence="medium",
        note=(
            "Raw Analog A voltage breakpoints were preserved. If Setup routes "
            "Analog A load from MAP, review the desired pressure display conversion."
        ),
    )
    maps["analog_b"] = _build_map(
        data, "analog_b", "Analog B", "Analog B", "V", "Percent", "% signal",
        _u16_axis(data, 0xB22, LOAD_COUNT, 1000.0),
        [round(value * rpm_scale, 2)
         for value in _u16_axis(data, 0xAF8, RPM_COUNT)],
        0xB44, _percent, confidence="medium",
        note="Raw Analog B voltage breakpoints were preserved.",
    )
    return maps


def _aux_from_payload(gauge: dict) -> dict:
    return {
        "face_name": str(gauge.get("name", "AFR")),
        "units": str(gauge.get("units", "AFR")),
        "digit_dp": int(gauge.get("digit_dp", 1)),
        "scale_dp": int(gauge.get("scale_dp", 0)),
        "scale_min": float(gauge.get("afr_min_scale", 10)),
        "scale_max": float(gauge.get("afr_max_scale", 20)),
        "major_ticks": float(gauge.get("major_ticks", 1)),
        "minor_ticks": float(gauge.get("minor_ticks", 0.5)),
        "yellow_start": float(gauge.get("afr_yellow", 17)),
        "red_start": float(gauge.get("afr_red", 18)),
        "alarm": float(gauge.get("afr_hi_alarm", 15)),
        "curve": [
            [float(pair[0]), float(pair[1])]
            for pair in gauge.get("curve", [])
            if isinstance(pair, list) and len(pair) == 2
        ],
    }


def inspect_fi6(path: str | Path) -> FI6Import:
    source = Path(path).resolve()
    payload = read_jet_payload(source)
    config = payload.get("config", {})
    version = str(config.get("database_versions", "")).strip()
    if version != FI6_DATABASE_VERSION:
        raise FI6ImportError(
            f"This importer currently validates AEM FI6 database version "
            f"{FI6_DATABASE_VERSION}; the file reports {version or 'unknown'}."
        )
    snapshots = payload.get("snapshots", [])
    if not snapshots:
        raise FI6ImportError("The FI6 ignition snapshot table is empty.")
    snapshot_id = int(config.get("undo_last", snapshots[0]["id"]))
    active = next(
        (item for item in snapshots if int(item.get("id", -1)) == snapshot_id),
        None,
    )
    if active is None:
        raise FI6ImportError(
            f"The active FI6 snapshot pointer {snapshot_id} does not exist."
        )
    try:
        snapshot = base64.b64decode(active["base64"], validate=True)
    except (KeyError, ValueError) as exc:
        raise FI6ImportError("The active FI6 snapshot could not be decoded.") from exc
    maps = decode_304_maps(snapshot)
    load_units = "PSIA" if int(config.get("load_display_units", 0)) == 0 else "kPa abs"
    raw = decode_snapshot(snapshot)
    o2_load_codes = {0: "MAP", 1: "MAF", 2: "TPS"}
    o2_mode_codes = {1: "Fixed", 2: "Percent", 3: "Offset", 4: "Voltage"}
    mode_hints = {
        "o2.load_input": o2_load_codes.get(raw[0x80]),
        "o2.mode": o2_mode_codes.get(raw[0x81]),
        "maf.mode": "Percent" if maps["maf"].minimum < 0 else None,
    }
    warnings = [
        "The source FI6 file was opened read-only and was not modified.",
        (
            "Advanced setup values stored in hardware-scaled EEPROM fields "
            "(injector response, acceleration, slew, logger thresholds, switched "
            "output, and O2 voltages) are shown as not imported until their "
            "version-specific scaling is independently validated."
        ),
        maps["analog_a"].note,
    ]
    return FI6Import(
        source, hashlib.sha256(source.read_bytes()).hexdigest().upper(),
        version, str(config.get("users", "")), snapshot_id, len(snapshots),
        maps,
        {
            "com_port": int(config.get("com_ports", 0)),
            "max_rpm_metadata": int(config.get("max_rpm", 0)),
            "ee2_data_changed": bool(config.get("ee2_data_changed", False)),
            "ee2_update_count": int(config.get("ee2_update_count", 0)),
            "map_lo_cal_pressure": float(config.get("map_lo_cal_pressure", 0)),
            "map_hi_cal_pressure": float(config.get("map_hi_cal_pressure", 0)),
            "view_as_afr": bool(config.get("view_as_afr", False)),
            "gauge_profile": str(payload.get("gauge", {}).get("drop_down_name", "")),
        },
        {"load_display_units": load_units},
        _aux_from_payload(payload.get("gauge", {})),
        {key: value for key, value in mode_hints.items() if value is not None},
        warnings,
    )


def merge_fi6_import(
    current: CalibrationConfig,
    imported: FI6Import,
    selected_maps: set[str],
    *,
    import_axes=True,
    import_values=True,
    import_general=True,
    import_aux=True,
    import_mode_hints=True,
) -> CalibrationConfig:
    """Merge only explicitly selected, read-only FI6 evidence into a config."""
    result = CalibrationConfig.from_dict(current.to_dict())
    for map_id in selected_maps:
        item = imported.maps[map_id]
        existing = result.schemas.get(map_id)
        if import_values and not import_axes:
            if existing is None:
                raise FI6ImportError(
                    f"{item.name} has no existing Studio schema; import its axes."
                )
            existing_load = sorted(float(value) for value in existing.load_axis)
            imported_load = sorted(float(value) for value in item.load_axis)
            existing_rpm = sorted(float(value) for value in existing.rpm_axis)
            imported_rpm = sorted(float(value) for value in item.rpm_axis)
            if existing_load != imported_load or existing_rpm != imported_rpm:
                raise FI6ImportError(
                    f"{item.name} values cannot be imported without their axes "
                    "because the current breakpoints are different."
                )
        if import_axes:
            result.schemas[map_id] = MapSchema(
                map_id, item.name, list(item.load_axis), list(item.rpm_axis),
                item.load_source, item.load_units, item.mode, item.cell_units,
                load_descending=item.load_units in {"PSIA", "kPa abs"},
                configured=True,
            )
            if existing and not import_mode_hints:
                result.schemas[map_id].mode = existing.mode
        if import_values:
            # The decoded snapshot follows ascending load storage. Studio map
            # matrices follow the visible row order shown beside the table.
            rows = deepcopy(item.values)
            if result.schemas[map_id].load_descending:
                rows.reverse()
            result.maps[map_id] = rows
    if import_general:
        result.setup["general"].update(imported.safe_general)
    if import_aux:
        result.setup["aux_gauge"] = deepcopy(imported.aux_gauge)
    if import_mode_hints:
        for key, value in imported.mode_hints.items():
            group, setting = key.split(".", 1)
            if group in result.setup:
                result.setup[group][setting] = value
        if "o2" in selected_maps:
            result.schemas["o2"].mode = imported.mode_hints.get(
                "o2.mode", result.schemas["o2"].mode
            )
    result.name = f"{imported.source_path.stem} · FI6 import"
    provenance = (
        f"Read-only FI6 import: {imported.source_path.name}; "
        f"database {imported.database_version}; snapshot {imported.snapshot_id}/"
        f"{imported.snapshot_count}; SHA-256 {imported.source_sha256}."
    )
    result.notes = (result.notes.rstrip() + "\n" + provenance).strip()
    result.history.append({
        "action": "read-only FI6 import",
        "source": imported.source_path.name,
        "sha256": imported.source_sha256,
        "database_version": imported.database_version,
        "snapshot_id": imported.snapshot_id,
        "maps": sorted(selected_maps),
    })
    return result
