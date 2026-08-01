# FIC6 Mobile Viewer

FIC6 Mobile Viewer is an offline Android companion to FIC6 Log Studio. It is a
viewer, not a flasher or replacement for the desktop analyzer.

## What it opens

- AEM F/IC6 tab-delimited TXT logs (`log … .txt`)
- Torque Pro CSV logs (`trackLog-… .csv`)
- Desktop `fused_native_rate.csv` output
- Analysis reports and supporting CSVs selected alongside a timeline
- ZIP archives containing any of the supported files

Use Android's file picker to select multiple files. For the strongest mobile
result, select a desktop analysis folder's `fused_native_rate.csv`,
`analysis_report.md`, and event/cell CSVs together, or place them in one ZIP.

## Analysis boundary

Processed fused sessions preserve the time alignment and derived context already
computed by the desktop application. Raw FIC6 and Torque files receive a mobile
quick analysis: recognized channel ranges and percentiles, coverage, a sampled
table, and a decimated touch chart. Separate raw files are deliberately not
clock-paired on Android, and the app does not generate map-change prescriptions.

The chart supports drag-to-pan, pinch or mouse-wheel zoom, tap-to-inspect, a view
reset, and up to six visible signals. Each visible signal is autoscaled; compare
shape and timing, not trace height.

## Privacy and limits

- No `INTERNET` permission is requested; files never leave the device.
- Ordinary documents remain under Android's Storage Access Framework.
- ZIP entries are expanded only into the app's private cache and removed by
  **Clear**.
- A file is limited to 96 MB, an import to 192 MB, and a ZIP to 80 entries.
- Charts retain at most 10,000 progressively decimated points per timeline.
- Data Inspector shows a bounded sample; use the source CSV for every row.

## Install the development APK

Copy `FIC6-Mobile-Viewer-0.1.0-debug.apk` to an Android 8.0 or newer device,
allow installation from the file manager you used, and open the APK. This build
uses Android's standard debug signature; a future public release should use the
project owner's protected release key.

## Build from source

Requirements:

- JDK 17
- Android SDK Platform 36 and Build Tools 36.0.0
- Internet access for Gradle's first dependency resolution

Set `JAVA_HOME` and `ANDROID_HOME`, then run:

```powershell
cd android-viewer
.\gradlew.bat --no-daemon :app:assembleDebug
```

The generated APK is at `app/build/outputs/apk/debug/app-debug.apk`.

The project intentionally uses platform Java, WebView, HTML, CSS, and JavaScript
without runtime libraries. Its package is `com.kobrak.fic6viewer`, minimum SDK is
26, and target/compile SDK is 36.
