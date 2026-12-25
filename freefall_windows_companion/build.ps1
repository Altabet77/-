# Build Freefall Drop Windows Companion (Rust)
$ErrorActionPreference = "Stop"

if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
    Write-Host "Rust (cargo) is not installed yet. Installing Rustup via winget..."
    winget install --id Rustlang.Rustup -e --accept-source-agreements --accept-package-agreements
    $env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"
}

cargo build --release
Write-Host "Built: target\release\freefall-drop-windows.exe"
