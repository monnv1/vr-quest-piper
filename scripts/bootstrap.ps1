$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Install-GitDependency {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$Url,
        [Parameter(Mandatory = $true)][string]$Commit
    )

    $Target = Join-Path $Root "third_party\$Name"
    if (-not (Test-Path (Join-Path $Target ".git"))) {
        New-Item -ItemType Directory -Force (Join-Path $Root "third_party") | Out-Null
        git clone --filter=blob:none $Url $Target
        if ($LASTEXITCODE -ne 0) {
            throw "Could not clone $Name."
        }
    }

    git -C $Target cat-file -e "$Commit^{commit}"
    if ($LASTEXITCODE -ne 0) {
        git -C $Target fetch origin $Commit
    }
    git -C $Target checkout --detach $Commit
    if ($LASTEXITCODE -ne 0) {
        throw "Could not check out $Name at $Commit."
    }
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "uv is not installed. Install it with: winget install --id=astral-sh.uv -e"
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "Git is not installed."
}

Install-GitDependency `
    -Name "python-can-agx-cando" `
    -Url "https://github.com/agilexrobotics/python-can-agx-cando.git" `
    -Commit "b222c4027ad4f6599f7634c72c67184619177972"
Install-GitDependency `
    -Name "pyAgxArm" `
    -Url "https://github.com/agilexrobotics/pyAgxArm.git" `
    -Commit "cc498c00af0bcb9e297943e94f4792c0e3ee5b2c"
Install-GitDependency `
    -Name "XRoboToolkit-PC-Service-Pybind" `
    -Url "https://github.com/XR-Robotics/XRoboToolkit-PC-Service-Pybind.git" `
    -Commit "c64ccf6acd577a333e03b66fafe8efeeceb511b1"

uv python install 3.10
uv sync
uv run xrobot-check

Write-Host "Base environment is ready."
Write-Host "Next: install Visual Studio C++ Build Tools, then run scripts/install_xr_binding.ps1."
