$ErrorActionPreference = 'Stop'
$ToolDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$DistDir = Join-Path $ToolDir 'dist'
$StageDir = Join-Path $ToolDir 'source-package'
$Archive = Join-Path $DistDir 'FIC6-Log-Studio-4.8-dev-source.zip'

$Files = @(
    '.gitignore',
    'LICENSE',
    'analyzer.py',
    'build_windows.ps1',
    'CHANGELOG.md',
    'demo',
    'fi6_importer.py',
    'main.py',
    'library.py',
    'map_schemas.py',
    'map_tools.py',
    'package_source.ps1',
    'profiles.py',
    'README.md',
    'recommendations.py',
    'RELEASE_CHECKLIST.md',
    'RELEASE_NOTES_4.0.0.md',
    'requirements-dev.txt',
    'requirements.txt',
    'run_windows.bat',
    'session_discovery.py',
    'setup_helper.py',
    'setup_windows.ps1',
    'spreadsheet.py',
    'START_HERE.txt',
    'studio.py',
    'RELEASE_NOTES_4.1.0.md',
    'RELEASE_NOTES_4.2.0.md',
    'RELEASE_NOTES_4.3.0.md',
    'RELEASE_NOTES_4.4.0.md',
    'RELEASE_NOTES_4.5.0.md',
    'RELEASE_NOTES_4.6.0.md',
    'RELEASE_NOTES_4.7.0.md'
)

if (Test-Path -LiteralPath $StageDir) {
    Remove-Item -LiteralPath $StageDir -Recurse -Force
}
New-Item -ItemType Directory -Path $StageDir | Out-Null
foreach ($File in $Files) {
    Copy-Item -LiteralPath (Join-Path $ToolDir $File) -Destination $StageDir -Recurse
}
$StageTests = Join-Path $StageDir 'tests'
New-Item -ItemType Directory -Path $StageTests | Out-Null
Copy-Item -Path (Join-Path $ToolDir 'tests\*.py') -Destination $StageTests
New-Item -ItemType Directory -Path $DistDir -Force | Out-Null
Compress-Archive -Path (Join-Path $StageDir '*') -DestinationPath $Archive -Force
Remove-Item -LiteralPath $StageDir -Recurse -Force
Write-Host $Archive
