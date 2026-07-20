param(
    [Parameter(Mandatory = $true)]
    [string]$Apk
)
$ErrorActionPreference = "Stop"

if (-not (Get-Command adb -ErrorAction SilentlyContinue)) {
    throw "ADB is missing. Install Android SDK Platform-Tools, reopen PowerShell, and retry."
}
if (-not (Test-Path -LiteralPath $Apk)) {
    throw "APK not found: $Apk"
}

adb devices
adb install -r -g $Apk
