# Build Freefall Drop Windows Companion (Rust)
$ErrorActionPreference = "Stop"

if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
    Write-Host "Rust (cargo) is not installed yet. Installing Rustup via winget..."
    winget install --id Rustlang.Rustup -e --accept-source-agreements --accept-package-agreements
    $env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"
}

if (Get-Command link.exe -ErrorAction SilentlyContinue) {
    cargo build --release
} else {
    Write-Host "MSVC link.exe not found; using self-contained stable-x86_64-pc-windows-gnu toolchain..."
    $env:CARGO_TARGET_DIR = "$env:USERPROFILE\.cargo\freefall_target"
    rustup toolchain install stable-x86_64-pc-windows-gnu --profile minimal --no-self-update
    cargo +stable-x86_64-pc-windows-gnu build --release
    New-Item -ItemType Directory -Force -Path "target\release" | Out-Null
    Copy-Item -Force "$env:CARGO_TARGET_DIR\release\freefall-drop-windows.exe" "target\release\freefall-drop-windows.exe"
}
Write-Host "Built: target\release\freefall-drop-windows.exe"
