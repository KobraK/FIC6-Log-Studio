# FIC6 Log Studio 4.7.0

Version 4.7 expands Torque PID support, with particular attention to the
platform-specific knock-feedback channel and intake-air temperature.

## Torque channels

Newly recognized and retained channels include:

- Knock feedback sensor/counter
- Knock retard in crank degrees
- Knock-sensor voltage
- Intake-air temperature in °C or °F
- Fuel-rail pressure in psi or kPa
- Manifold absolute pressure in psi or kPa
- ECU O2 Bank 1 Sensor 1 voltage
- ECU wide-range O2 lambda
- Commanded lambda
- Calculated and absolute engine load

Fahrenheit temperatures are converted to Celsius. kPa pressure is converted to
psi. All channels remain at their native Torque PID update rate.

## Knock-channel boundary

`knock_retard_deg`, `knock_feedback_counts`, and `knock_sensor_v` remain
separate. A raw Toyota/custom feedback count is not assumed to equal timing
retard, knock intensity, or a universal safety threshold.

The ignition tables now include feedback P10, median, P90, sensor voltage, IAT,
and fuel-pressure context when available. Recommendations acknowledge raw
feedback but still warn against removing retard when no calibrated
knock-retard-in-degrees channel is present.

## Interface and reports

- Drive Chart Signals includes the new channels
- Ignition preset includes knock feedback, sensor voltage, and IAT
- Setup Helper accepts exact custom CSV headers for every new PID
- `analysis_report.md` lists each populated optional Torque channel with sample
  count and minimum/median/maximum
- Two new offline guides explain supported Torque channels and the distinction
  between raw feedback, retard, and sensor voltage

## Validation

A representative Torque header, `knock feedback sensor(counts)`, is recognized.
When a channel contains no numeric feedback samples, Studio correctly reports
it as unavailable. Fahrenheit IAT observations are converted to Celsius.

The automated suite contains 32 tests, including realistic Torque CSV headers,
temperature and pressure conversion, separated knock meanings, optional-channel
inventory, and ignition summary propagation.
