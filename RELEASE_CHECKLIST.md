# 4.7.0 release checklist

- [x] Unit tests pass
- [x] Python modules compile
- [x] Real FI6 3.04 source opens read-only through the 32-bit Jet bridge
- [x] Active snapshot and all seven map blocks decode
- [x] Known Fuel, MAF, O2, and ignition cells match supplied screenshots
- [x] Pressure-map storage/display orientation validated
- [x] Selective merge and values-only axis mismatch protection unit-tested
- [x] RPM hover formatting unit-tested
- [x] FI6 preview initializes at its resizable 1050×740 layout
- [x] Historical `knock feedback sensor(counts)` header recognized
- [x] Historical Fahrenheit IAT converts to Celsius
- [x] Knock feedback remains separate from knock retard
- [x] kPa fuel/manifold pressure conversion unit-tested
- [x] Optional Torque channel inventory unit-tested
- [x] Ignition feedback/IAT propagation unit-tested
- [x] Library search returns dedicated AFR P10 and ignition-timing guides
- [x] Library IDs and related links validate
- [x] Expanded analysis report generated and depth-tested
- [x] Chart range clamp, zoom, and crop/export filtering unit-tested
- [x] GUI initializes with the staged Tcl/Tk runtime
- [x] A representative fused drive renders through a 10-second cropped viewport
- [x] Fahrenheit-labeled Torque coolant conversion validated
- [x] Generic and Scion map schemas validated independently
- [x] Setup Helper and all four main tabs initialize
- [x] Ignition cells, events, metrics, and 17×21 coverage map render
- [x] Positive ignition cells are rejected
- [x] Retard scaffold and overlay never remove existing retard
- [x] Full-table and transposed map import unit-tested
- [x] Library count, related links, and context-help bindings validated
- [ ] Verify copy/paste against the actual F/IC software
- [x] Select and add a source license (MIT)
- [x] Build and smoke-test `dist/FIC6-Log-Studio-4.7.exe`
- [x] Package `dist/FIC6-Log-Studio-4.7-source.zip`
- [x] Generate SHA-256 checksums
- [x] Create GitHub tag `v4.7.0`
- [x] Attach the executable, source archive, checksums, and `RELEASE_NOTES_4.7.0.md`

Suggested PowerShell checksum:

```powershell
Get-FileHash .\dist\FIC6-Log-Studio-4.7.exe -Algorithm SHA256
```
