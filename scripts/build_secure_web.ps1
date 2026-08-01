param(
    [string]$Password = "",
    [string]$SourceReport = "data\web\report.json",
    [string]$OutputDir = "data\web_secure",
    [int]$Iterations = 200000
)

$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$SourcePath = Join-Path $ProjectRoot $SourceReport
$OutputPath = Join-Path $ProjectRoot $OutputDir

if (-not (Test-Path $SourcePath)) {
    Push-Location $ProjectRoot
    try {
        python -m qdii_alert.run_daily --dry-run --notify-channel none | Out-Null
    } finally {
        Pop-Location
    }
}

if (-not $Password) {
    $bytes = New-Object byte[] 18
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $Password = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+','-').Replace('/','_')
    Write-Host "Generated access password: $Password"
}

Push-Location $ProjectRoot
try {
    python -c "from qdii_alert.secure_web import write_secure_shell; write_secure_shell('$OutputDir')"
} finally {
    Pop-Location
}

$plain = [System.IO.File]::ReadAllBytes($SourcePath)
$salt = New-Object byte[] 16
$iv = New-Object byte[] 16
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($salt)
$rng.GetBytes($iv)
$derive = [System.Security.Cryptography.Rfc2898DeriveBytes]::new($Password, $salt, $Iterations, [System.Security.Cryptography.HashAlgorithmName]::SHA256)
$keyMaterial = $derive.GetBytes(64)
$encKey = New-Object byte[] 32
$macKey = New-Object byte[] 32
[Array]::Copy($keyMaterial, 0, $encKey, 0, 32)
[Array]::Copy($keyMaterial, 32, $macKey, 0, 32)

$aes = [System.Security.Cryptography.Aes]::Create()
$aes.Mode = [System.Security.Cryptography.CipherMode]::CBC
$aes.Padding = [System.Security.Cryptography.PaddingMode]::PKCS7
$aes.Key = $encKey
$aes.IV = $iv
$encryptor = $aes.CreateEncryptor()
$cipher = $encryptor.TransformFinalBlock($plain, 0, $plain.Length)

$authenticated = New-Object byte[] ($salt.Length + $iv.Length + $cipher.Length)
[Array]::Copy($salt, 0, $authenticated, 0, $salt.Length)
[Array]::Copy($iv, 0, $authenticated, $salt.Length, $iv.Length)
[Array]::Copy($cipher, 0, $authenticated, $salt.Length + $iv.Length, $cipher.Length)
$hmac = [System.Security.Cryptography.HMACSHA256]::new($macKey)
$tag = $hmac.ComputeHash($authenticated)

$payload = [ordered]@{
    version = 1
    kdf = "PBKDF2-HMAC-SHA256"
    cipher = "AES-256-CBC-HMAC-SHA256"
    iterations = $Iterations
    salt = [Convert]::ToBase64String($salt)
    iv = [Convert]::ToBase64String($iv)
    ciphertext = [Convert]::ToBase64String($cipher)
    tag = [Convert]::ToBase64String($tag)
}

New-Item -ItemType Directory -Force $OutputPath | Out-Null
($payload | ConvertTo-Json -Depth 3) | Set-Content -Encoding UTF8 (Join-Path $OutputPath "report.enc.json")
Write-Host "Secure static site written to $OutputPath"
