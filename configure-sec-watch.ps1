param(
  [string]$Email
)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

if (-not (Test-Path '.env')) {
  Copy-Item '.env.example' '.env'
  Write-Host 'Created .env from .env.example.' -ForegroundColor Yellow
  Write-Host 'Set POSTGRES_PASSWORD in .env before starting the full application.' -ForegroundColor Yellow
}

if ([string]::IsNullOrWhiteSpace($Email)) {
  $Email = Read-Host 'Enter the email address to identify Lucky CFO Advisory to the SEC'
}

if ($Email -notmatch '^[^\s@]+@[^\s@]+\.[^\s@]+$') {
  throw 'Enter a valid email address, for example mark@midatlanticcfo.com.'
}

function Set-DotEnvValue {
  param([string]$Key, [string]$Value)
  $content = Get-Content '.env' -ErrorAction Stop
  $pattern = '^' + [regex]::Escape($Key) + '='
  $replacement = "$Key=$Value"
  $found = $false
  $updated = foreach ($line in $content) {
    if ($line -match $pattern) {
      $found = $true
      $replacement
    } else {
      $line
    }
  }
  if (-not $found) { $updated += $replacement }
  Set-Content -Path '.env' -Value $updated -Encoding utf8
}

Set-DotEnvValue -Key 'SEC_USER_AGENT' -Value "Lucky CFO Advisory $Email"
Set-DotEnvValue -Key 'SEC_WATCH_ENABLED' -Value 'true'

Write-Host ''
Write-Host 'SEC Watch is configured in your local .env file.' -ForegroundColor Green
Write-Host 'Restarting the API, worker, and scheduler so the new local settings are loaded…' -ForegroundColor Cyan

if (Get-Command docker -ErrorAction SilentlyContinue) {
  docker compose up -d --no-build --force-recreate api worker beat
  if ($LASTEXITCODE -ne 0) {
    throw 'The settings were saved, but Docker could not restart the services. Run .\start-windows.ps1 -Fresh next.'
  }
  Write-Host 'Done. Return to http://localhost:8080 and click Refresh; then use Sync SEC Watch.' -ForegroundColor Green
} else {
  Write-Host 'Settings saved. Start Docker Desktop, then run .\start-windows.ps1 -Fresh.' -ForegroundColor Yellow
}
