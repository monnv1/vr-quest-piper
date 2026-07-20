$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Binding = Join-Path $Root "third_party\XRoboToolkit-PC-Service-Pybind"
$Service = Join-Path $Root "third_party\XRoboToolkit-PC-Service"
$WindowsPatch = Join-Path $Root "patches\xrobotoolkit-pybind-windows.patch"

if (-not (Test-Path $Binding)) {
    throw "Missing $Binding. Run scripts/bootstrap.ps1 first."
}
if (-not (Test-Path $Service)) {
    git clone --depth 1 --filter=blob:none --sparse https://github.com/XR-Robotics/XRoboToolkit-PC-Service.git $Service
    git -C $Service sparse-checkout set RoboticsService/PXREARobotSDK RoboticsService/SDK/win/64
}

git -C $Binding apply --unidiff-zero --check $WindowsPatch 2>$null
if ($LASTEXITCODE -eq 0) {
    git -C $Binding apply --unidiff-zero $WindowsPatch
}
else {
    git -C $Binding apply --unidiff-zero --reverse --check $WindowsPatch 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw "XR binding source does not match the expected Windows patch."
    }
}

$Sdk = Join-Path $Service "RoboticsService\PXREARobotSDK"
$SdkLib = Join-Path $Service "RoboticsService\SDK\win\64"
$Include = Join-Path $Binding "include"
$Lib = Join-Path $Binding "lib"
New-Item -ItemType Directory -Force $Include, (Join-Path $Include "nlohmann"), $Lib | Out-Null

Copy-Item (Join-Path $Sdk "PXREARobotSDK.h") $Include -Force
Copy-Item (Join-Path $Sdk "nlohmann\json.hpp") (Join-Path $Include "nlohmann") -Force
Copy-Item (Join-Path $Sdk "nlohmann\json_fwd.hpp") (Join-Path $Include "nlohmann") -Force
Copy-Item (Join-Path $SdkLib "PXREARobotSDK.dll") $Lib -Force
Copy-Item (Join-Path $SdkLib "PXREARobotSDK.lib") $Lib -Force

$Pybind11Dir = uv run python -m pybind11 --cmakedir
if ($LASTEXITCODE -ne 0) {
    throw "Could not locate pybind11 CMake files."
}
$env:pybind11_DIR = $Pybind11Dir.Trim()

Push-Location $Binding
try {
    uv pip install --python (Join-Path $Root ".venv\Scripts\python.exe") --no-build-isolation .
    if ($LASTEXITCODE -ne 0) {
        throw "Building xrobotoolkit_sdk failed with exit code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}

$ModulePath = uv run python -c "import importlib.util; print(importlib.util.find_spec('xrobotoolkit_sdk').origin)"
if ($LASTEXITCODE -ne 0) {
    throw "Could not locate the installed xrobotoolkit_sdk module."
}
$ModuleDir = Split-Path -Parent $ModulePath.Trim()
Copy-Item (Join-Path $Lib "PXREARobotSDK.dll") $ModuleDir -Force
uv run python -c "import xrobotoolkit_sdk; print('xrobotoolkit_sdk import OK')"
if ($LASTEXITCODE -ne 0) {
    throw "xrobotoolkit_sdk was built but could not be imported."
}
