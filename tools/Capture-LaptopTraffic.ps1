param([ValidateRange(10,120)][int]$Seconds = 60)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$captureRoot = Join-Path $projectRoot '.private\laptop-traffic'
New-Item -ItemType Directory -Path $captureRoot -Force | Out-Null
$captureDirectory = Join-Path $captureRoot (Get-Date -Format 'yyyyMMdd-HHmmss')
New-Item -ItemType Directory -Path $captureDirectory | Out-Null
$statusFile = Join-Path $captureRoot 'latest-status.json'
$pktmonPath = Join-Path $env:SystemRoot 'System32\pktmon.exe'
$started = $false
function Write-CaptureStatus([string]$State, [string]$Message) {
    [ordered]@{state=$State;message=$Message;directory=$captureDirectory;seconds=$Seconds;updated_at=(Get-Date -Format o)} |
        ConvertTo-Json | Set-Content -LiteralPath $statusFile -Encoding UTF8
}
try {
    if (-not ([Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Administrator access is required for the Windows packet capture driver.'
    }
    $existing = Get-EtwTraceSession -Name 'PktMon' -ErrorAction SilentlyContinue
    if ($existing) { throw 'A PktMon session already exists. It has been left untouched.' }
    $inventory = & $pktmonPath list --json 2>&1
    if ($LASTEXITCODE -ne 0) { throw 'Could not read packet capture interfaces.' }
    $inventory | Set-Content -LiteralPath (Join-Path $captureDirectory 'interfaces.json') -Encoding UTF8
    $filterState = & $pktmonPath filter list 2>&1
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect existing packet filters.' }
    $filterState | Set-Content -LiteralPath (Join-Path $captureDirectory 'filters.txt') -Encoding UTF8
    Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | Select-Object Name,InterfaceDescription,InterfaceGuid,MacAddress |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $captureDirectory 'active-adapters.json') -Encoding UTF8
    $etlFile = Join-Path $captureDirectory 'laptop-traffic.etl'
    $startResult = & $pktmonPath start --capture --comp nics --pkt-size 0 --file-size 128 --file-name $etlFile 2>&1
    $startResult | Set-Content -LiteralPath (Join-Path $captureDirectory 'start.txt') -Encoding UTF8
    if ($LASTEXITCODE -ne 0) { throw 'Packet capture could not start. See start.txt.' }
    $started = $true
    Write-CaptureStatus 'capturing' 'Capturing local network adapters. Automatic stop is scheduled.'
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) { Start-Sleep -Seconds 1 }
    $stopResult = & $pktmonPath stop 2>&1
    if ($LASTEXITCODE -ne 0) { throw 'The capture stop command failed.' }
    $started = $false
    $stopResult | Set-Content -LiteralPath (Join-Path $captureDirectory 'stop.txt') -Encoding UTF8
    if (-not (Test-Path -LiteralPath $etlFile)) { throw 'The capture file was not created.' }
    Write-CaptureStatus 'captured' 'The timed capture stopped. The ETL is ready for conversion.'
} catch {
    Write-CaptureStatus 'error' $_.Exception.Message
    $_ | Out-String | Set-Content -LiteralPath (Join-Path $captureDirectory 'error.txt') -Encoding UTF8
    exit 1
} finally {
    if ($started) { & $pktmonPath stop 2>&1 | Out-File -LiteralPath (Join-Path $captureDirectory 'stop-recovery.txt') }
}
