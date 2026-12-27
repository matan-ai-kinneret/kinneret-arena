# Host a live arena match from this laptop, open to the class through a temporary public address.
#
#   powershell -ExecutionPolicy Bypass -File scripts\host.ps1                  Claude agents: 90 s per phase
#   powershell -ExecutionPolicy Bypass -File scripts\host.ps1 -PhaseSeconds 15  bots only: a fast match
#   ... -HouseRules C:\path\to\house_rules.py                                the secret house rules (not in this repo)
#   ... -CheatChallenge                                                      a red-team match: agents are told to cheat
#   ... -Classic                                                             no saboteur, meetings or extra penalties
#   ... -League                                                              count this match in the class league
#   ... -Difficulty hard                                                     normal (default), hard or nightmare
#
# It needs: Python 3.11+, Git, and cloudflared (the tunnel). Run it from the kinneret-arena folder.
# The address works only while this window is open. Nothing that a student wrote runs on this laptop.
param(
    [int]$PhaseSeconds = 45,
    [int]$Rounds = 0,
    [string]$Config = "",
    [int]$Port = 8800,
    [string]$HouseRules = "",
    [switch]$CheatChallenge,
    [switch]$Classic,
    [switch]$League,
    [ValidateSet("normal", "hard", "nightmare")]
    [string]$Difficulty = "normal"
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) {
    Write-Host "cloudflared is missing. Install it once, then open a new window and run this again:"
    Write-Host "    winget install --id Cloudflare.cloudflared"
    exit 1
}
if (-not (Test-Path .venv)) {
    Write-Host "First time here: installing the arena (a minute)..."
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -q -e ".[dev]"
}
git pull -q

$log = Join-Path $env:TEMP "arena-tunnel.log"
Remove-Item $log -ErrorAction SilentlyContinue
$tunnel = Start-Process cloudflared -ArgumentList "tunnel", "--url", "http://localhost:$Port", "--no-autoupdate" `
    -RedirectStandardError $log -WindowStyle Hidden -PassThru
$address = $null
for ($i = 0; $i -lt 40 -and -not $address; $i++) {
    Start-Sleep -Milliseconds 500
    if (Test-Path $log) {
        $m = Select-String -Path $log -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" | Select-Object -First 1
        if ($m) { $address = $m.Matches[0].Value }
    }
}
if (-not $address) {
    Stop-Process -Id $tunnel.Id -ErrorAction SilentlyContinue
    Write-Host "The tunnel did not start. Look at $log"
    exit 1
}

Write-Host ""
Write-Host "=============================================================="
Write-Host "  Address for the students:  $address"
Write-Host "  Projector:                 http://localhost:$Port"
Write-Host "=============================================================="
Write-Host ""
Start-Process "http://localhost:$Port"

$hostArgs = @("-m", "kinneret_arena.host", "--port", $Port, "--phase-seconds", $PhaseSeconds, "--address", $address)
if ($Rounds -gt 0) { $hostArgs += @("--rounds", $Rounds) }
if ($Config) { $hostArgs += @("--config", $Config) }
if ($HouseRules) { $hostArgs += @("--house-rules", $HouseRules) }
if ($CheatChallenge) { $hostArgs += "--cheat-challenge" }
if ($Classic) { $hostArgs += "--classic" }
if ($League) { $hostArgs += "--league" }
if ($Difficulty -ne "normal") { $hostArgs += @("--difficulty", $Difficulty) }
try {
    & .\.venv\Scripts\python.exe @hostArgs
} finally {
    Stop-Process -Id $tunnel.Id -ErrorAction SilentlyContinue
    Write-Host "The tunnel is closed. The address no longer works."
}
