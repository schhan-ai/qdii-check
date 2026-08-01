param(
    [string]$DailyTaskName = "QDII_Daily_Web_Refresh",
    [string]$MarketTaskName = "QDII_Market_Index_Refresh",
    [string]$DailyTime = "09:15",
    [string]$ProjectDir = (Resolve-Path "$PSScriptRoot\..").Path
)

$ErrorActionPreference = "Stop"

function New-TaskDefinition {
    param(
        [object]$Service,
        [string]$Description,
        [string]$Command,
        [string]$Arguments,
        [string]$WorkingDirectory
    )

    $task = $Service.NewTask(0)
    $task.RegistrationInfo.Description = $Description
    $task.Settings.Enabled = $true
    $task.Settings.StartWhenAvailable = $true
    $task.Settings.DisallowStartIfOnBatteries = $false
    $task.Settings.StopIfGoingOnBatteries = $false
    $task.Settings.MultipleInstances = 2

    $action = $task.Actions.Create(0)
    $action.Path = $Command
    $action.Arguments = $Arguments
    $action.WorkingDirectory = $WorkingDirectory
    return $task
}

$service = New-Object -ComObject "Schedule.Service"
$service.Connect()
$root = $service.GetFolder("\Microsoft")
$powershell = (Get-Command powershell.exe).Source

$dailyTask = New-TaskDefinition `
    -Service $service `
    -Description "Daily QDII static web report refresh" `
    -Command $powershell `
    -Arguments "-NoProfile -ExecutionPolicy Bypass -File `"$ProjectDir\scripts\run_daily_web.ps1`"" `
    -WorkingDirectory $ProjectDir

$dailyTrigger = $dailyTask.Triggers.Create(2)
$dailyTrigger.StartBoundary = (Get-Date -Format "yyyy-MM-dd") + "T" + $DailyTime + ":00"
$dailyTrigger.DaysInterval = 1
$dailyTrigger.Enabled = $true

$marketTask = New-TaskDefinition `
    -Service $service `
    -Description "Refresh QDII web report market indices every minute" `
    -Command $powershell `
    -Arguments "-NoProfile -ExecutionPolicy Bypass -File `"$ProjectDir\scripts\refresh_market.ps1`"" `
    -WorkingDirectory $ProjectDir

$marketTrigger = $marketTask.Triggers.Create(1)
$marketTrigger.StartBoundary = (Get-Date -Format "yyyy-MM-dd") + "T00:00:00"
$marketTrigger.Repetition.Interval = "PT1M"
$marketTrigger.Repetition.Duration = "P1D"
$marketTrigger.Enabled = $true

$TASK_CREATE_OR_UPDATE = 6
$TASK_LOGON_INTERACTIVE_TOKEN = 3
$root.RegisterTaskDefinition($DailyTaskName, $dailyTask, $TASK_CREATE_OR_UPDATE, $null, $null, $TASK_LOGON_INTERACTIVE_TOKEN) | Out-Null
$root.RegisterTaskDefinition($MarketTaskName, $marketTask, $TASK_CREATE_OR_UPDATE, $null, $null, $TASK_LOGON_INTERACTIVE_TOKEN) | Out-Null

Write-Host "Installed tasks:"
Write-Host "  \Microsoft\$DailyTaskName daily at $DailyTime"
Write-Host "  \Microsoft\$MarketTaskName every minute while the user is logged on"
