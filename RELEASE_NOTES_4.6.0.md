# FIC6 Log Studio 4.6.0

Version 4.6 adds a conservative, auditable bridge from an AEM `.fi6`
calibration into Studio and corrects Drive Chart RPM hover formatting.

## Read-only FI6 importer

- Opens AEM FI6 database version 3.04 through the 32-bit Microsoft Jet driver
  with a read-only connection
- Follows the database's active undo-snapshot pointer instead of assuming the
  first or newest history row is active
- Decodes Fuel MAP, Fuel MAF, MAF, ignition, O2, Analog A, and Analog B maps
- Preserves the independent 17-load × 21-RPM axes belonging to each map
- Shows a resizable preview with per-map selection, routing, units, mode,
  nonzero count, range, decoder confidence, source metadata, and warnings
- Records the exact source filename, version, active snapshot, and SHA-256
  fingerprint in calibration history

The default preview selection includes only nonzero, high-confidence maps.
Axes/routing, values, safe general settings, the AFR gauge curve, and validated
mode hints can be selected independently.

Studio deliberately preserves injector response, acceleration enrichment,
ignition slew, MAF clamp, O2 switching voltages, logger/output thresholds,
wiring status, and safety acknowledgements. These use hardware- or
version-scaled EEPROM fields that are not yet independently validated.

The import is staged first. The user reviews it in Setup Helper and clicks
**Save configuration** before it becomes the active Studio calibration. The
source `.fi6` is never written back.

## Drive Chart correction

The synchronized hover panel now formats engine speed as whole, comma-separated
RPM—for example `3,856 RPM`. It no longer uses compact significant-digit
notation that could look like a logarithmic value or scale.

## Validation

The decoder was checked against a private FI6 3.04 calibration and independently
transcribed map screenshots. Known Fuel, MAF, O2, and ignition cells matched,
and ascending FI6 storage rows were translated to Studio's high-load-first
pressure-table display. Private calibration filenames and fingerprints are not
included in the public release.

The automated suite covers map decoding, unit conversion, selective merge,
orientation, values-only axis protection, and RPM formatting.
