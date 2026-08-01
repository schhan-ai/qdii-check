$ErrorActionPreference = "Continue"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$LogPath = Join-Path $ProjectRoot "data\qdii_refresh_loop.log"
$DailyRunMarkerPath = Join-Path $ProjectRoot "data\last_daily_web_refresh.txt"
$MutexName = "Local\QDIIRefreshLoop"
$CreatedNew = $false
$Mutex = New-Object System.Threading.Mutex($true, $MutexName, [ref]$CreatedNew)

if (-not $CreatedNew) {
    exit 0
}

function Write-LoopLog {
    param([string]$Message)
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path $LogPath -Value "[$timestamp] $Message" -Encoding UTF8
}

function Get-BeijingNow {
    try {
        return [TimeZoneInfo]::ConvertTimeBySystemTimeZoneId((Get-Date), "China Standard Time")
    } catch {
        return (Get-Date).ToUniversalTime().AddHours(8)
    }
}

Set-Location $ProjectRoot
New-Item -ItemType Directory -Force -Path (Join-Path $ProjectRoot "data") | Out-Null
Write-LoopLog "QDII refresh loop started."

try {
    while ($true) {
        try {
            $beijingNow = Get-BeijingNow
            $today = $beijingNow.ToString("yyyy-MM-dd")
            $dailyCutoff = [datetime]::ParseExact("$today 09:15", "yyyy-MM-dd HH:mm", $null)
            $lastDailyRun = if (Test-Path $DailyRunMarkerPath) { (Get-Content $DailyRunMarkerPath -Raw).Trim() } else { "" }

            if ($beijingNow -ge $dailyCutoff -and $lastDailyRun -ne $today) {
                Write-LoopLog "Running full daily web refresh for $today."
                python -m qdii_alert.run_daily --notify-channel none *> (Join-Path $ProjectRoot "data\daily_web_refresh.last.log")
                if ($LASTEXITCODE -eq 0) {
                    Set-Content -Path $DailyRunMarkerPath -Value $today -Encoding UTF8
                    Write-LoopLog "Daily web refresh completed for $today."
                } else {
                    Write-LoopLog "Daily web refresh failed with exit code $LASTEXITCODE."
                }
            }

            if (Test-Path (Join-Path $ProjectRoot "data\web\report.json")) {
                python -m qdii_alert.update_market --report data/web/report.json *> (Join-Path $ProjectRoot "data\market_refresh.last.log")
                if ($LASTEXITCODE -ne 0) {
                    Write-LoopLog "Market refresh failed with exit code $LASTEXITCODE."
                }
            }
        } catch {
            Write-LoopLog "Loop error: $($_.Exception.Message)"
        }

        Start-Sleep -Seconds 60
    }
} finally {
    $Mutex.ReleaseMutex()
    $Mutex.Dispose()
}
