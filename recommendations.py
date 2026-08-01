"""Evidence-ranked, plain-language interpretation of analyzer outputs."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
import pandas as pd


@dataclass
class Recommendation:
    category: str
    confidence: str
    priority: str
    title: str
    evidence: str
    action: str


def _read(path: Path, name: str) -> pd.DataFrame:
    target = path / name
    try:
        return pd.read_csv(target)
    except (OSError, pd.errors.EmptyDataError):
        return pd.DataFrame()


def _alignment_score(report: str) -> float | None:
    marker = "Alignment score (lower is better):"
    for line in report.splitlines():
        if marker in line:
            try:
                return float(line.split(marker, 1)[1].strip().split()[0])
            except (ValueError, IndexError):
                return None
    return None


def analyze_outputs(output_dir: str | Path, target_afr: float | None = None) -> tuple[dict, list[Recommendation]]:
    output = Path(output_dir)
    closed = _read(output, "closed_loop_trim_cells.csv")
    boost = _read(output, "boost_afr_cells.csv")
    boost_events = _read(output, "boost_events.csv")
    low = _read(output, "low_rpm_events.csv")
    o2_summary = _read(output, "o2_summary.csv")
    o2_cells = _read(output, "o2_cells.csv")
    o2_events = _read(output, "o2_events.csv")
    ignition_cells = _read(output, "ignition_cells.csv")
    ignition_summary = _read(output, "ignition_summary.csv")
    ignition_events = _read(output, "ignition_events.csv")
    fused = _read(output, "fused_native_rate.csv")
    try:
        report = (output / "analysis_report.md").read_text(encoding="utf-8")
    except OSError:
        report = ""
    score = _alignment_score(report)

    metrics = {
        "duration_s": 0.0,
        "alignment_score_rpm": score,
        "closed_loop_cells": len(closed),
        "high_confidence_cells": 0,
        "boost_cells": len(boost),
        "boost_events": len(boost_events),
        "low_rpm_events": len(low),
        "peak_boost_psig": None,
        "median_boost_afr": None,
        "o2_cells": len(o2_cells),
        "o2_hold_events": len(o2_events),
        "o2_switching_hz": None,
        "o2_wideband_lag_s": None,
        "o2_latency_confidence": None,
        "ignition_cells": len(ignition_cells),
        "ignition_events": len(ignition_events),
        "ignition_coverage_pct": None,
        "maximum_logged_retard_deg": None,
        "knock_samples": 0,
        "knock_feedback_samples": 0,
        "iat_samples": 0,
    }
    if not fused.empty and "elapsed_s" in fused:
        metrics["duration_s"] = float(fused["elapsed_s"].max() - fused["elapsed_s"].min())
    if not closed.empty and "confidence" in closed:
        metrics["high_confidence_cells"] = int((closed["confidence"] == "high").sum())
    if not boost_events.empty:
        metrics["peak_boost_psig"] = float(boost_events["peak_boost_psig"].max())
        metrics["median_boost_afr"] = float(boost_events["median_afr"].median())
    if not o2_summary.empty:
        summary = o2_summary.iloc[0]
        metrics["o2_switching_hz"] = float(summary["switching_hz"]) if pd.notna(summary.get("switching_hz")) else None
        metrics["o2_wideband_lag_s"] = (
            float(summary["estimated_wideband_lag_s"])
            if pd.notna(summary.get("estimated_wideband_lag_s")) else None
        )
        metrics["o2_latency_confidence"] = summary.get("latency_confidence")
    if not ignition_summary.empty:
        summary = ignition_summary.iloc[0]
        metrics["ignition_coverage_pct"] = float(summary.get("coverage_pct", 0))
        metrics["maximum_logged_retard_deg"] = (
            float(summary["maximum_logged_retard_deg"])
            if pd.notna(summary.get("maximum_logged_retard_deg")) else None
        )
        metrics["knock_samples"] = int(summary.get("knock_samples", 0))
        metrics["knock_feedback_samples"] = int(
            summary.get("knock_feedback_samples", 0)
        )
        metrics["iat_samples"] = int(summary.get("iat_samples", 0))

    recommendations: list[Recommendation] = []
    if score is None:
        recommendations.append(Recommendation(
            "data", "low", "review", "Alignment quality could not be read",
            "The report did not expose an RPM alignment score.",
            "Inspect timestamps and RPM traces before using trim recommendations.",
        ))
    elif score <= 60:
        recommendations.append(Recommendation(
            "data", "high", "info", "The two logs align well",
            f"Typical RPM disagreement scored {score:.0f} RPM.",
            "Cell-level comparisons are suitable for this session.",
        ))
    elif score <= 120:
        recommendations.append(Recommendation(
            "data", "medium", "review", "Log alignment is usable but imperfect",
            f"Typical RPM disagreement scored {score:.0f} RPM.",
            "Prefer broad trends; verify individual cells in another drive.",
        ))
    else:
        recommendations.append(Recommendation(
            "data", "high", "stop", "Do not tune from this pairing yet",
            f"RPM alignment disagreement scored {score:.0f} RPM.",
            "Select a better Torque time window or the matching Torque file.",
        ))

    eligible = pd.DataFrame()
    if not closed.empty:
        eligible = closed[
            closed["confidence"].isin(["high", "medium"])
            & closed["suggested_maf_delta_points"].notna()
            & closed["suggested_maf_delta_points"].abs().ge(0.5)
        ].copy()
    if not eligible.empty:
        lean = eligible[eligible["median_total_trim"] > 0]
        rich = eligible[eligible["median_total_trim"] < 0]
        parts = []
        if len(lean):
            parts.append(f"{len(lean)} lean-trending")
        if len(rich):
            parts.append(f"{len(rich)} rich-trending")
        recommendations.append(Recommendation(
            "maf", "medium" if (eligible["confidence"] == "medium").any() else "high",
            "change", "Closed-loop MAF cells have repeatable correction",
            f"{' and '.join(parts)} cells passed stability and sample-count filters.",
            "Use the exported MAF delta table as a first-pass change, then log the same cells again.",
        ))
    elif len(closed):
        recommendations.append(Recommendation(
            "maf", "medium", "hold", "No closed-loop MAF change is justified",
            f"{len(closed)} cells were observed, but none passed both magnitude and confidence thresholds.",
            "Collect steadier repeated holds before changing the MAF map.",
        ))

    if target_afr and not boost.empty and "suggested_fuel_delta_percent" in boost:
        eligible_boost = boost[boost["suggested_fuel_delta_percent"].notna()].copy()
        if not eligible_boost.empty:
            leanest = float(eligible_boost["median_afr"].max())
            largest = float(eligible_boost["suggested_fuel_delta_percent"].abs().max())
            recommendations.append(Recommendation(
                "fuel", "medium", "change", "Measured boost cells support a fuel-map revision",
                f"{len(eligible_boost)} cells met the 30-sample threshold; leanest median AFR was {leanest:.2f}.",
                f"Apply only the measured-cell deltas (largest magnitude {largest:.1f}%), smooth neighboring cells, and re-log.",
            ))
    elif len(boost):
        recommendations.append(Recommendation(
            "fuel", "medium", "review", "Boost was recorded without an actionable target",
            f"{len(boost)} boost cells were observed.",
            "Enter the vehicle's established boost AFR target to calculate measured-cell fuel deltas.",
        ))

    event_low = low[~low.get("classification", pd.Series(dtype=str)).isin(["engine_off_at_log_start"])] if not low.empty else low
    rich_chug = event_low[event_low.get("classification", pd.Series(dtype=str)) == "sustained_rich_chug"] if not event_low.empty else event_low
    if not rich_chug.empty:
        worst = rich_chug.sort_values("median_afr").iloc[0]
        recommendations.append(Recommendation(
            "idle", "high", "review", "A sustained rich low-idle event was detected",
            f"{len(rich_chug)} event(s); richest median AFR {worst['median_afr']:.2f} for {worst['duration_s']:.1f} s.",
            "Inspect the corresponding low-RPM cells and airflow/PCV behavior. Do not treat an engine-off row as a stall.",
        ))

    if not boost_events.empty and target_afr:
        significant_events = boost_events[
            boost_events["peak_boost_psig"].ge(2.5)
            & boost_events["duration_s"].ge(0.75)
        ].copy()
        lean_margin = significant_events["afr_p90"] - target_afr
        if (lean_margin > 1.0).any():
            event = significant_events.loc[lean_margin.idxmax()]
            recommendations.append(Recommendation(
                "fuel", "high", "stop", "A boost event has a materially lean tail",
                f"Event AFR P90 (the recurring lean-side percentile) was "
                f"{event['afr_p90']:.2f} at up to {event['peak_boost_psig']:.1f} psig.",
                "Review that event before increasing load; use continuous-event data rather than a post-lift gauge glance.",
            ))

    if not o2_summary.empty:
        summary = o2_summary.iloc[0]
        valid_samples = int(summary.get("valid_samples", 0))
        lag = summary.get("estimated_wideband_lag_s", np.nan)
        lag_confidence = str(summary.get("latency_confidence", "insufficient"))
        if valid_samples < 20:
            recommendations.append(Recommendation(
                "o2", "high", "info", "This log has too little O2 data to characterize",
                f"Only {valid_samples} running samples were valid in the narrowband voltage range.",
                "Confirm O2 Bank 1 is selected in the F/IC logger and collect a warm drive.",
            ))
        elif pd.notna(lag) and lag_confidence in {"high", "medium"}:
            recommendations.append(Recommendation(
                "o2", lag_confidence, "info", "Upstream O2 and wideband timing was measured",
                f"The wideband-rich signal followed O2 Bank 1 by about {float(lag):.2f} s "
                f"(correlation {float(summary.get('latency_correlation', np.nan)):.2f}).",
                "Use this delay when comparing brief transitions. It includes exhaust transport, sensor/controller response, and logging latency.",
            ))
        if len(o2_events):
            longest = o2_events.sort_values("duration_s").iloc[-1]
            recommendations.append(Recommendation(
                "o2", "medium", "review", "Sustained one-sided O2 periods were cataloged",
                f"{len(o2_events)} hold(s); the longest was {longest['classification']} for {longest['duration_s']:.1f} s "
                f"near {longest['median_rpm']:.0f} RPM and {longest['median_map_psia']:.1f} PSIA.",
                "Review its throttle, AFR, load, and temperature context before calling it a fault or changing the O2 map.",
            ))

    if not ignition_summary.empty and int(ignition_summary.iloc[0].get("native_samples", 0)):
        summary = ignition_summary.iloc[0]
        coverage = float(summary.get("coverage_pct", 0))
        knock_samples = int(summary.get("knock_samples", 0))
        feedback_samples = int(summary.get("knock_feedback_samples", 0))
        recommendations.append(Recommendation(
            "ignition", "high", "info", "Ignition behavior was mapped without optimizing timing",
            f"{int(summary.get('observed_cells', 0))} cells were observed ({coverage:.1f}% coverage); "
            f"maximum logged F/IC retard was {abs(float(summary.get('maximum_logged_retard_deg', 0))):.1f}°.",
            "Use the ignition cell and event tables to verify applied retard. They do not establish safe advance or MBT.",
        ))
        if feedback_samples:
            feedback_min = summary.get("knock_feedback_min", np.nan)
            feedback_median = summary.get("knock_feedback_median", np.nan)
            feedback_max = summary.get("knock_feedback_max", np.nan)
            recommendations.append(Recommendation(
                "ignition", "medium", "info",
                "A platform-specific knock-feedback channel was retained",
                f"{feedback_samples} native samples were logged; minimum / median / "
                f"maximum were {float(feedback_min):.3g} / "
                f"{float(feedback_median):.3g} / {float(feedback_max):.3g} counts.",
                "Compare its synchronized shape with RPM, load, timing, AFR, and "
                "intake temperature. Confirm the PID's direction and scaling for "
                "this ECU before treating magnitude as knock severity.",
            ))
        if knock_samples == 0:
            missing_detail = (
                "Raw knock-feedback counts were present, but no calibrated "
                "knock-retard-in-degrees channel was logged."
                if feedback_samples else
                "No knock-retard-in-degrees or recognized knock-feedback "
                "channel was present in the aligned data."
            )
            recommendations.append(Recommendation(
                "ignition", "high", "stop", "Do not remove ignition retard from this log",
                missing_detail,
                "Retain the current retard until suitable knock monitoring, fuel pressure, temperature, and controlled-load testing are available.",
            ))
        tracking = summary.get("tracking_samples", 0)
        error = summary.get("median_abs_tracking_error_deg", np.nan)
        if pd.notna(error) and int(tracking) > 20 and float(error) > 0.75:
            recommendations.append(Recommendation(
                "ignition", "medium", "review", "Logged ignition trim differs from the pasted map",
                f"Median absolute expected-versus-logged retard difference was {float(error):.2f}° across {int(tracking)} samples.",
                "Verify the active calibration, axis breakpoints, interpolation, load source, and dual-calibration switch state.",
            ))

    priority_order = {"stop": 0, "change": 1, "review": 2, "hold": 3, "info": 4}
    recommendations.sort(key=lambda item: priority_order.get(item.priority, 9))
    return metrics, recommendations


def write_recommendation_outputs(output_dir: str | Path, target_afr: float | None = None) -> tuple[dict, list[Recommendation]]:
    output = Path(output_dir)
    metrics, recommendations = analyze_outputs(output, target_afr)
    pd.DataFrame([asdict(item) for item in recommendations]).to_csv(
        output / "recommendations.csv", index=False
    )
    lines = [
        "# Plain-language recommendations",
        "",
        "This document translates filtered session evidence into a review queue. "
        "It explains how to use each finding rather than presenting map numbers "
        "without context. Read `analysis_report.md` for the full methods, "
        "terminology, ignition primer, limitations, and output-file guide.",
        "",
        "## Before applying any change",
        "",
        "- A recommendation is bounded by the cells and events actually recorded. "
        "Blank or absent cells are unknown, not zero.",
        "- Preserve the complete active calibration and raw logs. Apply sparse "
        "deltas to that current map; never paste a sparse export as a replacement.",
        "- Confirm map-specific axes and load source. Identical 17×21 dimensions "
        "do not make fuel, MAF, ignition, and O2 cells interchangeable.",
        "- Classify evidence as steady-state or transient. Tip-in, a shift, lift, "
        "fuel cut, and wideband delay can move an AFR observation away from the "
        "combustion event that caused it.",
        "- Change one functional layer at a time and repeat comparable cells. "
        "Simultaneous MAF, fuel, O2, and ignition changes cannot be attributed cleanly.",
        "",
        "## Priority and confidence are different",
        "",
        "**Priority** tells you how to handle the finding:",
        "",
        "- **STOP** — understand or resolve it before increasing load.",
        "- **CHANGE** — measured cells support a bounded revision and same-cell retest.",
        "- **REVIEW** — inspect sequence, configuration, or hardware context first.",
        "- **HOLD** — current data does not justify a map change.",
        "- **INFO** — useful characterization with no automatic map action.",
        "",
        "**Confidence** describes repeatability and coverage of the logged "
        "calculation. It is not mechanical confidence. A high-confidence lean "
        "boost result can be a high-confidence reason to stop. The Studio cannot "
        "infer unlogged pressure, injector health, true knock margin, sensor "
        "calibration, or safe vehicle control.",
        "",
        "## AFR percentile quick reference",
        "",
        "AFR P10 is the 10th percentile and represents the recurring rich-side "
        "tail because lower AFR values are richer. AFR P90 is the 90th percentile "
        "and represents the recurring lean-side tail because higher values are "
        "leaner. They are not minimum/maximum, probability forecasts, or targets. "
        "Locate a tail on the Drive Chart before it justifies a cell change.",
        "",
        "## Session findings",
        "",
    ]
    for index, item in enumerate(recommendations, start=1):
        lines += [
            f"### {index}. {item.title}",
            "",
            f"**{item.priority.upper()} · {item.confidence} confidence · {item.category}**",
            "",
            "**Evidence observed**",
            "",
            item.evidence,
            "",
            "**Bounded next action**",
            "",
            item.action,
            "",
            "**How to verify it**",
            "",
            "Open the synchronized Drive Chart, crop to the relevant event, and "
            "confirm the state and neighboring signals. Save the map as a named "
            "revision, repeat the same region, and compare center, spread, and "
            "event timing rather than one gauge glance.",
            "",
        ]
    lines += [
        "## Reading the map exports",
        "",
        "`maf_measured_cell_deltas.tsv` contains damped closed-loop MAF deltas "
        "for qualifying cells. `fuel_measured_cell_deltas.tsv` contains fuel "
        "deltas only when a target AFR was supplied and the minimum boosted "
        "sample count was met. Both are sparse evidence tables.",
        "",
        "A delta is a change to the current cell, not necessarily the final cell "
        "value. Percentage points and relative percent differ: moving from +8% "
        "to +12% is +4 percentage points. Review the completed map for cliffs and "
        "preserve unobserved cells.",
        "",
        "## Ignition interpretation boundary",
        "",
        "F/IC ignition cells are retard-only. Zero preserves the intercepted "
        "reference; negative values retard it. Making a negative cell less "
        "negative removes retard and increases estimated effective timing. The "
        "Studio verifies logged retard and coverage but does not establish MBT, "
        "recommend advance, or prove knock-free operation. In the offline library "
        "search for `ignition timing`, `BTDC`, `MBT`, `knock limit`, and `timing P10`.",
        "",
        "## Final validation",
        "",
        "Do not increase load when AFR/lambda validity, fuel pressure, injector "
        "headroom, knock behavior, temperature, alignment, or mechanical condition "
        "is uncertain. A smooth drive is useful context, not proof that a map is "
        "safe outside the region observed.",
    ]
    (output / "recommendations.md").write_text("\n".join(lines), encoding="utf-8")
    _write_map_exports(output)
    return metrics, recommendations


def _write_map_exports(output: Path) -> None:
    closed = _read(output, "closed_loop_trim_cells.csv")
    if not closed.empty:
        columns = [
            "map_cell_load", "map_cell_psia", "map_cell_rpm", "load_source", "load_units",
            "suggested_maf_delta_points",
            "confidence", "native_samples", "median_total_trim",
        ]
        closed.loc[:, [c for c in columns if c in closed]].to_csv(
            output / "maf_measured_cell_deltas.tsv", sep="\t", index=False
        )
    boost = _read(output, "boost_afr_cells.csv")
    if not boost.empty:
        columns = [
            "map_cell_load", "map_cell_psia", "map_cell_rpm", "load_source", "load_units",
            "suggested_fuel_delta_percent",
            "fic_samples", "median_afr", "afr_p10", "afr_p90",
        ]
        boost.loc[:, [c for c in columns if c in boost]].to_csv(
            output / "fuel_measured_cell_deltas.tsv", sep="\t", index=False
        )
