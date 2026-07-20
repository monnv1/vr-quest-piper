$ErrorActionPreference = "Stop"
$ServiceDir = "D:\XRoboToolkit"
$Executable = Join-Path $ServiceDir "RoboticsServiceProcess.exe"

if (-not (Test-Path -LiteralPath $Executable)) {
    throw "PC Service executable not found: $Executable"
}

$Existing = Get-Process RoboticsServiceProcess -ErrorAction SilentlyContinue
if ($Existing) {
    Write-Host "PC Service is already running. PID: $($Existing.Id -join ', ')"
    exit 0
}

Start-Process -FilePath $Executable -WorkingDirectory $ServiceDir -WindowStyle Hidden
Start-Sleep -Seconds 2
$Process = Get-Process RoboticsServiceProcess -ErrorAction SilentlyContinue
if (-not $Process) {
    throw "PC Service exited during startup. Check files under $ServiceDir."
}

Write-Host "PC Service started. PID: $($Process.Id)"
Write-Host "If Quest cannot discover it, run scripts/allow_pc_service_firewall.ps1 as Administrator."
