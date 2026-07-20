#Requires -RunAsAdministrator
$ErrorActionPreference = "Stop"
$Executable = "D:\XRoboToolkit\RoboticsServiceProcess.exe"
$RuleName = "XRoboToolkit PC Service"

if (-not (Test-Path -LiteralPath $Executable)) {
    throw "PC Service executable not found: $Executable"
}

if (-not (Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Action Allow -Program $Executable -Profile Private | Out-Null
    Write-Host "Created private-network firewall rule: $RuleName"
}
else {
    Write-Host "Firewall rule already exists: $RuleName"
}
