# FIC6 Log Studio 4

A Windows desktop application and Python toolkit for aligning AEM F/IC6 logs with Torque Pro OBD logs. Version 4.7 expands Torque PID support for intake temperature, knock feedback, fuel/manifold pressure, ECU O2, lambda, and load.

## See Studio and Viewer in action

FIC6 Log Studio pairs AEM F/IC6 and Torque Pro recordings for drive review on Windows. The Android companion opens saved sessions offline.

![FIC6 Log Studio 4.7 Drive Chart showing RPM, AFR and boost](docs/media/studio-drive-chart.png)

[Watch the 30-second project overview](docs/media/fic6-overview.mp4) ? [Watch the Windows quick start](docs/media/studio-quick-start.mp4)

<details>
<summary>Android Viewer preview</summary>

![Opening screen of the Android Viewer prototype](docs/media/mobile-viewer.png)

[Watch the Android walkthrough](docs/media/viewer-quick-start.mp4). The walkthrough shows a later Android development build.

</details>

## Android companion (development preview)

`android-viewer/` contains a separate offline Android viewer for phones and
tablets. It opens FIC6 TXT logs, Torque CSV logs, `fused_native_rate.csv`, and
ZIPs containing desktop analysis output. Processed fused sessions retain the
desktop analyzer's synchronization; raw files receive a bounded descriptive
quick view and are never silently clock-paired. See
[android-viewer/README.md](android-viewer/README.md) for installation,
capabilities, privacy boundaries, and build instructions.

## Current development branch

- Adds a persistent Tablet Mode designed for Surface-class touch displays
- Collapses secondary header actions into a compact Tools menu
- Enlarges touch targets, notebook tabs, fields, tables, and scrollbars without
  applying a blurry global zoom
- Adds detachable tabbed Drive Chart controls with searchable signals
- Adds tap-to-inspect values, dedicated pan buttons, larger chart typography,
  thicker traces, and a maximized large-chart view
- Adds **Focus results** to temporarily collapse the folder/session workflow and
  give the embedded chart substantially more vertical room

## What changed in 4.7

- Recognizes Torque `knock feedback sensor(counts)` and common feedback variants
- Keeps knock retard, raw knock feedback, and knock-sensor voltage as separate
  channels with separate units
- Broadens intake-air-temperature aliases and converts Fahrenheit to Celsius
- Accepts fuel-rail and manifold pressure in psi or kPa, converting kPa to psi
- Adds ECU upstream-O2 voltage, wide-range lambda, commanded lambda, and
  calculated-load context
- Makes these PIDs selectable in the Drive Chart and available in ignition
  cell/event outputs
- Lists populated Torque channels, native sample counts, and ranges in the
  generated report
- Adds exact-header overrides in Setup Helper and detailed learning articles
- Expands the offline library to 196 searchable entries

## What changed in 4.6

- Read-only inspection of AEM FI6 database version 3.04
- Active-snapshot decoding for all seven F/IC map blocks and their independent
  17×21 breakpoint sets
- Resizable preview with per-map selection, nonzero counts, ranges, confidence,
  file metadata, warnings, and SHA-256 source identity
- Separate choices for map axes/routing, values, safe general settings, AFR
  gauge curve, and validated mode hints
- Hardware-scaled advanced settings remain unchanged unless their representation
  is independently validated
- Drive Chart engine RPM hover values display as whole RPM (for example
  `3,856 RPM`) instead of compact scientific/log-like notation

## What changed in 4.5

- 190-entry offline learning library with direct searches for AFR P10/P90,
  statistics, fueling, MAF transfer behavior, O2 feedback, and ignition timing
- Worked percentile examples explaining AFR P10 as the recurring rich-side tail
  and AFR P90 as the recurring lean-side tail
- A full ignition curriculum covering BTDC/ATDC, advance and retard,
  combustion phasing, MBT, knock-limited timing, safety margin, and log limits
- Generated `analysis_report.md` expanded into a self-contained methods and
  terminology guide with an output-file glossary and evidence workflow
- Generated `recommendations.md` now explains priority, confidence, validation,
  sparse map exports, percentage points, transients, and ignition boundaries
- Drive Chart mouse-wheel zoom, drag-to-crop, exact Start/End fields, reset,
  visible-window CSV export, and synchronized embedded/pop-out views
- AFR and timing percentile spreadsheet headers label their practical tail
  direction instead of exposing unexplained abbreviations

## What changed in 4.4

- Setup Helper for map definitions, F/IC settings, logger/output behavior, auxiliary-gauge curves, and custom log-channel aliases
- Independent, user-editable 17×21 axes for fuel MAP, fuel MAF, MAF, ignition, O2, and Analog A/B maps
- Full 18×22 table import with axes, calibration JSON import/export, custom profiles, comparison, history, and rollback
- Native-rate ignition cell/event analysis and a sample-count coverage heatmap
- Retard-only ignition validator and scaffold that never removes existing retard
- Interactive drive chart with selectable signals, presets, hover values, and a resizable pop-out
- New calibration snapshot and ignition CSV outputs

## What changed in 4.3

- O2 Bank 1 switching, voltage-state, sustained-hold, and map-cell analysis
- O2 Bank 1/Bank 2 comparison when both channels are usable
- Upstream-O2-to-wideband delay estimation with correlation and confidence
- Correct 17×21 O2 map axes and mode-specific calculators
- A 135-entry offline library covering the studio, F/IC operation, tuning, combustion, diagnostics, fuel systems, PCV, ignition, and turbocharging
- Weighted keyword search, related articles, primary references, hover summaries, and click-to-explain mode

## What changed in 4.0

- **Easy mode** scans a drive folder, pairs sessions, analyzes the selected session, and explains the result in plain language.
- **Advanced mode** exposes exact files, Torque time slicing, atmospheric pressure, target AFR, raw tables, analysis comparison, and map tools.
- Timestamp discovery can pair multiple FIC6 sessions to different windows in one long Torque recording.
- FIC6 `Engine Load` is explicitly interpreted as absolute manifold pressure in PSIA.
- RPM-signal alignment validates the timestamp match.
- Torque LTFT/STFT observations remain at their native rate; the program does not inflate a slow PID into artificial high-rate evidence.
- Stable closed-loop candidates are separated from open-loop/boost analysis.
- Boost is summarized both by map cell and by continuous event.
- O2-bank voltage and injector-duty context are retained when the FIC6 log contains them.
- Engine-off rows at the start of a log are no longer presented as stalls.
- Map exports contain measured-cell deltas. The map workshop applies those deltas to a pasted current map without zeroing untouched cells.
- Light and dark desktop themes are included.

## Quick start on Windows

### Portable release

Download `FIC6-Log-Studio-4.7.exe` from the GitHub release and run it. Windows may show a reputation warning for an unsigned community build.

### Python source

1. Install 64-bit Python 3.11 or newer.
2. Run `setup_windows.ps1` once.
3. Start with `run_windows.bat`.

You can also run:

```powershell
python main.py
```

## Easy workflow

1. Choose the generic profile or the bundled turbo Scion xA example.
2. Select a folder containing FIC6 `.txt` and Torque `.csv` logs.
3. Click **Find sessions**.
4. Select a timestamp-matched session and click **Analyze selected session**.
5. Review alignment quality before using cell recommendations.
6. Read the Overview, Recommendations, Drive chart, O2 diagnostics, and Map exports tabs.
7. In Advanced → Map workshop, paste the complete current FIC map and apply the measured deltas.
8. Open `? HELP + LIBRARY` to search concepts or enable click-to-explain mode.

The Scion profile is an editable development example. Its AFR target is not a universal safe target.

## Advanced workflow

Advanced mode accepts an exact FIC6 file, exact Torque file, output directory, optional Torque start/end timestamps, atmospheric PSIA, and an established boost target AFR. It also exposes:

- Raw cell and event tables
- Side-by-side analysis metrics
- MAF or fuel map patching
- O2 map validation and mode-specific signal calculation
- Both FIC table orientations: load rows/RPM columns and its transpose

## Spreadsheet controls

- Click a raw-table column header to sort it.
- Click and drag to select a cell range; press `Ctrl+C` or use **Copy selected**.
- Use **Appearance** in the application header to choose a preset or customize every grid color.
- Disable value coloring there if you prefer a traditional neutral spreadsheet.
- In Map workshop, use **Paste current map** or press `Ctrl+V`.
- Double-click a current-map cell to edit it.
- Fixed map headers identify that map's configured load and RPM breakpoints.

Every F/IC map contains 17 load rows by 21 RPM columns. Each map owns its
breakpoint values; same-sized maps are not necessarily cell-compatible. Paste
either a 17×21 values-only map, its 21×17 transpose, or the full 18×22 table
including load/RPM headers.

The bundled Scion configuration is an editable example. Its fuel, MAF,
ignition, and O2 load breakpoints intentionally differ.

## Setup Helper

The Setup Helper records map-specific axes, load sources, units and modes;
fuel, ignition, MAF, O2 and analog settings; logger conditions; switched-output
thresholds; and a ten-point auxiliary-gauge transfer curve. It can import and
export calibration JSON, convert PSIA and kPa absolute axes, map custom log
headers, compare settings and stored maps, create readiness reports, and
duplicate the current calibration into a custom profile.

Use **Import .fi6** to inspect an AEM calibration without modifying it. The
preview identifies the active snapshot and lets you select individual maps and
settings groups. Defaults select only nonzero, high-confidence decoded maps.
The first decoder supports FI6 database version 3.04 and requires the Windows
32-bit Microsoft Access/Jet ODBC driver. Injector response, acceleration,
ignition slew, logger/output thresholds, O2 switching voltages, and other
hardware-scaled fields are preserved rather than guessed. Review the staged
configuration, then click **Save configuration** to activate it in Studio.

A clean readiness report verifies recorded configuration, not mechanical
safety or knock margin.

## O2 diagnostics

The O2 dashboard reports switching frequency, low/high voltage fractions, sustained one-sided holds, observed O2 map cells, optional bank comparison, and an estimated wideband delay. A hold is operating context—not automatically a failed sensor—because cold start, open loop, boost enrichment, and decel fuel cut can all create legitimate holds.

The delay estimate combines exhaust transport, sensor/controller response, and logger timing. Low correlation is reported honestly and suppresses a timing recommendation.

## Ignition review

The ignition dashboard maps native ECU timing observations, logged F/IC retard,
available knock/temperature channels, AFR, load, and RPM. Its 17×21 heatmap
shows how many real samples reached each configured cell.

F/IC ignition values must be zero or negative. The validator rejects positive
cells and flags abrupt steps, large retard, vacuum retard, and zero-retard boost
regions for review. The pressure scaffold is deliberately one-way: it can
preserve or add retard but cannot make an existing cell less negative.

The Studio does not calculate MBT, certify knock margin, recommend adding
advance, or treat an absent knock PID as evidence of no knock.

## Interactive drive chart

Choose individual signals or use the Core drive, Fuel trims, Ignition, Airflow,
O2 behavior, and Temperatures presets. The chart includes logged and derived
channels such as boost PSIG, total fuel trim, MAF percentage change, estimated
effective timing, and vehicle speed.

Configured ranges make separate logs visually comparable. Auto-fit scales each
selected signal to the current visible crop. Because every signal is normalized
independently, compare shapes and timing—not vertical height across unlike
units. Hover for synchronized raw values.

- Roll the mouse wheel over the plot to zoom around the cursor.
- Drag across the plot to crop to an interval.
- Enter exact elapsed seconds in Start/End and click **Apply**.
- Right-click or click **Reset** to restore the full drive.
- **Export visible CSV…** saves the currently cropped rows and derived signals.
- **Pop out + resize** opens a larger view synchronized with the embedded chart.

## Tablet Mode

Enable **Tablet** in the desktop header or choose **Tools → Tablet mode**. The
setting is remembered between launches. Tablet Mode preserves the existing
workflow tabs instead of adding a duplicate sidebar, which leaves more
horizontal room for maps and the Drive Chart.

In Tablet Mode, the header becomes a compact Tools menu and interactive targets
become larger. Choose **Signals** on the Drive Chart to open a detachable,
resizable control window with separate **Signals** and **View + time range**
tabs. Tap the plot to pin synchronized values, drag to crop, use the dedicated
pan/zoom buttons, or open **Large chart** for a maximized Surface-friendly view.
Choose **Focus results** to collapse the folder and session browser while
reviewing charts or tables; **Show workflow** restores it immediately.

## Help and learning library

The 196-entry library is bundled and searchable without internet access. It
includes original explanations and links to primary references from AEM, Bosch,
MIT, NIST, U.S. DOE/EPA, Garrett, and NGK.

- Hover supported controls for a short explanation.
- Click `? Help` or enable **Click-to-explain mode** to open the associated article.
- Search by name, acronym, symptom, or phrase—for example `AFR P10`,
  `timing P10`, `ignition timing`, `rich after lift`, `MAF transfer function`,
  `injector latency`, `PCV fresh air`, or `O2 offset`.
- Double-click a reference to open the source in your browser.

## Command-line analysis

```powershell
python analyzer.py "fic6-log.txt" "trackLog.csv" --output-dir analysis
```

With explicit analysis assumptions:

```powershell
python analyzer.py "fic6-log.txt" "trackLog.csv" `
  --output-dir analysis `
  --atm-psia 14.7 `
  --boost-target-afr 11.8 `
  --torque-start 2026-01-01T12:00:00 `
  --torque-end 2026-01-01T12:15:00
```

## Outputs

- `analysis_report.md` — self-contained methods, terminology, statistics,
  fueling/O2/ignition instruction, alignment limits, workflow, and file guide
- `recommendations.md` / `.csv` — ranked findings with evidence, bounded action,
  verification method, confidence/priority definitions, and map-export guidance
- `fused_native_rate.csv` — FIC6-rate fused log
- `torque_native_with_fic_context.csv` — each Torque observation counted once
- `closed_loop_trim_cells.csv` — stable closed-loop candidates
- `boost_afr_cells.csv` — PSIA/RPM boost cells
- `boost_events.csv` — continuous boost pulls and their AFR/O2/injector context
- `low_rpm_events.csv` — low-idle event classification
- `o2_summary.csv` — session-level switching, hold, bank, and latency metrics
- `o2_cells.csv` — behavior binned into F/IC O2 load/RPM cells
- `o2_events.csv` — sustained high- and low-voltage events with operating context
- `ignition_summary.csv` — session-level ignition coverage and evidence availability
- `ignition_cells.csv` — observed configured ignition cells and timing context
- `ignition_events.csv` — continuous boost timing events
- `calibration_snapshot.json` — exact axes, setup, maps, and aliases used
- `maf_measured_cell_deltas.tsv` — observed MAF deltas
- `fuel_measured_cell_deltas.tsv` — observed fuel deltas

## Recommendation model

The program keeps three ideas separate:

1. **Measurement:** what appeared in the log.
2. **Inference:** what the combined ECU, hardware, MAF, and FIC6 behavior may imply.
3. **Change:** a bounded first-pass delta for sufficiently sampled cells.

Closed-loop MAF deltas use 35% of median LTFT+STFT and are limited to ±3 percentage points. Low-confidence cells get no automatic delta. Boost fuel deltas require an explicit target and at least 30 samples per cell. A blank or omitted cell means “no evidence,” not zero.

## Important limitations

- A piggyback log cannot prove fuel pressure, knock margin, mechanical condition, or true injector headroom by itself.
- Closed-loop state may be inferred when the vehicle does not log a reliable fuel-system-status PID.
- Post-lift wideband readings are not equivalent to AFR under load; use the continuous-event table.
- A route-to-route comparison is not a controlled A/B test.
- This is decision support, not an automatic tune generator. Apply one map family at a time and verify the result.

## Development and tests

```powershell
python -m unittest discover -s tests -v
python -m compileall -q analyzer.py fi6_importer.py library.py main.py map_schemas.py map_tools.py profiles.py recommendations.py session_discovery.py setup_helper.py spreadsheet.py studio.py tests
```

Create the portable executable:

```powershell
.\build_windows.ps1
```

The current development executable is placed in
`dist\FIC6-Log-Studio-4.8-dev.exe`. The published 4.7 release remains
available from the release page.

Package the Python source for a GitHub release:

```powershell
.\package_source.ps1
```

## License

FIC6 Log Studio is available under the [MIT License](LICENSE). You may use,
copy, modify, and redistribute it under the license terms. The software is
provided without warranty; vehicle calibration decisions remain the user's
responsibility.
