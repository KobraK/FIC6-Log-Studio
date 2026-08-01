# FIC6 Log Studio 4.4.0

Version 4.4 adds calibration-aware setup, independent F/IC map definitions,
and a conservative ignition-review workflow.

## Highlights

- New Setup Helper for map definitions, fuel/ignition/MAF/O2/analog settings,
  logger conditions, switched output, auxiliary-gauge curves, and exact log
  channel aliases
- Independent 17-load × 21-RPM breakpoints for every F/IC map
- Full 18×22 F/IC table import with automatic header capture, plus values-only
  import in either orientation
- Portable calibration JSON profiles, custom profile duplication, readiness
  reports, and settings/map comparison
- PSIA ↔ kPa absolute conversion and ten-point auxiliary-gauge interpolation
- Per-map snapshots and rollback in the Map Workshop
- Native-rate ignition cell and boost-event analysis with sample-count coverage
  heatmap
- Retard-only ignition validation: positive cells are rejected
- Optional pressure-based ignition scaffold that can preserve or add retard but
  mathematically cannot remove existing retard
- Eight new searchable learning articles covering setup, breakpoints, routing,
  auxiliary curves, ignition slew, evidence limits, and retard-only semantics
- Interactive chart with 29 selectable logged/derived signals, six presets,
  synchronized hover values, configurable scaling, and a resizable pop-out

## Safety boundary

The ignition tools do not calculate MBT, certify knock margin, recommend added
advance, or automatically remove retard. ECU timing advance is treated as a
diagnostic PID rather than a direct cylinder-pressure measurement. Missing
knock data generates a STOP against removing retard.

## Correctness fixes

- Removed the old shared 18-row load-axis assumption; F/IC maps are 17×21 cells
  and own their breakpoint values independently
- Torque coolant exports labeled in Fahrenheit are converted to Celsius
- Analysis snapshots now record the exact calibration schema and channel
  aliases used for each run
- Context-help tooltips now close on navigation/click, remain within the
  screen, and cannot persist as an overlay across panels

## New analysis files

- `ignition_summary.csv`
- `ignition_cells.csv`
- `ignition_events.csv`
- `calibration_snapshot.json`
