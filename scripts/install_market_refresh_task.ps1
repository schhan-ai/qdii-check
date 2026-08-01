param(
    [string]$TaskName = "QDII Market Index Refresh",
    [string]$ProjectDir = (Resolve-Path "$PSScriptRoot\..").Path
)

$ErrorActionPreference = "Stop"

$python = (Get-Command python).Source
$action = New-ScheduledTaskAction `
    -Execute $python `
    -Argument "-m qdii_alert.update_market --report data/web/report.json" `
    -WorkingDirectory $ProjectDir

$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 1)
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Refresh QDII web report market indices every minute. Upload/publish data/web after refresh for remote phone access." `
    -Force | Out-Null

Write-Host "Installed scheduled task: $TaskName"
