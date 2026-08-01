$ErrorActionPreference = 'Stop'
$ToolDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path $ToolDir '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $VenvPython)) {
    $SystemPython = Get-Command python -ErrorAction SilentlyContinue
    if ($SystemPython) {
        & $SystemPython.Source -m venv (Join-Path $ToolDir '.venv')
    }
    if (-not (Test-Path -LiteralPath $VenvPython)) {
        $Launcher = Get-Command py -ErrorAction Stop
        & $Launcher.Source -m venv (Join-Path $ToolDir '.venv')
    }
}
& $VenvPython -m pip install -r (Join-Path $ToolDir 'requirements.txt')
Write-Host ""
Write-Host "Setup complete. Start the application with run_windows.bat."
