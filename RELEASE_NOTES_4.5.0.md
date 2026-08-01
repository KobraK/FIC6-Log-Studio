# FIC6 Log Studio 4.5.0

Version 4.5 turns the Studio's analysis language into an integrated learning
system and adds precise time inspection to the Drive Chart.

## Learn from every session

The offline library now contains 190 searchable articles and glossary entries.
New multi-part material covers:

- AFR P10, P90, median, distributions, tails, sample count, and outliers
- Why AFR P10 is the recurring rich-side tail and AFR P90 the recurring
  lean-side tail—and why that direction is not universal for other variables
- The AFR measurement chain from combustion through exhaust transport, sensor,
  controller, transfer curve, logger, and time alignment
- Fueling from air-charge estimation through pulse width, injector behavior,
  fuel film, combustion, and residual exhaust oxygen
- Fuel-map percentage points, sign, existing-map compounding, and verification
- MAF transfer functions, housing/flow-profile effects, and trim interaction
- Narrowband switching, O2 feedback delay, F/IC O2 modes, and saturation
- Steady-state versus transient evidence and map-cell assignment
- Ignition timing, BTDC/TDC/ATDC, advance and retard, combustion phasing, MBT,
  knock-limited timing, safety margin, and responsible log interpretation

Search terms such as `AFR P10`, `timing P10`, `ignition timing`,
`MAF transfer function`, or `fuel percentage points` open the dedicated guide.

## Reports teach their own terminology

`analysis_report.md` is now a self-contained teaching and audit document. It
explains each analysis, the calculation and measurement chain, percentile
meaning, map axes and interpolation, confidence and coverage, ignition
boundaries, stop conditions, an evidence workflow, and every output file.

`recommendations.md` now explains priority versus confidence, observed evidence,
bounded action, how to verify each finding, transient context, sparse delta
files, percentage points, and the retard-only ignition boundary.

## Zoomable and croppable Drive Chart

- Mouse wheel zooms around the cursor
- Dragging across the plot crops to the selected time interval
- Start and End fields accept exact elapsed seconds
- Plus/minus buttons zoom around the center
- Right-click or Reset restores the full drive
- Export visible CSV writes only the current crop, including derived signals
- Embedded and pop-out charts share the same synchronized viewport
- Six labeled time ticks make a cropped interval easier to read

## Additional data clarity

- AFR P10 columns are labeled as rich-side tails
- AFR P90 columns are labeled as lean-side tails
- Ignition cell and event outputs now include timing P10/P90, labeled as the
  retarded and advanced tails when the source uses positive BTDC advance

## Safety boundary

The Studio remains decision support, not an automatic tune generator. It does
not choose a safe AFR target, prove fuel pressure or injector capacity, calculate
MBT, certify knock margin, recommend adding ignition advance, or treat a missing
knock PID as evidence of no knock.
