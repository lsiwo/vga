$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$HostDir = Join-Path $Root "host"
$Venv = Join-Path $HostDir ".venv"
if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python 3 is not installed. Install Python 3.10+ and enable the Python launcher."
}
py -3 -c "import sys; assert sys.version_info >= (3,10), 'Python 3.10+ required'"
if (-not (Test-Path $Venv)) { py -3 -m venv $Venv }
$Python = Join-Path $Venv "Scripts\python.exe"
& $Python -m pip install --upgrade pip
& $Python -m pip install -r (Join-Path $HostDir "requirements.txt")
Write-Host "VGA Capture host installed." -ForegroundColor Green
Write-Host "Run: $Python $HostDir\viewer.py --simulate --out $Root\captures"
