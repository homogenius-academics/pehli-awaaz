<#
.SYNOPSIS
  Stop Pehli Awaaz and remove the emulator port mapping.

.PARAMETER Port
  Port used by start-demo.ps1 (default 3000).

.PARAMETER Wipe
  Also delete the demo data (docker volumes).
#>
param(
    [int]$Port = 3000,
    [switch]$Wipe
)

$ErrorActionPreference = "Continue"
Set-Location (Resolve-Path (Join-Path $PSScriptRoot "..\.."))

$adb = (Get-Command adb -ErrorAction SilentlyContinue).Source
if (-not $adb) {
    $candidate = Join-Path $env:LOCALAPPDATA "Android\Sdk\platform-tools\adb.exe"
    if (Test-Path $candidate) { $adb = $candidate }
}
if ($adb) { & $adb reverse --remove "tcp:$Port" 2>$null | Out-Null }

if ($Wipe) { docker compose down -v } else { docker compose down }
Write-Host "Pehli Awaaz stopped." -ForegroundColor Green
