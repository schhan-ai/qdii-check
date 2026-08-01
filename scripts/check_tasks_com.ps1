$ErrorActionPreference = "Stop"
$service = New-Object -ComObject "Schedule.Service"
$service.Connect()
$root = $service.GetFolder("\Microsoft")

foreach ($name in @("QDII_Daily_Web_Refresh", "QDII_Market_Index_Refresh")) {
    $task = $root.GetTask($name)
    $action = $task.Definition.Actions.Item(1)
    [pscustomobject]@{
        Name = $task.Name
        Enabled = $task.Enabled
        State = $task.State
        Action = $action.Path
        Arguments = $action.Arguments
        TriggerCount = $task.Definition.Triggers.Count
    }
}
