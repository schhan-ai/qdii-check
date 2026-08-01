$ErrorActionPreference = "Stop"
$env:QDII_CACHE_TTL_SECONDS = if ($env:QDII_CACHE_TTL_SECONDS) { $env:QDII_CACHE_TTL_SECONDS } else { "300" }
python .\scripts\run_cloud_local.py
