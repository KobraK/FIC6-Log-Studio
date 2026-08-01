# FIC6 Log Studio 4.3.0

## O2 diagnostics

- Analyzes O2 Bank 1 switching, lean/rich fractions, and sustained one-sided holds
- Bins O2 behavior into the actual 17×21 F/IC O2 map geometry
- Estimates upstream-O2-to-wideband delay with an explicit correlation/confidence result
- Compares Bank 1 and Bank 2 when both channels contain usable data
- Adds `o2_summary.csv`, `o2_cells.csv`, and `o2_events.csv`
- Adds an O2 Diagnostics dashboard and O2 Bank 1 to the drive chart

## O2 map workshop

- Adds the distinct descending 25.7-to-3 PSIA O2 axis
- Supports Offset, Percent, Voltage, and Fixed-mode calculators
- Validates pasted O2 map dimensions, range, nonzero coverage, and adjacent steps
- Keeps O2 changes human-reviewed because ECU feedback response is delayed and mode-specific

## Learning and contextual help

- Adds a 135-entry offline tuning, combustion, F/IC, diagnostics, and glossary library
- Weighted keyword search across titles, symptoms, acronyms, summaries, and article text
- Includes primary references from AEM, Bosch, DOE, EPA, MIT, Garrett, and NGK
- Adds a dedicated `? HELP + LIBRARY` workspace
- Hovering supported controls shows a concise explanation
- Click-to-explain mode opens the full related article and references

## Validation

- Fourteen automated tests pass
- Real-session regression covers 175,132 F/IC samples and 19,063 Torque samples
- Desktop startup, O2 result loading, library search, O2 geometry, and map validation smoke-tested
