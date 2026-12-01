$ErrorActionPreference = 'Stop'
$ToolDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BuildDir = Join-Path $ToolDir '.build-venv'
$Python = Join-Path $BuildDir 'Scripts\python.exe'

if (-not (Test-Path -LiteralPath $Python)) {
    $SystemPython = Get-Command python -ErrorAction SilentlyContinue
    if ($SystemPython) {
        & $SystemPython.Source -m venv $BuildDir
    }
    if (-not (Test-Path -LiteralPath $Python)) {
        $Launcher = Get-Command py -ErrorAction Stop
        & $Launcher.Source -3.11 -m venv $BuildDir
    }
}

& $Python -m pip install --upgrade pip
& $Python -m pip install -r (Join-Path $ToolDir 'requirements-dev.txt')

# Some managed Windows environments prevent Tcl from reading its normal
# per-user installation path.  Stage the redistributable runtime inside the
# workspace so both PyInstaller's hook and the final executable see it.
$PythonHome = & $Python -c "import sys; print(sys.base_prefix)"
$InstalledTcl = Join-Path $PythonHome 'tcl'
$StagedTcl = Join-Path $ToolDir '.tcl-build'
if (-not (Test-Path -LiteralPath (Join-Path $StagedTcl 'tcl8.6\init.tcl'))) {
    Copy-Item -LiteralPath $InstalledTcl -Destination $StagedTcl -Recurse -Force
}
$env:TCL_LIBRARY = Join-Path $StagedTcl 'tcl8.6'
$env:TK_LIBRARY = Join-Path $StagedTcl 'tk8.6'
& $Python -c "import tkinter; t = tkinter.Tcl(); print('Tcl/Tk runtime:', t.eval('info patchlevel'))"

& $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name 'FIC6-Log-Studio-4.8-dev' `
    --add-data "$(Join-Path $ToolDir 'demo');demo" `
    --exclude-module pandas.tests `
    --exclude-module numpy.tests `
    (Join-Path $ToolDir 'main.py')

Write-Host ""
Write-Host "Portable application:"
Write-Host (Join-Path $ToolDir 'dist\FIC6-Log-Studio-4.8-dev.exe')
