<#
.SYNOPSIS
  Start Pehli Awaaz in Docker Desktop and open it in the Android Emulator (Windows 11).

.DESCRIPTION
  1. Checks Docker Desktop is running.
  2. Runs "docker compose up -d --build" (no .env or keys needed).
  3. Waits until the app answers on http://localhost:<Port>.
  4. If an Android emulator is running and adb is found:
       - "adb reverse tcp:<Port> tcp:<Port>" so the emulator can open http://localhost:<Port>
         (a secure origin: browser GPS and the optional audio clip work there), and
       - opens that address in the emulator's Chrome.
     Otherwise it prints the address to open by hand: http://10.0.2.2:<Port>

.PARAMETER Port
  Port for the web app on this PC (default 3000).

.PARAMETER NoBuild
  Skip rebuilding the images (faster restart).

.PARAMETER Serial
  adb serial of the emulator to use when several are running (e.g. emulator-5554).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\scripts\windows\start-demo.ps1
.EXAMPLE
  .\scripts\windows\start-demo.ps1 -Port 3100 -NoBuild
#>
param(
    [int]$Port = 3000,
    [switch]$NoBuild,
    [string]$Serial = ""
)

# "Continue": Windows PowerShell 5.1 turns redirected stderr of native tools (docker, adb) into
# terminating errors under "Stop"; we check $LASTEXITCODE explicitly instead.
$ErrorActionPreference = "Continue"
$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $ProjectRoot

function Write-Step([string]$Text) { Write-Host "`n==> $Text" -ForegroundColor Cyan }

function Find-Adb {
    $cmd = Get-Command adb -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $roots = @($env:ANDROID_HOME, $env:ANDROID_SDK_ROOT, (Join-Path $env:LOCALAPPDATA "Android\Sdk"))
    foreach ($root in $roots) {
        if ($root) {
            $candidate = Join-Path $root "platform-tools\adb.exe"
            if (Test-Path $candidate) { return $candidate }
        }
    }
    return $null
}

# 1. Docker -------------------------------------------------------------------
Write-Step "Checking Docker Desktop"
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error "Docker is not installed. Install Docker Desktop for Windows (WSL 2 backend) first."; exit 1
}
cmd /c "docker info >nul 2>&1"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Docker Desktop is not running. Start it, wait for 'Engine running', then run this again."; exit 1
}
Write-Host "Docker is running."

# 2. Compose ------------------------------------------------------------------
Write-Step "Starting Pehli Awaaz (docker compose)"
$env:APP_PORT = "$Port"
if ($NoBuild) { docker compose up -d } else { docker compose up -d --build }
if ($LASTEXITCODE -ne 0) { Write-Error "docker compose failed. Run 'docker compose logs' to see why."; exit 1 }

# 3. Wait for the app -----------------------------------------------------------
Write-Step "Waiting for http://localhost:$Port"
$ready = $false
$deadline = (Get-Date).AddMinutes(5)
while (-not $ready -and (Get-Date) -lt $deadline) {
    try {
        $resp = Invoke-WebRequest -Uri "http://localhost:$Port/_stcore/health" -UseBasicParsing -TimeoutSec 3
        if ($resp.StatusCode -eq 200) { $ready = $true }
    } catch {
        Start-Sleep -Seconds 3
    }
}
if (-not $ready) {
    Write-Error "The app did not start within 5 minutes. Run 'docker compose ps' and 'docker compose logs app'."; exit 1
}
Write-Host "App is up:  http://localhost:$Port   (backend docs: http://localhost:8000/docs)" -ForegroundColor Green

# 4. Android emulator -------------------------------------------------------------
Write-Step "Looking for a running Android emulator"
$adb = Find-Adb
if (-not $adb) {
    Write-Warning "adb not found (install Android Studio's 'Android SDK Platform-Tools')."
    Write-Host "In the emulator's Chrome, open:  http://10.0.2.2:$Port" -ForegroundColor Yellow
    exit 0
}

$devices = & $adb devices | Select-Object -Skip 1 | Where-Object { $_ -match "^\S+\s+device$" } |
    ForEach-Object { ($_ -split "\s+")[0] }
if ($Serial) { $devices = $devices | Where-Object { $_ -eq $Serial } }
$emulators = @($devices | Where-Object { $_ -like "emulator-*" })
if ($emulators.Count -eq 0) { $emulators = @($devices) }
if ($emulators.Count -eq 0) {
    Write-Warning "No running emulator/device found. Start one from Android Studio > Device Manager, then run:"
    Write-Host "  .\scripts\windows\start-demo.ps1 -NoBuild" -ForegroundColor Yellow
    Write-Host "Or open http://10.0.2.2:$Port in the emulator's Chrome." -ForegroundColor Yellow
    exit 0
}
$target = $emulators[0]
Write-Host "Using $target"

& $adb -s $target reverse "tcp:$Port" "tcp:$Port" | Out-Null
if ($LASTEXITCODE -eq 0) {
    $url = "http://localhost:$Port"
    Write-Host "adb reverse set: the emulator's localhost:$Port now reaches this PC."
} else {
    $url = "http://10.0.2.2:$Port"
    Write-Warning "adb reverse failed; using $url (browser GPS and audio clips need localhost/https)."
}

& $adb -s $target shell am start -a android.intent.action.VIEW -d $url com.android.chrome | Out-Null
if ($LASTEXITCODE -ne 0) {
    & $adb -s $target shell am start -a android.intent.action.VIEW -d $url | Out-Null
}
Write-Host "`nOpened $url in the emulator." -ForegroundColor Green
Write-Host "Tap a text box, then the Wispr Flow bubble, and speak. (Emulator mic: Extended controls > Microphone >"
Write-Host "'Virtual microphone uses host audio input' must be ON.)"
