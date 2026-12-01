# Changelog

## Unreleased

### Added

- One-click synthetic demo session in Easy mode, bundled in source and Windows builds
- Persistent Tablet Mode for Surface-class touch displays
- Compact header Tools menu while retaining the existing workflow tab hierarchy
- Larger notebook tabs, buttons, fields, tree rows, scrollbars, text, and spreadsheet cells
- Detachable tabbed Drive Chart controls with searchable signals and shared view settings
- Touch-friendly chart pan/zoom controls, tap-to-inspect values, thicker traces, and larger labels
- Maximized tablet-aware Drive Chart pop-out
- Results Focus toggle that temporarily collapses folder and session controls
- Offline Android companion for processed session exports and bounded raw-log review
- Android multi-file and ZIP import with private-cache and memory safety limits
- Touch/pinch drive chart, selectable channels, sampled data inspector, file manifest, and tuning-safety guide
- Raw FIC6, Torque, and fused-session channel recognition without speculative clock pairing

### Changed

- Easy starts with an empty log folder field and clears legacy saved log paths


## 4.7.0 — 2026-07-30

### Added

- Direct support for Torque `knock feedback sensor(counts)` and common feedback
  header variants
- Separate channels for knock retard in degrees, raw knock-feedback counts, and
  knock-sensor voltage
- Broader IAT °C/°F aliases plus fuel-rail pressure, manifold pressure, ECU O2,
  wide-range lambda, and calculated-load channels
- kPa-to-psi and Fahrenheit-to-Celsius normalization
- New Drive Chart signals and ignition-cell/event context for these PIDs
- Torque-channel inventory in generated reports with native sample counts and
  minimum/median/maximum
- Exact-header overrides for every new channel in Setup Helper
- Dedicated library guides explaining Torque PID import and knock channel meaning

### Safety and interpretation

- Raw knock-feedback counts are never relabeled as degrees of timing retard
- Missing numeric samples are reported as unavailable rather than zero
- Raw feedback does not suppress the warning against removing ignition retard


## 4.6.0 — 2026-07-30

### Added

- Read-only AEM `.fi6` 3.04 inspection through the 32-bit Microsoft Jet bridge
- Active-snapshot decoding for Fuel MAP, Fuel MAF, MAF, ignition, O2, and
  Analog A/B maps, each with its own 17×21 axes
- Resizable preview with per-map selection, decoded ranges, nonzero-cell counts,
  confidence, metadata, warnings, and SHA-256 provenance
- Selective staging of axes/routing, map values, safe general settings, AFR
  gauge curve, and validated mode hints
- Dedicated offline FI6 importer guide and snapshot/fingerprint definitions

### Corrected

- Drive Chart hover now displays engine RPM as a whole human-readable value,
  never as scientific/log-like notation
- FI6 ascending storage rows are translated to Studio's visible descending
  pressure-map rows
- Values-only FI6 import is refused when current breakpoints do not match


## 4.5.0 — 2026-07-30

### Added

- Searchable AFR P10/P90, distribution, measurement-chain, fueling, MAF,
  O2-feedback, steady/transient, evidence, and ignition-timing curricula
- Worked rich-tail/lean-tail examples and variable-specific percentile meaning
- Detailed generated analysis and recommendation documents
- Drive Chart wheel zoom, drag crop, exact time ranges, reset, and visible CSV export
- Timing P10/P90 for continuous ignition events
- Unit tests for percentile search, report depth, and chart viewport math

### Improved

- Library expanded to 190 offline entries with NIST percentile reference
- AFR and ignition percentile headers now identify the interpreted tail
- Pop-out and embedded chart share one synchronized time viewport

## 4.4.0 — 2026-07-30

### Added

- Calibration-aware Setup Helper and readiness report
- Independent 17×21 schemas and user-editable axes for every F/IC map
- Full F/IC table import with embedded header detection
- Configuration JSON import/export, custom profiles, settings/map comparison,
  pressure-unit conversion, auxiliary-gauge curve testing, and channel aliases
- Map snapshots and rollback
- Ignition cell/event analysis and a 17×21 coverage heatmap
- Retard-only ignition validation and non-advancing scaffold overlay
- Ignition, setup, map-routing, and auxiliary-gauge library articles
- Selectable/preset drive-chart signals, hover readout, and resizable pop-out

### Corrected

- Removed the shared 18-row map assumption
- Converted Fahrenheit-labeled Torque coolant data to Celsius
- Prevented contextual tooltips from remaining over unrelated panels

## 4.3.0 — 2026-07-30

### Added

- O2 switching, hold-event, bank-comparison, cell, and latency diagnostics
- Correct standalone 17×21 F/IC O2 map geometry
- O2 Offset, Percent, Voltage, and Fixed-mode workshop calculator
- 135-entry offline searchable learning and glossary library
- Context-aware `? HELP + LIBRARY` workspace with hover explanations
- `o2_summary.csv`, `o2_cells.csv`, and `o2_events.csv`

## 4.2.0 — 2026-07-30

### Visual refresh

- Unified dark and light application palettes
- New waveform-inspired product mark and branded header
- Improved typography, spacing, section hierarchy, and button states
- Softer borders and dark-native input, notebook, scrollbar, and table surfaces
- Full-width adaptive spreadsheet columns
- Human-readable spreadsheet column labels
- Studio dark and Studio light heat-map presets
- Color-coded session confidence and recommendation priority
- Accent dashboard cards and a clearer empty-state experience
- Improved drive chart grid, legend, and line rendering
- Persistent inline operation status

## 4.1.0 — 2026-07-30

### Added

- Proper spreadsheet grids with fixed column headers and row labels
- Horizontal and vertical synchronized scrolling
- Click-and-drag cell selection plus clipboard copying
- Sortable raw-output columns
- Editable current-map cells and direct full-map paste
- Real PSIA/RPM axis labels in both map orientations
- Numeric heat-map visualization
- Blue/red, green/red, purple/gold, and monochrome presets
- Individual header, cell, grid, text, and selection color controls
- Persistent spreadsheet color and heat-map settings

## 4.0.0 — 2026-07-29

### Added

- Easy and Advanced desktop workspaces
- Dark and light themes
- Generic and turbo Scion xA example profiles
- Recursive log discovery and multi-session Torque pairing
- Plain-language, confidence-ranked recommendations
- Continuous boost-event analysis
- O2-bank and injector-duty context
- Paste-ready measured-cell TSV exports
- Non-destructive current-map workshop
- Analysis comparison view
- Portable Windows build script
- Unit and real-log regression coverage

### Changed

- Renamed the product from FIC6 Torque Log Processor 3 to FIC6 Log Studio 4
- Improved low-RPM classification to distinguish an engine-off start from a later stop/stall
- Made CLI and GUI produce the same recommendation artifacts

### Compatibility

The `analyzer.run(...)` Python API remains compatible with Processor 3 and retains optional Torque slicing.
