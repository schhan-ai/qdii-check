param(
    [int]$Port = 8000,
    [switch]$Lan,
    [switch]$Secure
)

$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$WebRoot = if ($Secure) { Join-Path $ProjectRoot "data\web_secure" } else { Join-Path $ProjectRoot "data\web" }
$IndexPath = Join-Path $WebRoot "index.html"

if (-not (Test-Path $IndexPath)) {
    Push-Location $ProjectRoot
    try {
        if ($Secure) {
            powershell -ExecutionPolicy Bypass -File .\scripts\build_secure_web.ps1 | Out-Host
        } else {
            python -m qdii_alert.run_daily --dry-run | Out-Null
        }
    } finally {
        Pop-Location
    }
}

$Bind = if ($Lan) { "0.0.0.0" } else { "127.0.0.1" }
$Url = if ($Lan) { "http://<this-computer-ip>:$Port" } else { "http://127.0.0.1:$Port" }
if ($Secure) {
    Write-Host "Serving encrypted QDII web report at $Url"
} else {
    Write-Host "Serving QDII web report at $Url"
}
Write-Host "Default mode is local-only. Use -Lan only on a trusted private Wi-Fi network."
python -m http.server $Port --bind $Bind -d $WebRoot
