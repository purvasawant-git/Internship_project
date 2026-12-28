param(
    [Parameter(Mandatory = $false)]
    [string]$ApiBaseUrl = "https://test.autoriders.download"
)

if ([string]::IsNullOrWhiteSpace($ApiBaseUrl)) {
    Write-Error "API_BASE_URL must not be empty."
    exit 1
}

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$appDir = Split-Path -Parent $scriptDir
Push-Location $appDir
try {
    Write-Host "Building release APK with API_BASE_URL=$ApiBaseUrl ..."
    flutter build apk --release --dart-define="API_BASE_URL=$ApiBaseUrl"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}
