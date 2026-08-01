#!/usr/bin/env python3
"""FIC6 Log Studio analysis engine.

The public ``run`` function remains compatible with Processor 3 while the
engine also emits event-level summaries used by the v4 interfaces.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd

from map_schemas import (
    CalibrationConfig, MapSchema, default_config, load_channel_for_schema,
)
from profiles import VERSION

_DEFAULT_CONFIG = default_config()
RPM_AXIS = np.array(_DEFAULT_CONFIG.schemas["fuel_map"].rpm_axis, dtype=float)
LOAD_AXIS = np.array(_DEFAULT_CONFIG.schemas["fuel_map"].load_axis, dtype=float)
# The F/IC O2 map uses its own 17-row load axis.  Keep this separate from
# fuel/MAF map geometry so an O2 paste can never be silently shifted a row.
O2_LOAD_AXIS = np.array([3, 5, 7, 9, 13, 14.7, 15.7, 16.7, 17.7,
                         18.7, 19.7, 20.7, 21.7, 22.7, 23.7, 24.7, 25.7])

TORQUE_OPTIONAL_CHANNELS = (
    ("intake_temp_c", "Intake-air temperature", "°C"),
    ("coolant_c", "Engine coolant temperature", "°C"),
    ("knock_retard_deg", "Knock retard", "°"),
    ("knock_feedback_counts", "Knock feedback", "counts"),
    ("knock_sensor_v", "Knock-sensor voltage", "V"),
    ("fuel_rail_pressure_psi", "Fuel-rail pressure", "psi"),
    ("torque_map_abs_psi", "Torque manifold absolute pressure", "psi abs"),
    ("o2_bank1_sensor1_v", "ECU O2 Bank 1 Sensor 1", "V"),
    ("ecu_wideband_lambda", "ECU wide-range O2", "λ"),
    ("commanded_lambda", "Commanded equivalence ratio", "λ"),
    ("engine_load_pct", "Calculated engine load", "%"),
    ("absolute_load_pct", "Absolute engine load", "%"),
)


def normalized(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def find_column(columns, aliases, *, contains=False):
    """Resolve odd/revised headers, preferring exact normalized matches."""
    lookup = [(normalized(c), c) for c in columns]
    for alias in aliases:
        key = normalized(alias)
        for candidate, original in lookup:
            if candidate == key:
                return original
    if contains:
        for alias in aliases:
            key = normalized(alias)
            for candidate, original in lookup:
                if key and key in candidate:
                    return original
    return None


def numeric(series):
    return pd.to_numeric(series, errors="coerce")


def torque_channel_inventory(frame: pd.DataFrame) -> list[dict]:
    """Describe supported optional Torque PIDs that contain real samples."""
    rows = []
    for column, label, unit in TORQUE_OPTIONAL_CHANNELS:
        if column not in frame:
            continue
        values = pd.to_numeric(frame[column], errors="coerce").dropna()
        if values.empty:
            continue
        rows.append({
            "column": column,
            "label": label,
            "unit": unit,
            "samples": int(len(values)),
            "minimum": float(values.min()),
            "median": float(values.median()),
            "maximum": float(values.max()),
        })
    return rows


def parse_gps_time(series):
    cleaned = (series.astype(str)
               .str.replace(r"\s+(EDT|EST|CDT|CST|MDT|MST|PDT|PST)\s+", " ", regex=True)
               .str.strip())
    return pd.to_datetime(cleaned, errors="coerce")


def parse_device_time(series):
    """Parse Torque's millisecond-resolution local Device Time column."""
    return pd.to_datetime(
        series.astype(str).str.strip(),
        format="%d-%b-%Y %H:%M:%S.%f",
        errors="coerce",
    )


def canonical_fic(path: Path, channel_aliases=None) -> pd.DataFrame:
    df = pd.read_csv(path, sep="\t", engine="python", encoding="utf-8")
    aliases = {
        "elapsed_s": (["Time/s", "elapsed time", "time seconds"], False),
        "rpm": (["Engine Speed", "RPM"], False),
        "throttle": (["Throttle"], False),
        "fic_fuel_trim": (["Fuel trim"], False),
        "maf_in": (["Maf in", "MAF input"], False),
        "maf_out": (["Maf out", "MAF output"], False),
        "battery_v": (["Battery"], False),
        "o2_bank1": (["O2 bank1", "O2 bank 1"], False),
        "o2_bank2": (["O2 bank2", "O2 bank 2"], False),
        "injector_duty_pct": (["Inj1 %", "Injector 1 %"], False),
        # In FIC6 logs this channel is the selected load source; this project
        # explicitly defines it as absolute manifold pressure in PSIA.
        "map_psia": (["Engine Load"], False),
        "afr": (["AFR", "Air Fuel Ratio"], False),
        "ignition_trim": (["Ignition trim"], False),
        "analog_a": (["Analog A", "Analog A input"], False),
        "analog_b": (["Analog B", "Analog B input"], False),
    }
    channel_aliases = channel_aliases or {}
    out = pd.DataFrame(index=df.index)
    for name, (names, fuzzy) in aliases.items():
        custom = channel_aliases.get(f"fic.{name}", channel_aliases.get(name))
        col = custom if custom in df.columns else find_column(df.columns, names, contains=fuzzy)
        out[name] = numeric(df[col]) if col else np.nan
    if out["elapsed_s"].notna().sum() == 0 or out["rpm"].notna().sum() == 0:
        raise ValueError("FIC6 log needs elapsed time and Engine Speed/RPM columns.")
    out = out.dropna(subset=["elapsed_s"]).sort_values("elapsed_s")
    return out


def canonical_torque(path: Path, channel_aliases=None) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8")
    aliases = {
        "gps_time": (["GPS Time", "GPS_Time"], False),
        "device_time": (["Device Time", "Device_Time"], False),
        "rpm": (["Engine RPM(rpm)", "Engine RPM", "RPM"], False),
        "ltft": (["Fuel Trim Bank 1 Long Term(%)", "Long Term Fuel Trim"], True),
        "stft": (["Fuel Trim Bank 1 Short Term(%)", "Short Term Fuel Trim", "Shrt Term Fuel Trim"], True),
        "speed_mps": (["GPS Speed (Meters/second)", "GPS Speed"], False),
        "maf_gps": (["Mass Air Flow Rate(g/s)", "Mass Air Flow"], True),
        "relative_tps": (["Relative Throttle Position(%)", "Relative Throttle Position"], False),
        "timing_deg": (["Timing Advance(°)", "Timing Advance(Â°)", "Timing Advance"], True),
        "coolant_c": (["Engine Coolant Temperature(°C)", "Engine Coolant Temperature(Â°C)"], False),
        "coolant_f": (["Engine Coolant Temperature(°F)", "Engine Coolant Temperature(Â°F)"], False),
        "commanded_lambda": (["Commanded Equivalence Ratio(lambda)", "Commanded Equivalence Ratio"], True),
        "engine_load_pct": (["Engine Load(%)", "Calculated Engine Load(%)", "Engine Load"], False),
        "absolute_load_pct": (["Absolute Load Value(%)", "Engine Load(Absolute)(%)", "Absolute Load"], True),
        "fuel_system_status": (["Fuel System Status"], True),
        "intake_temp_c": ([
            "Intake Air Temperature(°C)", "Intake Air Temperature(Â°C)",
            "Intake Air Temp(°C)", "Intake Air Temp(Â°C)", "IAT(°C)", "IAT(Â°C)",
            "Intake Manifold Air Temperature(°C)",
        ], False),
        "intake_temp_f": ([
            "Intake Air Temperature(°F)", "Intake Air Temperature(Â°F)",
            "Intake Air Temp(°F)", "Intake Air Temp(Â°F)", "IAT(°F)", "IAT(Â°F)",
            "Intake Manifold Air Temperature(°F)",
        ], False),
        # Keep these meanings separate. A platform-specific feedback counter or
        # sensor voltage is not automatically crank degrees of timing retard.
        "knock_retard_deg": ([
            "Knock Retard", "Knock Retard(Â°)", "Knock Retard(°)",
            "Ignition Knock Retard(°)", "Knock Correction(°)",
        ], True),
        "knock_feedback_counts": ([
            "knock feedback sensor(counts)", "knock feedback value(counts)",
            "knock feedback sensor", "knock feedback value",
            "knock correction(counts)",
        ], True),
        "knock_sensor_v": ([
            "Knock Sensor Voltage(V)", "Knock Sensor 1 Voltage(V)",
            "Knock Sensor(V)", "Knock Sensor Voltage",
        ], True),
        "fuel_rail_pressure_psi": ([
            "Fuel Rail Pressure(psi)", "Fuel Pressure(psi)",
        ], True),
        "fuel_rail_pressure_kpa": ([
            "Fuel Rail Pressure(kPa)", "Fuel Pressure(kPa)",
        ], True),
        "torque_map_abs_psi": ([
            "Intake Manifold Absolute Pressure(psi)",
            "Intake Manfold Abs Pressure A(psi)",
            "Manifold Absolute Pressure(psi)",
        ], True),
        "torque_map_abs_kpa": ([
            "Intake Manifold Absolute Pressure(kPa)",
            "Intake Manfold Abs Pressure A(kPa)",
            "Manifold Absolute Pressure(kPa)",
        ], True),
        "o2_bank1_sensor1_v": ([
            "O2 Bank 1 Sensor 1 Voltage(V)", "Oxygen Sensor 1 Bank 1 Voltage(V)",
        ], True),
        "ecu_wideband_lambda": ([
            "O2 Bank 1 Sensor 1 Wide Range Equivalence Ratio(λ)",
            "O2 Bank 1 Sensor 1 Wide Range Equivalence Ratio",
            "Wide Range O2 Bank 1 Sensor 1 Equivalence Ratio",
        ], True),
    }
    channel_aliases = channel_aliases or {}
    out = pd.DataFrame(index=df.index)
    device_col = find_column(df.columns, aliases["device_time"][0])
    gps_col = find_column(df.columns, aliases["gps_time"][0])
    if device_col:
        device_time = parse_device_time(df[device_col])
    else:
        device_time = pd.Series(pd.NaT, index=df.index)
    if device_time.notna().sum() >= 20:
        # GPS Time is only second-resolution in Torque exports.  Prefer
        # Device Time whenever available so high-rate logging remains native.
        out["time"] = device_time
    elif gps_col:
        out["time"] = parse_gps_time(df[gps_col])
    else:
        raise ValueError("Torque log needs a Device Time or GPS Time column.")
    for name, (names, fuzzy) in aliases.items():
        if name in {"gps_time", "device_time"}:
            continue
        custom = channel_aliases.get(f"torque.{name}", channel_aliases.get(name))
        col = custom if custom in df.columns else find_column(df.columns, names, contains=fuzzy)
        out[name] = numeric(df[col]) if col else np.nan
    out["coolant_c"] = out["coolant_c"].combine_first((out["coolant_f"] - 32) * 5 / 9)
    out["intake_temp_c"] = out["intake_temp_c"].combine_first((out["intake_temp_f"] - 32) * 5 / 9)
    out["fuel_rail_pressure_psi"] = out["fuel_rail_pressure_psi"].combine_first(
        out["fuel_rail_pressure_kpa"] * 0.1450377377
    )
    out["torque_map_abs_psi"] = out["torque_map_abs_psi"].combine_first(
        out["torque_map_abs_kpa"] * 0.1450377377
    )
    out = out.drop(
        columns=[
            "coolant_f", "intake_temp_f", "fuel_rail_pressure_kpa",
            "torque_map_abs_kpa",
        ],
        errors="ignore",
    )
    if out["rpm"].notna().sum() == 0:
        raise ValueError("Torque log needs an Engine RPM column.")
    return out.dropna(subset=["time"]).sort_values("time").drop_duplicates("time")


def alignment_score(offset, fic_t, fic_rpm, torque_t, torque_rpm):
    query = torque_t - offset
    predicted = np.interp(query, fic_t, fic_rpm, left=np.nan, right=np.nan)
    valid = np.isfinite(predicted) & np.isfinite(torque_rpm)
    if valid.sum() < 20:
        return np.inf
    error = np.abs(predicted[valid] - torque_rpm[valid])
    # Trim out RPM logger spikes and emphasize typical agreement.
    return float(np.nanmedian(error) + 0.15 * np.nanpercentile(error, 75))


def align_fic_to_torque(fic, torque, search_seconds=120.0):
    base = torque["time"].iloc[0]
    torque_t = (torque["time"] - base).dt.total_seconds().to_numpy(float)
    torque_rpm = torque["rpm"].to_numpy(float)
    good = fic[["elapsed_s", "rpm"]].dropna()
    fic_t = good["elapsed_s"].to_numpy(float)
    fic_rpm = good["rpm"].to_numpy(float)

    coarse = np.arange(-search_seconds, search_seconds + 0.25, 0.25)
    scores = np.array([alignment_score(x, fic_t, fic_rpm, torque_t, torque_rpm) for x in coarse])
    best = float(coarse[int(np.argmin(scores))])
    fine = np.arange(best - 0.30, best + 0.301, 0.01)
    fine_scores = np.array([alignment_score(x, fic_t, fic_rpm, torque_t, torque_rpm) for x in fine])
    offset = float(fine[int(np.argmin(fine_scores))])
    fic = fic.copy()
    fic["time"] = base + pd.to_timedelta(fic["elapsed_s"] + offset, unit="s")
    return fic, offset, float(np.min(fine_scores))


def nearest_axis(values, axis):
    arr = np.asarray(values, dtype=float)
    idx = np.abs(arr[:, None] - axis[None, :]).argmin(axis=1)
    return axis[idx]


def merge_native(fic, torque):
    left = fic.sort_values("time").copy()
    right = torque.sort_values("time").copy()
    left["time"] = left["time"].astype("datetime64[ns]")
    right["time"] = right["time"].astype("datetime64[ns]")
    right["torque_sample_time"] = right["time"]
    fused = pd.merge_asof(left, right, on="time", direction="nearest",
                          tolerance=pd.Timedelta("750ms"), suffixes=("_fic", "_ecu"))
    fused["torque_sample_age_s"] = (
        fused["time"] - fused["torque_sample_time"]
    ).dt.total_seconds().abs()
    return fused


def torque_native_view(fic, torque):
    selected = fic[["time", "rpm", "map_psia", "afr", "throttle", "fic_fuel_trim",
                    "maf_in", "maf_out", "battery_v", "ignition_trim",
                    "o2_bank1", "o2_bank2", "injector_duty_pct",
                    "analog_a", "analog_b"]].rename(
                        columns={"rpm": "fic_rpm"}
                    ).sort_values("time")
    selected = selected.copy()
    native = torque.sort_values("time").copy()
    selected["time"] = selected["time"].astype("datetime64[ns]")
    native["time"] = native["time"].astype("datetime64[ns]")
    return pd.merge_asof(native, selected, on="time",
                         direction="nearest", tolerance=pd.Timedelta("200ms"))


def schema_axes(schema: MapSchema):
    return np.asarray(schema.load_axis, dtype=float), np.asarray(schema.rpm_axis, dtype=float)


def add_schema_cells(frame, schema: MapSchema, rpm_column="rpm"):
    """Add generic load/RPM cell coordinates using one map's own schema."""
    d = frame.copy()
    load_column = load_channel_for_schema(schema)
    if load_column not in d or pd.to_numeric(d[load_column], errors="coerce").notna().sum() == 0:
        raise ValueError(
            f"{schema.name} uses {schema.load_source}, but log channel {load_column!r} is unavailable."
        )
    load_axis, rpm_axis = schema_axes(schema)
    d["analysis_load"] = pd.to_numeric(d[load_column], errors="coerce")
    d["map_cell_load"] = nearest_axis(d["analysis_load"], load_axis)
    d["map_cell_rpm"] = nearest_axis(pd.to_numeric(d[rpm_column], errors="coerce"), rpm_axis)
    d["load_source"] = schema.load_source
    d["load_units"] = schema.load_units
    if schema.load_units == "PSIA":
        d["map_cell_psia"] = d["map_cell_load"]
    return d


def closed_loop_analysis(native, atm_psia, schema=None):
    schema = schema or _DEFAULT_CONFIG.schemas["maf"]
    d = native.copy()
    dt = d["time"].diff().dt.total_seconds().replace(0, np.nan)
    # Torque can now export at 10 Hz while its RPM PID may remain cached for
    # several rows.  Use the contemporaneous F/IC RPM for steady-state
    # detection and cell binning; keep Torque RPM untouched for diagnostics.
    d["analysis_rpm"] = d["fic_rpm"].combine_first(d["rpm"])
    d["rpm_rate"] = d["analysis_rpm"].diff() / dt
    load_column = load_channel_for_schema(schema)
    if load_column not in d or d[load_column].notna().sum() == 0:
        load_column = "map_psia"
    d["analysis_load"] = d[load_column]
    d["load_rate"] = d["analysis_load"].diff() / dt
    d["throttle_rate"] = d["throttle"].diff() / dt
    d["total_trim"] = d["ltft"] + d["stft"]
    d["maf_reduction_percent"] = (1 - d["maf_out"] / d["maf_in"]) * 100
    d["steady"] = (
        d["analysis_rpm"].between(800, 4000)
        & d["map_psia"].between(0, atm_psia - 0.2)
        & d["afr"].between(12.0, 17.5)
        & d["rpm_rate"].abs().le(250)
        & d["load_rate"].abs().le(1.5)
        & d["throttle_rate"].abs().le(8)
    )
    steady = d[d["steady"]].copy()
    if steady.empty:
        return pd.DataFrame(), d
    load_axis, rpm_axis = schema_axes(schema)
    steady["map_cell_load"] = nearest_axis(steady["analysis_load"], load_axis)
    steady["map_cell_rpm"] = nearest_axis(steady["analysis_rpm"], rpm_axis)
    steady["load_source"] = schema.load_source
    steady["load_units"] = schema.load_units
    if schema.load_units == "PSIA":
        steady["map_cell_psia"] = steady["map_cell_load"]
    grouped = steady.groupby(["map_cell_load", "map_cell_rpm"], observed=False)
    summary = grouped.agg(
        native_samples=("total_trim", "size"),
        median_ltft=("ltft", "median"),
        median_stft=("stft", "median"),
        median_total_trim=("total_trim", "median"),
        mean_total_trim=("total_trim", "mean"),
        trim_std=("total_trim", "std"),
        median_afr=("afr", "median"),
        median_fic_fuel_trim=("fic_fuel_trim", "median"),
        median_maf_reduction_percent=("maf_reduction_percent", "median"),
        mean_map_psia=("map_psia", "mean"),
        mean_map_load=("analysis_load", "mean"),
        mean_rpm=("analysis_rpm", "mean"),
    ).reset_index()
    summary["load_source"] = schema.load_source
    summary["load_units"] = schema.load_units
    if schema.load_units == "PSIA":
        summary["map_cell_psia"] = summary["map_cell_load"]
    # Conservative first-pass MAF delta: 35% of observed net trim, max 3 points.
    summary["suggested_maf_delta_points"] = (
        summary["median_total_trim"] * 0.35
    ).clip(-3.0, 3.0).round(1)
    summary["confidence"] = np.select(
        [
            (summary["native_samples"] >= 12) & (summary["trim_std"] <= 5),
            (summary["native_samples"] >= 6) & (summary["trim_std"] <= 10),
        ],
        ["high", "medium"], default="low"
    )
    summary.loc[summary["confidence"] == "low", "suggested_maf_delta_points"] = np.nan
    return summary.sort_values(["map_cell_load", "map_cell_rpm"]), d


def boost_analysis(fic, atm_psia, target_afr=None, schema=None):
    schema = schema or _DEFAULT_CONFIG.schemas["fuel_map"]
    boost = fic[
        fic["map_psia"].ge(atm_psia)
        & fic["rpm"].ge(1500)
        & fic["afr"].between(7.5, 20)
    ].copy()
    if boost.empty:
        return pd.DataFrame()
    boost = add_schema_cells(boost, schema)
    summary = boost.groupby(["map_cell_load", "map_cell_rpm"], observed=False).agg(
        fic_samples=("afr", "size"),
        median_afr=("afr", "median"),
        afr_p10=("afr", lambda s: s.quantile(0.10)),
        afr_p90=("afr", lambda s: s.quantile(0.90)),
        mean_map_psia=("map_psia", "mean"),
        mean_rpm=("rpm", "mean"),
        median_fic_fuel_trim=("fic_fuel_trim", "median"),
        median_o2_bank1=("o2_bank1", "median"),
        peak_injector_duty_pct=("injector_duty_pct", "max"),
    ).reset_index()
    summary["load_source"] = schema.load_source
    summary["load_units"] = schema.load_units
    if schema.load_units == "PSIA":
        summary["map_cell_psia"] = summary["map_cell_load"]
    if target_afr:
        summary["target_afr"] = target_afr
        summary["suggested_fuel_delta_percent"] = (
            (summary["median_afr"] / target_afr - 1) * 100
        ).clip(-10, 10).round(1)
        summary.loc[summary["fic_samples"] < 30, "suggested_fuel_delta_percent"] = np.nan
    return summary.sort_values(["map_cell_load", "map_cell_rpm"])


def boost_events(fic, atm_psia, min_duration_s=0.30):
    """Summarize continuous boost pulls instead of treating samples in isolation."""
    d = fic.copy().sort_values("time")
    active = (
        d["map_psia"].gt(atm_psia)
        & d["rpm"].ge(1500)
        & d["throttle"].ge(20)
        & d["afr"].between(7.5, 20)
    )
    d["boost_event_id"] = active.ne(active.shift(fill_value=False)).cumsum()
    rows = []
    for _, event in d[active].groupby("boost_event_id"):
        duration = (event["time"].iloc[-1] - event["time"].iloc[0]).total_seconds()
        if duration < min_duration_s:
            continue
        rows.append({
            "start_time": event["time"].iloc[0],
            "end_time": event["time"].iloc[-1],
            "duration_s": round(duration, 2),
            "samples": len(event),
            "peak_map_psia": event["map_psia"].max(),
            "peak_boost_psig": event["map_psia"].max() - atm_psia,
            "peak_rpm": event["rpm"].max(),
            "peak_throttle_pct": event["throttle"].max(),
            "median_afr": event["afr"].median(),
            "afr_p10": event["afr"].quantile(0.10),
            "afr_p90": event["afr"].quantile(0.90),
            "leanest_afr": event["afr"].max(),
            "richest_afr": event["afr"].min(),
            "median_o2_bank1": event["o2_bank1"].median(),
            "median_fic_fuel_trim": event["fic_fuel_trim"].median(),
            "peak_injector_duty_pct": event["injector_duty_pct"].max(),
        })
    return pd.DataFrame(rows)


def ignition_cell_analysis(native, schema=None, map_values=None):
    """Summarize commanded ECU timing and F/IC retard without optimizing spark."""
    schema = schema or _DEFAULT_CONFIG.schemas["ignition"]
    d = native.copy()
    for column in (
        "timing_deg", "knock_retard_deg", "knock_feedback_counts",
        "knock_sensor_v", "intake_temp_c", "coolant_c",
        "fuel_rail_pressure_psi",
    ):
        if column not in d:
            d[column] = np.nan
    d["analysis_rpm"] = d["fic_rpm"].combine_first(d["rpm"])
    d = d[
        d["analysis_rpm"].ge(600)
        & d["ignition_trim"].between(-60, 0.01)
    ].copy()
    if d.empty:
        return pd.DataFrame(), pd.DataFrame([{
            "native_samples": 0, "observed_cells": 0, "total_cells": 17 * 21,
            "coverage_pct": 0.0, "maximum_logged_retard_deg": np.nan,
            "minimum_estimated_timing_deg": np.nan, "knock_samples": 0,
            "knock_feedback_samples": 0, "knock_sensor_samples": 0,
            "iat_samples": 0, "fuel_pressure_samples": 0,
        }])
    d = add_schema_cells(d, schema, "analysis_rpm")
    d["estimated_effective_timing_deg"] = d["timing_deg"] + d["ignition_trim"]
    d["expected_map_retard_deg"] = np.nan
    if map_values and len(map_values) == len(schema.load_axis):
        display_load = np.asarray(schema.displayed_load_axis(), dtype=float)
        display_rpm = np.asarray(sorted(schema.rpm_axis), dtype=float)
        matrix = np.asarray(map_values, dtype=float)
        if matrix.shape == (len(display_load), len(display_rpm)):
            load_index = np.abs(
                d["analysis_load"].to_numpy(float)[:, None] - display_load[None, :]
            ).argmin(axis=1)
            rpm_index = np.abs(
                d["analysis_rpm"].to_numpy(float)[:, None] - display_rpm[None, :]
            ).argmin(axis=1)
            d["expected_map_retard_deg"] = matrix[load_index, rpm_index]
            d["retard_tracking_error_deg"] = (
                d["ignition_trim"] - d["expected_map_retard_deg"]
            )
    grouped = d.groupby(["map_cell_load", "map_cell_rpm"], observed=False)
    summary = grouped.agg(
        native_samples=("ignition_trim", "size"),
        median_ecu_timing_deg=("timing_deg", "median"),
        ecu_timing_p10=("timing_deg", lambda s: s.quantile(0.10)),
        ecu_timing_p90=("timing_deg", lambda s: s.quantile(0.90)),
        median_fic_retard_deg=("ignition_trim", "median"),
        maximum_fic_retard_deg=("ignition_trim", "min"),
        median_estimated_timing_deg=("estimated_effective_timing_deg", "median"),
        minimum_estimated_timing_deg=("estimated_effective_timing_deg", "min"),
        median_expected_retard_deg=("expected_map_retard_deg", "median"),
        median_tracking_error_deg=("retard_tracking_error_deg", "median")
        if "retard_tracking_error_deg" in d else ("ignition_trim", lambda _: np.nan),
        maximum_knock_retard_deg=("knock_retard_deg", "max"),
        median_knock_feedback_counts=("knock_feedback_counts", "median"),
        knock_feedback_p10=("knock_feedback_counts", lambda s: s.quantile(0.10)),
        knock_feedback_p90=("knock_feedback_counts", lambda s: s.quantile(0.90)),
        maximum_knock_sensor_v=("knock_sensor_v", "max"),
        median_afr=("afr", "median"),
        median_map_psia=("map_psia", "median"),
        median_throttle_pct=("throttle", "median"),
        median_iat_c=("intake_temp_c", "median"),
        median_coolant_c=("coolant_c", "median"),
        median_fuel_rail_pressure_psi=("fuel_rail_pressure_psi", "median"),
    ).reset_index()
    summary["load_source"] = schema.load_source
    summary["load_units"] = schema.load_units
    if schema.load_units == "PSIA":
        summary["map_cell_psia"] = summary["map_cell_load"]
    summary["confidence"] = np.select(
        [summary["native_samples"].ge(12), summary["native_samples"].ge(6)],
        ["high", "medium"], default="low",
    )
    observed = len(summary)
    overall = pd.DataFrame([{
        "native_samples": len(d),
        "observed_cells": observed,
        "total_cells": len(schema.load_axis) * len(schema.rpm_axis),
        "coverage_pct": round(observed / (len(schema.load_axis) * len(schema.rpm_axis)) * 100, 1),
        "maximum_logged_retard_deg": d["ignition_trim"].min(),
        "minimum_estimated_timing_deg": d["estimated_effective_timing_deg"].min(),
        "knock_samples": int(d["knock_retard_deg"].notna().sum()),
        "knock_feedback_samples": int(d["knock_feedback_counts"].notna().sum()),
        "knock_feedback_min": d["knock_feedback_counts"].min(),
        "knock_feedback_median": d["knock_feedback_counts"].median(),
        "knock_feedback_max": d["knock_feedback_counts"].max(),
        "knock_sensor_samples": int(d["knock_sensor_v"].notna().sum()),
        "iat_samples": int(d["intake_temp_c"].notna().sum()),
        "fuel_pressure_samples": int(d["fuel_rail_pressure_psi"].notna().sum()),
        "tracking_samples": int(d["expected_map_retard_deg"].notna().sum()),
        "median_abs_tracking_error_deg": (
            d["retard_tracking_error_deg"].abs().median()
            if "retard_tracking_error_deg" in d else np.nan
        ),
    }])
    return summary.sort_values(["map_cell_load", "map_cell_rpm"]), overall


def ignition_events(fused, atm_psia, min_duration_s=0.30):
    d = fused.copy().sort_values("time")
    rpm_column = "rpm_fic" if "rpm_fic" in d else "rpm"
    active = (
        d["map_psia"].gt(atm_psia)
        & d[rpm_column].ge(1500)
        & d["throttle"].ge(20)
        & d["ignition_trim"].notna()
    )
    d["ignition_event_id"] = active.ne(active.shift(fill_value=False)).cumsum()
    rows = []
    for _, event in d[active].groupby("ignition_event_id"):
        duration = (event["time"].iloc[-1] - event["time"].iloc[0]).total_seconds()
        if duration < min_duration_s:
            continue
        estimated = event.get("timing_deg", pd.Series(np.nan, index=event.index)) + event["ignition_trim"]
        knock = event.get("knock_retard_deg", pd.Series(np.nan, index=event.index))
        knock_feedback = event.get(
            "knock_feedback_counts", pd.Series(np.nan, index=event.index)
        )
        rows.append({
            "start_time": event["time"].iloc[0],
            "end_time": event["time"].iloc[-1],
            "duration_s": round(duration, 2),
            "samples": len(event),
            "peak_map_psia": event["map_psia"].max(),
            "peak_boost_psig": event["map_psia"].max() - atm_psia,
            "peak_rpm": event[rpm_column].max(),
            "median_ecu_timing_deg": event.get("timing_deg", pd.Series(np.nan, index=event.index)).median(),
            "ecu_timing_p10": event.get("timing_deg", pd.Series(np.nan, index=event.index)).quantile(0.10),
            "ecu_timing_p90": event.get("timing_deg", pd.Series(np.nan, index=event.index)).quantile(0.90),
            "minimum_ecu_timing_deg": event.get("timing_deg", pd.Series(np.nan, index=event.index)).min(),
            "maximum_fic_retard_deg": event["ignition_trim"].min(),
            "estimated_timing_p10_deg": estimated.quantile(0.10),
            "estimated_timing_p90_deg": estimated.quantile(0.90),
            "minimum_estimated_timing_deg": estimated.min(),
            "maximum_knock_retard_deg": knock.max(),
            "knock_feedback_p10": knock_feedback.quantile(0.10),
            "median_knock_feedback_counts": knock_feedback.median(),
            "knock_feedback_p90": knock_feedback.quantile(0.90),
            "maximum_knock_sensor_v": event.get(
                "knock_sensor_v", pd.Series(np.nan, index=event.index)
            ).max(),
            "median_afr": event["afr"].median(),
            "leanest_afr": event["afr"].max(),
            "maximum_iat_c": event.get("intake_temp_c", pd.Series(np.nan, index=event.index)).max(),
            "maximum_coolant_c": event.get("coolant_c", pd.Series(np.nan, index=event.index)).max(),
            "minimum_fuel_rail_pressure_psi": event.get(
                "fuel_rail_pressure_psi", pd.Series(np.nan, index=event.index)
            ).min(),
        })
    return pd.DataFrame(rows)


def _hysteresis_states(values, lean_v=0.35, rich_v=0.65):
    """Return narrowband lean/rich states while retaining the prior mid state."""
    states = np.full(len(values), np.nan)
    state = np.nan
    for index, value in enumerate(np.asarray(values, dtype=float)):
        if not np.isfinite(value):
            continue
        if value <= lean_v:
            state = 0.0
        elif value >= rich_v:
            state = 1.0
        states[index] = state
    return states


def _estimate_o2_wideband_latency(frame):
    """Estimate how far the logged wideband response follows upstream O2.

    This is a signal-timing estimate, not a physical distance calculation.  It
    combines exhaust transport, sensor/controller response, and logger timing.
    """
    valid = frame[
        frame["rpm"].ge(600)
        & frame["o2_bank1"].between(0.0, 1.2)
        & frame["afr"].between(8.0, 20.0)
    ][["elapsed_s", "o2_bank1", "afr"]].dropna()
    if len(valid) < 80 or valid["elapsed_s"].max() - valid["elapsed_s"].min() < 8:
        return np.nan, np.nan, "insufficient"
    index = pd.to_timedelta(valid["elapsed_s"], unit="s")
    signal = valid.set_index(index)[["o2_bank1", "afr"]]
    signal = signal[~signal.index.duplicated(keep="first")].resample("50ms").mean()
    signal = signal.interpolate(limit=6).dropna()
    if len(signal) < 160:
        return np.nan, np.nan, "insufficient"
    # Rich is high narrowband voltage but low AFR, hence the inverted AFR.
    o2 = signal["o2_bank1"].rolling(5, center=True, min_periods=1).mean()
    rich = (-signal["afr"]).rolling(5, center=True, min_periods=1).mean()
    # Remove slow operating-point changes so switching edges carry more weight.
    o2 = (o2 - o2.rolling(21, center=True, min_periods=5).mean()).to_numpy(float)
    rich = (rich - rich.rolling(21, center=True, min_periods=5).mean()).to_numpy(float)
    if np.nanstd(o2) < 0.025 or np.nanstd(rich) < 0.08:
        return np.nan, np.nan, "low-activity"
    candidates = []
    for samples in range(0, 51):  # 0.00 through 2.50 seconds
        left = o2[:-samples] if samples else o2
        right = rich[samples:] if samples else rich
        good = np.isfinite(left) & np.isfinite(right)
        correlation = (
            float(np.corrcoef(left[good], right[good])[0, 1])
            if good.sum() >= 100 else np.nan
        )
        candidates.append(correlation)
    if not np.isfinite(candidates).any():
        return np.nan, np.nan, "insufficient"
    best = int(np.nanargmax(candidates))
    correlation = float(candidates[best])
    confidence = "high" if correlation >= 0.60 else "medium" if correlation >= 0.40 else "low"
    return round(best * 0.05, 2), round(correlation, 3), confidence


def o2_analysis(fic, min_hold_s=2.0, schema=None):
    """Analyze logged F/IC O2 behavior without assuming ECU closed-loop state."""
    schema = schema or _DEFAULT_CONFIG.schemas["o2"]
    d = fic.copy().sort_values("elapsed_s")
    valid = d[
        d["rpm"].ge(600)
        & d["o2_bank1"].between(0.0, 1.2)
    ].copy()
    empty_summary = pd.DataFrame([{
        "valid_samples": 0, "duration_s": 0.0, "median_o2_bank1_v": np.nan,
        "low_fraction_pct": np.nan, "high_fraction_pct": np.nan,
        "switch_count": 0, "switching_hz": np.nan, "hold_events": 0,
        "estimated_wideband_lag_s": np.nan, "latency_correlation": np.nan,
        "latency_confidence": "insufficient", "bank2_valid_samples": 0,
        "median_bank_delta_v": np.nan, "bank_correlation": np.nan,
    }])
    if len(valid) < 10:
        return empty_summary, pd.DataFrame(), pd.DataFrame()

    valid["o2_state"] = _hysteresis_states(valid["o2_bank1"])
    valid["state_change"] = valid["o2_state"].ne(valid["o2_state"].shift()) & valid["o2_state"].notna()
    switch_count = max(0, int(valid["state_change"].sum()) - 1)
    sample_gaps = valid["elapsed_s"].diff()
    typical_dt = float(sample_gaps[sample_gaps.between(0.001, 1.0)].median())
    if not np.isfinite(typical_dt):
        typical_dt = 0.01
    split_gap_s = max(0.5, typical_dt * 5)
    duration = float(sample_gaps[sample_gaps.between(0, split_gap_s)].sum())
    valid = add_schema_cells(valid, schema)
    cells = valid.groupby(["map_cell_load", "map_cell_rpm"], observed=False).agg(
        samples=("o2_bank1", "size"),
        median_o2_v=("o2_bank1", "median"),
        o2_p10=("o2_bank1", lambda s: s.quantile(0.10)),
        o2_p90=("o2_bank1", lambda s: s.quantile(0.90)),
        lean_fraction=("o2_bank1", lambda s: (s <= 0.35).mean()),
        rich_fraction=("o2_bank1", lambda s: (s >= 0.65).mean()),
        switches=("state_change", "sum"),
        median_afr=("afr", "median"),
        median_rpm=("rpm", "median"),
        median_map_psia=("map_psia", "median"),
    ).reset_index()
    cells["load_source"] = schema.load_source
    cells["load_units"] = schema.load_units
    if schema.load_units == "PSIA":
        cells["map_cell_psia"] = cells["map_cell_load"]
    cells["observed_s"] = cells["samples"] * typical_dt
    cells["switches_per_s"] = cells["switches"] / cells["observed_s"].replace(0, np.nan)
    cells["behavior"] = np.select(
        [
            (cells["samples"] >= 20) & (cells["rich_fraction"] >= 0.90),
            (cells["samples"] >= 20) & (cells["lean_fraction"] >= 0.90),
            (cells["samples"] >= 20) & (cells["switches"] >= 2),
        ],
        ["rich hold", "lean hold", "switching"], default="limited coverage",
    )

    # Find sustained one-sided periods.  These are contextual events, not a
    # sensor-failure verdict: open loop, decel cut, boost enrichment, and cold
    # start can all legitimately produce a hold.
    valid["state_group"] = (
        valid["o2_state"].ne(valid["o2_state"].shift())
        | sample_gaps.gt(split_gap_s)
    ).cumsum()
    events = []
    for _, event in valid.dropna(subset=["o2_state"]).groupby("state_group"):
        event_duration = float(event["elapsed_s"].iloc[-1] - event["elapsed_s"].iloc[0])
        if event_duration < min_hold_s:
            continue
        state = int(event["o2_state"].iloc[0])
        events.append({
            "start_time": event["time"].iloc[0] if "time" in event else np.nan,
            "end_time": event["time"].iloc[-1] if "time" in event else np.nan,
            "duration_s": round(event_duration, 2),
            "classification": "high-voltage rich hold" if state else "low-voltage lean hold",
            "samples": len(event),
            "median_o2_v": event["o2_bank1"].median(),
            "median_afr": event["afr"].median(),
            "median_rpm": event["rpm"].median(),
            "median_map_psia": event["map_psia"].median(),
            "median_throttle_pct": event["throttle"].median(),
        })
    event_frame = pd.DataFrame(events)
    lag, lag_correlation, lag_confidence = _estimate_o2_wideband_latency(d)

    bank2 = valid[valid["o2_bank2"].between(0.0, 1.2)][["o2_bank1", "o2_bank2"]].dropna()
    bank_correlation = (
        float(bank2.corr().iloc[0, 1])
        if len(bank2) >= 20 and bank2["o2_bank1"].std() > 0.01 and bank2["o2_bank2"].std() > 0.01
        else np.nan
    )
    summary = pd.DataFrame([{
        "valid_samples": len(valid),
        "duration_s": round(duration, 2),
        "median_o2_bank1_v": valid["o2_bank1"].median(),
        "low_fraction_pct": round(float((valid["o2_bank1"] <= 0.35).mean() * 100), 1),
        "high_fraction_pct": round(float((valid["o2_bank1"] >= 0.65).mean() * 100), 1),
        "switch_count": switch_count,
        "switching_hz": round(switch_count / duration, 3) if duration > 0 else np.nan,
        "hold_events": len(event_frame),
        "estimated_wideband_lag_s": lag,
        "latency_correlation": lag_correlation,
        "latency_confidence": lag_confidence,
        "bank2_valid_samples": len(bank2),
        "median_bank_delta_v": (bank2["o2_bank2"] - bank2["o2_bank1"]).median() if len(bank2) else np.nan,
        "bank_correlation": bank_correlation,
    }])
    return summary, cells.sort_values(["map_cell_load", "map_cell_rpm"]), event_frame


def low_rpm_events(fic, fused, threshold=700):
    d = fic.copy().sort_values("time")
    low = d["rpm"].lt(threshold)
    d["event_id"] = (low != low.shift(fill_value=False)).cumsum()
    rows = []
    for _, event in d[low].groupby("event_id"):
        duration = (event["time"].iloc[-1] - event["time"].iloc[0]).total_seconds()
        if duration < 0.20:
            continue
        start, end = event["time"].iloc[0], event["time"].iloc[-1]
        pre = d[(d["time"] >= start - pd.Timedelta(seconds=10)) & (d["time"] < start)]
        ecu = fused.iloc[(fused["time"] - start).abs().argsort()[:1]]
        maf_reduction = (1 - event["maf_out"] / event["maf_in"]) * 100
        min_rpm = event["rpm"].min()
        median_afr = event["afr"].median()
        pre_max_rpm = pre["rpm"].max()
        if min_rpm < 100 and (pd.isna(pre_max_rpm) or pre_max_rpm < 400):
            classification = "engine_off_at_log_start"
        elif min_rpm < 100:
            classification = "engine_stop_or_stall"
        elif duration >= 2 and median_afr < 11:
            classification = "sustained_rich_chug"
        elif duration >= 2 and median_afr > 16.5:
            classification = "sustained_lean_or_fuel_cut"
        else:
            classification = "brief_rpm_dip"
        rows.append({
            "start_time": start,
            "end_time": end,
            "duration_s": round(duration, 2),
            "classification": classification,
            "min_rpm": min_rpm,
            "median_rpm": event["rpm"].median(),
            "median_map_psia": event["map_psia"].median(),
            "median_afr": median_afr,
            "min_afr": event["afr"].min(),
            "median_fic_fuel_trim": event["fic_fuel_trim"].median(),
            "median_maf_reduction_percent": maf_reduction.median(),
            "pre_10s_max_rpm": pre_max_rpm,
            "pre_10s_max_map_psia": pre["map_psia"].max(),
            "ecu_speed_mps": ecu["speed_mps"].iloc[0] if not ecu.empty else np.nan,
            "ecu_ltft": ecu["ltft"].iloc[0] if not ecu.empty else np.nan,
            "ecu_stft": ecu["stft"].iloc[0] if not ecu.empty else np.nan,
        })
    return pd.DataFrame(rows)


def write_report(path, fic, torque, offset, score, closed, boost, boost_event_rows,
                 events, o2_summary, o2_cells, o2_event_rows, ignition_cells,
                 ignition_summary, ignition_event_rows, config, atm_psia, target_afr):
    """Write a self-contained teaching report, not merely a run summary."""
    duration = (
        float(fic["elapsed_s"].max() - fic["elapsed_s"].min())
        if len(fic) and "elapsed_s" in fic else np.nan
    )
    o2 = o2_summary.iloc[0] if not o2_summary.empty else {}
    ignition = ignition_summary.iloc[0] if not ignition_summary.empty else {}
    target_text = (
        f"{target_afr:.2f}" if target_afr is not None else "not supplied"
    )
    torque_channels = torque_channel_inventory(torque)
    torque_channel_lines = (
        [
            f"- **{item['label']}** (`{item['column']}`): "
            f"{item['samples']:,} samples; "
            f"{item['minimum']:.3g} / {item['median']:.3g} / "
            f"{item['maximum']:.3g} {item['unit']} (minimum / median / maximum)"
            for item in torque_channels
        ]
        if torque_channels else
        ["- No supported optional Torque PIDs contained numeric samples."]
    )
    lines = [
        "# FIC6/Torque analysis report",
        "",
        "This report is designed to be read as a lesson and an audit trail. It "
        "explains what each result means, how it was calculated, what it cannot "
        "prove, and which detailed CSV contains the underlying rows.",
        "",
        "## Session at a glance",
        "",
        f"- FIC6 samples: **{len(fic):,}**",
        f"- Torque native samples: **{len(torque):,}**",
        f"- Approximate FIC6 duration: **{duration:.1f} s**"
        if np.isfinite(duration) else "- Approximate FIC6 duration: unavailable",
        "- Engine Load interpretation: **absolute manifold pressure in PSIA**",
        f"- Atmospheric reference: **{atm_psia:.2f} PSIA**",
        f"- RPM-derived FIC6 time offset: **{offset:+.2f} s**",
        f"- Alignment score (lower is better): {score:.1f} RPM",
        f"- Calibration configuration: **{config.name}**",
        f"- User-supplied boost AFR target: **{target_text}**",
        "",
        "## Torque channels captured",
        "",
        "Supported PIDs remain at Torque's native update rate. A listed channel "
        "is available for synchronized charts and detailed outputs; it is not "
        "automatically proof of sensor accuracy or a safe operating condition.",
        "",
        *torque_channel_lines,
        "",
        "Knock retard in degrees, platform-specific knock-feedback counts, and "
        "knock-sensor voltage remain separate. Their numbers are not "
        "interchangeable, and raw feedback direction/scaling must be confirmed "
        "for the vehicle before interpreting magnitude.",
        "",
        "## How to read this report",
        "",
        "1. Start with alignment and measurement quality. A precise-looking AFR "
        "or trim value is not useful if it was assigned to the wrong moment.",
        "2. Read the median for typical behavior and P10/P90 for recurring tails. "
        "Then open the Drive Chart to determine *when* a tail occurred.",
        "3. Separate steady-state cells from transients such as tip-in, lift, "
        "shifts, boost rise, idle catch, and fuel cut.",
        "4. Treat generated deltas as bounded arithmetic for observed cells. "
        "They are not a complete tune and never replace unobserved cells.",
        "5. Save the calibration snapshot with the logs. A statistic has no map "
        "meaning if its load source or row/column breakpoints are wrong.",
        "",
        "## Essential statistics: median, P10, and P90",
        "",
        "**Median** is the 50th percentile. Half of the ordered valid samples are "
        "at or below it and half are at or above it. It represents the middle "
        "observation and is less sensitive to isolated spikes than an arithmetic mean.",
        "",
        "**P10** is the 10th percentile. About 10% of samples are at or below it "
        "and about 90% are at or above it. **P90** is the 90th percentile: about "
        "90% are at or below it and about 10% are above it. The implementation "
        "uses an interpolated sample quantile, so the displayed value can fall "
        "between two recorded rows.",
        "",
        "For **AFR**, smaller numbers are richer and larger numbers are leaner. "
        "Therefore AFR P10 is the recurring **rich-side tail**, while AFR P90 is "
        "the recurring **lean-side tail**. If a region reports median 11.8, P10 "
        "11.2, and P90 12.7, its typical observation was 11.8, its rich shoulder "
        "was about 11.2, and its lean shoulder was about 12.7. P90 does **not** "
        "mean a 90% chance of AFR 12.7, a target AFR, or the maximum AFR.",
        "",
        "P10/P90 deliberately suppress the influence of the most extreme 10% on "
        "each side. They are more robust than minimum/maximum, but they can still "
        "mix different states. A post-lift lean row, warm-up value, misfire, "
        "sensor error, or alignment error must be interpreted on the time chart.",
        "",
        "Percentile direction is variable-specific. For a conventional positive-"
        "advance timing channel, timing P10 is the lower/more-retarded tail and "
        "P90 the higher/more-advanced tail. For fuel trim, P10 is the more-negative "
        "fuel-removing tail. 'P10 means rich' applies only to an AFR scale where "
        "lower values mean richer.",
        "",
        "## Log alignment and sampling",
        "",
        "The FIC6 and Torque recordings have independent clocks. The analyzer "
        "shifts the FIC6 elapsed-time trace until shared RPM shapes agree. The "
        "reported score is a robust typical RPM disagreement after that shift; "
        "lower is better. It is not a probability or a safety score.",
        "",
        "Torque PIDs are analyzed at their native rows. A file written every "
        "0.1 second can contain cached PIDs that update more slowly, and repeated "
        "values do not become new measurements through interpolation. FIC6 high-"
        "rate channels retain transition detail, while ECU trims retain their "
        "native, usually lower, update rate.",
        "",
        "A sample count is the number of valid logger rows, not the number of "
        "independent combustion cycles. Row-weighted percentiles can give extra "
        "influence to a state recorded at a higher rate. Use duration, coverage, "
        "dispersion, and the continuous trace with the count.",
        "",
        "## Closed-loop fuel trims and MAF evidence",
        "",
        f"Qualified closed-loop candidate cells: **{len(closed):,}**.",
        "",
        "STFT is the ECU's relatively immediate oxygen-feedback correction. LTFT "
        "is learned correction stored for operating regions. On the usual OBD "
        "sign convention, positive trim means the ECU is adding commanded fuel "
        "and negative trim means it is removing commanded fuel. The Studio uses "
        "median STFT + LTFT as a practical combined snapshot; OEM learning logic "
        "and PID scaling still vary.",
        "",
        "Rows are filtered for plausible warm, low-to-moderate-load, steady "
        "operation because no confirmed closed-loop status PID is available. "
        "Rapid RPM, load, and throttle changes are excluded. This creates "
        "closed-loop *candidates*, not proof of the ECU's state.",
        "",
        "A systematic MAF under-report can produce positive trim; over-report can "
        "produce negative trim. That interpretation assumes injectors, fuel "
        "pressure, purge, leaks, PCV flow, O2 feedback, and the fuel map are not "
        "the true cause. Changing MAF also changes ECU-perceived load and may "
        "affect timing and other strategies.",
        "",
        "The suggested MAF delta intentionally applies only 35% of median total "
        "trim and is capped at ±3 percentage points. Low-confidence cells receive "
        "no automated delta. This damping is meant to expose direction safely and "
        "support a same-cell retest, not force trims to zero in one revision.",
        "",
        "Detailed evidence: `closed_loop_trim_cells.csv`, "
        "`torque_native_with_fic_context.csv`, and "
        "`maf_measured_cell_deltas.tsv`.",
        "",
        "## Boost AFR and fuel-map evidence",
        "",
        f"Boost is defined here as MAP above **{atm_psia:.2f} PSIA**. Observed "
        f"boost AFR cells: **{len(boost):,}**. Continuous boost events longer "
        f"than 0.30 s: **{len(boost_event_rows):,}**.",
        "",
        "The cell table groups FIC6 samples by the configured fuel-MAP load and "
        "RPM breakpoints. It reports sample count, median AFR, AFR P10, and AFR "
        "P90. Median describes the center; P90 screens the recurring lean side; "
        "P10 screens the recurring rich side. None is a commanded target.",
        "",
        "The event table preserves each continuous boosted interval. A high P90 "
        "must be located in time: tip-in, stable loaded operation, shift, lift, "
        "and fuel cut have different meanings. Exhaust transport and wideband "
        "controller delay can cause AFR observed after lift to describe combustion "
        "that occurred earlier.",
    ]
    if target_afr is not None:
        lines += [
            "",
            f"Fuel deltas use the user-supplied target AFR of **{target_afr:.2f}** "
            "and require at least 30 FIC6 samples. The arithmetic compares median "
            "measured AFR with that target. The software does not choose, validate, "
            "or certify the target, and the proposed percentage is not proof that "
            "the injector or fuel system can deliver it.",
        ]
    else:
        lines += [
            "",
            "No target AFR was supplied. Boost AFR is characterized without "
            "generating fuel-map deltas.",
        ]
    lines += [
        "",
        "Detailed evidence: `boost_afr_cells.csv`, `boost_events.csv`, "
        "`fuel_measured_cell_deltas.tsv`, and the Drive Chart.",
        "",
        "## O2 and wideband signal analysis",
        "",
        f"Valid running O2 samples: **{int(o2.get('valid_samples', 0)):,}**. "
        f"O2 map cells observed: **{len(o2_cells):,}**. Sustained one-sided "
        f"holds: **{len(o2_event_rows):,}**.",
        (
            f"Estimated wideband delay behind upstream O2: "
            f"**{o2.get('estimated_wideband_lag_s'):.2f} s** "
            f"(correlation {o2.get('latency_correlation'):.2f}, "
            f"{o2.get('latency_confidence')} confidence)."
            if pd.notna(o2.get("estimated_wideband_lag_s", np.nan))
            else "Wideband/O2 delay could not be estimated reliably from this session."
        ),
        "",
        "A conventional narrowband O2 sensor has a steep response near "
        "stoichiometry. It is useful for rich/lean direction near lambda 1, not "
        "for assigning a precise AFR far from stoichiometry. Normal closed-loop "
        "control often switches across the threshold rather than holding one voltage.",
        "",
        "A wideband system uses a sensor plus controller. Its logged AFR depends "
        "on controller scaling, analog transfer curve, fuel display basis, wiring "
        "and grounds. Both sensors observe exhaust after combustion; misfire or an "
        "exhaust leak can add oxygen and look lean without simple fuel shortage.",
        "",
        "The delay estimate cross-correlates rapid upstream-O2 and wideband-rich "
        "patterns. It combines gas transport, sensor response, controller "
        "filtering, logger timing, and sensor position. Low correlation means the "
        "session did not contain enough comparable transitions; the analyzer does "
        "not force a delay.",
        "",
        "A sustained rich or lean O2 hold is a cataloged event, not a fault code. "
        "Cold start, open loop, boost enrichment, decel fuel cut, wiring, exhaust "
        "leaks, or F/IC O2 mode can all produce one-sided behavior. Interpret its "
        "RPM, load, throttle, AFR, and temperature context.",
        "",
        "Detailed evidence: `o2_summary.csv`, `o2_cells.csv`, and `o2_events.csv`.",
        "",
        "## Ignition timing and retard analysis",
        "",
        f"Observed ignition cells: **{len(ignition_cells):,}**. Boost ignition "
        f"events: **{len(ignition_event_rows):,}**.",
        (
            f"Configured ignition-map coverage: "
            f"**{float(ignition.get('coverage_pct', 0)):.1f}%**."
            if len(ignition) else "Ignition-map coverage was unavailable."
        ),
        "",
        "**Timing vocabulary.** TDC is top dead center. BTDC means before TDC; "
        "ATDC means after it. Advancing commands the spark earlier, while "
        "retarding commands it later. A spark is normally initiated before the "
        "desired pressure peak because ignition delay and flame travel take time.",
        "",
        "**Why timing changes torque.** Spark timing influences combustion "
        "phasing and cylinder pressure. Too little advance can reduce torque and "
        "raise exhaust temperature. Too much can create negative work, knock, "
        "excessive pressure, or damage. RPM alone does not determine timing: "
        "load, lambda, charge temperature, chamber motion, compression, octane, "
        "deposits, and residual gas matter.",
        "",
        "**MBT and knock limit.** MBT is the minimum spark advance that produces "
        "best torque under a particular controlled condition. If knock occurs "
        "before MBT, the engine is knock-limited. A durable calibration needs "
        "margin for hotter air, poorer fuel, sensor variation, deposits, "
        "cylinder variation, and transients.",
        "",
        "**What the channels mean.** ECU timing is an OBD-reported controller "
        "value, not direct spark-at-plug or in-cylinder pressure. The F/IC "
        "ignition table is retard-only: zero preserves the intercepted reference "
        "and negative values retard it. Making a cell less negative removes "
        "retard and therefore increases estimated effective timing.",
        "",
        "The Studio's estimated effective timing is:",
        "",
        "`ECU-reported timing + signed F/IC ignition trim`",
        "",
        "Example: 18 degrees plus -4 degrees of logged F/IC trim estimates "
        "14 degrees. This estimate depends on channel conventions and logging "
        "position. It is not a direct measurement and cannot establish MBT or "
        "knock margin.",
        "",
        "For positive-advance timing values, timing P10 is the recurring lower/"
        "more-retarded tail and P90 the higher/more-advanced tail. A wide spread "
        "can represent transitions, ECU torque control, cell interpolation, slew "
        "rate, knock response, or mixed states. Missing knock-retard data is not "
        "evidence that knock did not occur.",
        "",
        "The ignition tools verify coverage, applied retard, and expected-versus-"
        "logged behavior. They intentionally do not optimize timing, recommend "
        "advance, calculate MBT, or automatically remove retard.",
        "",
        "Detailed evidence: `ignition_summary.csv`, `ignition_cells.csv`, "
        "`ignition_events.csv`, and `calibration_snapshot.json`.",
        "",
        "## Low-RPM and idle events",
        "",
        f"Events longer than 0.20 s below 700 RPM: **{len(events):,}**.",
        "",
        "Low RPM is a state, not a diagnosis. Review coolant temperature, "
        "throttle and idle-air control, MAP, AFR, O2, voltage, PCV routing, "
        "injector pulse behavior, and whether the engine was intentionally shut "
        "off. A rich chug can leave oxygen through misfire and later appear lean. "
        "A delayed wideband can also display earlier combustion after RPM has "
        "already fallen.",
        "",
        "Detailed evidence: `low_rpm_events.csv` and the cropped Drive Chart.",
        "",
        "## Map axes, interpolation, and exported deltas",
        "",
        "Each F/IC table contains 17 load rows and 21 RPM columns, but every table "
        "owns its breakpoint values and load source. A fuel table and ignition "
        "table can have identical dimensions while referring to different cells. "
        "The `calibration_snapshot.json` records the interpretation used here.",
        "",
        "A logged value between breakpoints can be influenced by interpolation "
        "between adjacent cells. Extending a correction beyond observed RPM or "
        "load is extrapolation and has greater uncertainty. Exported delta files "
        "remain sparse: blank or absent cells mean unobserved, never zero.",
        "",
        "Apply deltas to the complete current map in Map Workshop, inspect the "
        "result for cliffs, save a named revision, and retest the same region. "
        "Do not paste a sparse export as a replacement map.",
        "",
        "## Important limitations and stop conditions",
        "",
        "- Closed-loop status and commanded lambda may be absent, so filtered "
        "closed-loop candidates are not confirmed ECU state.",
        "- Torque trims are not interpolated into artificial high-rate samples; "
        "each native observation is counted once.",
        "- Fuel trim reflects hardware, ECU logic, MAF manipulation, F/IC fuel "
        "changes, O2 feedback, pressure, leaks, purge, and temperature together.",
        "- Wideband AFR measures residual oxygen through a calibrated chain; it "
        "does not directly measure injected fuel mass.",
        "- The user-supplied AFR target is not a safety certification.",
        "- No log can prove adequate fuel pressure, injector headroom, mechanical "
        "condition, or knock margin unless suitable measured channels and test "
        "methods are present.",
        "- Stop increasing load when AFR/lambda, fuel pressure, knock behavior, "
        "temperature, sensor validity, alignment, or vehicle control is uncertain.",
        "",
        "## Recommended evidence workflow",
        "",
        "1. Preserve raw logs and the exact active F/IC calibration.",
        "2. Verify axes, load sources, sensor curves, atmospheric reference, and "
        "alignment before interpreting cells.",
        "3. Use a cropped chart to classify each anomaly as steady, tip-in, "
        "loaded sweep, shift, lift, fuel cut, idle catch, or shutdown.",
        "4. Change one functional layer at a time: MAF, fuel, O2, or ignition.",
        "5. Make bounded changes only in supported cells and keep an immediate "
        "rollback calibration.",
        "6. Re-log the same cells under comparable temperature and fuel conditions.",
        "7. Compare median, P10/P90 spread, event timing, trim response, and "
        "mechanical measurements—not only how the drive felt.",
        "",
        "## Output-file guide",
        "",
        "- `fused_native_rate.csv`: synchronized high-rate drive data and derived context.",
        "- `torque_native_with_fic_context.csv`: each native ECU row with nearest F/IC context.",
        "- `closed_loop_trim_cells.csv`: stable trim cells and confidence.",
        "- `boost_afr_cells.csv`: boosted cell distribution, including AFR median/P10/P90.",
        "- `boost_events.csv`: continuous boosted intervals for transient review.",
        "- `o2_summary.csv`, `o2_cells.csv`, `o2_events.csv`: switching, delay, cells, and holds.",
        "- `ignition_summary.csv`, `ignition_cells.csv`, `ignition_events.csv`: retard and timing evidence.",
        "- `low_rpm_events.csv`: classified low-RPM intervals.",
        "- `calibration_snapshot.json`: exact axes, setup interpretation, and pasted maps.",
        "- `recommendations.md`: plain-language prioritized interpretation.",
        "- `*_measured_cell_deltas.tsv`: sparse, bounded changes for observed cells only.",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def run(fic_path, torque_path, output_dir, atm_psia=14.7, target_afr=None,
        torque_start=None, torque_end=None, calibration_config=None):
    fic_path, torque_path = Path(fic_path), Path(torque_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if calibration_config is None:
        config = default_config()
    elif isinstance(calibration_config, CalibrationConfig):
        config = calibration_config
    else:
        config = CalibrationConfig.from_dict(calibration_config)
    aliases = config.channel_aliases
    fic = canonical_fic(fic_path, aliases)
    torque = canonical_torque(torque_path, aliases)
    if torque_start:
        torque = torque[torque["time"] >= pd.Timestamp(torque_start)]
    if torque_end:
        torque = torque[torque["time"] <= pd.Timestamp(torque_end)]
    if len(torque) < 20:
        raise ValueError("Selected Torque time window has fewer than 20 valid samples.")
    fic, offset, score = align_fic_to_torque(fic, torque)
    fused = merge_native(fic, torque)
    native = torque_native_view(fic, torque)
    closed, native_tagged = closed_loop_analysis(native, atm_psia, config.schemas["maf"])
    boost = boost_analysis(fic, atm_psia, target_afr, config.schemas["fuel_map"])
    boost_event_rows = boost_events(fic, atm_psia)
    events = low_rpm_events(fic, fused)
    o2_summary, o2_cells, o2_event_rows = o2_analysis(fic, schema=config.schemas["o2"])
    ignition_cells, ignition_summary = ignition_cell_analysis(
        native, config.schemas["ignition"], config.maps.get("ignition")
    )
    ignition_event_rows = ignition_events(fused, atm_psia)

    fused.to_csv(output_dir / "fused_native_rate.csv", index=False)
    native_tagged.to_csv(output_dir / "torque_native_with_fic_context.csv", index=False)
    closed.to_csv(output_dir / "closed_loop_trim_cells.csv", index=False)
    boost.to_csv(output_dir / "boost_afr_cells.csv", index=False)
    boost_event_rows.to_csv(output_dir / "boost_events.csv", index=False)
    events.to_csv(output_dir / "low_rpm_events.csv", index=False)
    o2_summary.to_csv(output_dir / "o2_summary.csv", index=False)
    o2_cells.to_csv(output_dir / "o2_cells.csv", index=False)
    o2_event_rows.to_csv(output_dir / "o2_events.csv", index=False)
    ignition_cells.to_csv(output_dir / "ignition_cells.csv", index=False)
    ignition_summary.to_csv(output_dir / "ignition_summary.csv", index=False)
    ignition_event_rows.to_csv(output_dir / "ignition_events.csv", index=False)
    (output_dir / "calibration_snapshot.json").write_text(
        json.dumps(config.to_dict(), indent=2), encoding="utf-8"
    )
    write_report(output_dir / "analysis_report.md", fic, torque, offset, score,
                 closed, boost, boost_event_rows, events, o2_summary, o2_cells,
                 o2_event_rows, ignition_cells, ignition_summary,
                 ignition_event_rows, config, atm_psia, target_afr)
    # Local import keeps the analysis engine usable on its own while ensuring
    # GUI and CLI users receive the same v4 interpretation files.
    from recommendations import write_recommendation_outputs
    write_recommendation_outputs(output_dir, target_afr)
    return output_dir


def main():
    p = argparse.ArgumentParser(description="FIC6 Log Studio 4 PSIA-aware analysis engine")
    p.add_argument("--version", action="version", version=f"FIC6 Log Studio {VERSION}")
    p.add_argument("fic6_txt")
    p.add_argument("torque_csv")
    p.add_argument("--output-dir", default="fic6_analysis_v4")
    p.add_argument("--atm-psia", type=float, default=14.7)
    p.add_argument("--boost-target-afr", type=float)
    p.add_argument("--torque-start", help="Optional inclusive Torque Device Time, e.g. 2026-07-29T16:11:26")
    p.add_argument("--torque-end", help="Optional inclusive Torque Device Time, e.g. 2026-07-29T16:22:39")
    p.add_argument("--config-json", help="Optional exported calibration configuration JSON")
    args = p.parse_args()
    calibration_config = None
    if args.config_json:
        calibration_config = json.loads(Path(args.config_json).read_text(encoding="utf-8"))
    result = run(args.fic6_txt, args.torque_csv, args.output_dir,
                 args.atm_psia, args.boost_target_afr,
                 args.torque_start, args.torque_end, calibration_config)
    print(f"Analysis written to {result.resolve()}")


if __name__ == "__main__":
    main()
