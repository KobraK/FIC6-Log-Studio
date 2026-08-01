$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$workspaceSdk = Join-Path (Split-Path -Parent (Split-Path -Parent $projectRoot)) ".android-sdk"

if (-not $env:JAVA_HOME) {
    $jdk = Get-ChildItem "C:\Program Files\Microsoft" -Directory -Filter "jdk-17*" -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending |
        Select-Object -First 1
    if ($jdk) { $env:JAVA_HOME = $jdk.FullName }
}

if (-not $env:ANDROID_HOME) {
    if (Test-Path $workspaceSdk) {
        $env:ANDROID_HOME = $workspaceSdk
    } elseif (Test-Path (Join-Path $env:LOCALAPPDATA "Android\Sdk")) {
        $env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA "Android\Sdk"
    }
}

if (-not $env:JAVA_HOME -or -not (Test-Path (Join-Path $env:JAVA_HOME "bin\java.exe"))) {
    throw "JDK 17 was not found. Set JAVA_HOME to a JDK 17 installation."
}
if (-not $env:ANDROID_HOME -or -not (Test-Path (Join-Path $env:ANDROID_HOME "platforms\android-36"))) {
    throw "Android SDK Platform 36 was not found. Set ANDROID_HOME to the SDK directory."
}

$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
& (Join-Path $projectRoot "gradlew.bat") --no-daemon :app:assembleDebug
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "APK: $projectRoot\app\build\outputs\apk\debug\app-debug.apk"
