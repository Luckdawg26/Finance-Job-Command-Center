$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

if (-not (Test-Path '.env')) {
  Copy-Item '.env.example' '.env'
}

Write-Host ''
Write-Host 'Gmail Job Alert Setup' -ForegroundColor Cyan
Write-Host 'This reads only the Gmail label you choose. It never sends email.' -ForegroundColor Gray
Write-Host ''
$email = Read-Host 'Gmail address that receives job alerts'
$label = Read-Host 'Gmail label to read [JobAlerts]'
if ([string]::IsNullOrWhiteSpace($label)) { $label = 'JobAlerts' }
$appPassword = Read-Host '16-character Google App Password (input is hidden)' -AsSecureString

$pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($appPassword)
try {
  $plainPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
} finally {
  [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
}

function Set-DotEnvValue([string]$Path, [string]$Key, [string]$Value) {
  $lines = @(Get-Content -LiteralPath $Path)
  $found = $false
  $updated = foreach ($line in $lines) {
    if ($line -match "^$([regex]::Escape($Key))=") {
      $found = $true
      "$Key=$Value"
    } else {
      $line
    }
  }
  if (-not $found) { $updated += "$Key=$Value" }
  Set-Content -LiteralPath $Path -Value $updated -Encoding utf8
}

Set-DotEnvValue '.env' 'GMAIL_IMAP_USERNAME' $email
Set-DotEnvValue '.env' 'GMAIL_APP_PASSWORD' $plainPassword.Replace(' ', '')
Set-DotEnvValue '.env' 'GMAIL_IMAP_MAILBOX' $label
Set-DotEnvValue '.env' 'GMAIL_POLL_ENABLED' 'true'

Write-Host ''
Write-Host 'Gmail alert settings were saved locally in .env.' -ForegroundColor Green
if (Get-Command docker -ErrorAction SilentlyContinue) {
  Write-Host 'Restarting local services so the Gmail settings take effect...' -ForegroundColor Cyan
  docker compose up --no-build --force-recreate -d
  if ($LASTEXITCODE -ne 0) { throw 'Docker could not restart the local services. Your Gmail settings are still saved in .env.' }
  Write-Host 'Gmail alerts are configured. Open http://localhost:8080 and select Gmail alerts, then Sync now.' -ForegroundColor Green
} else {
  Write-Host 'Restart the stack with .\start-windows.ps1, then use Gmail alerts and Sync now in the dashboard.' -ForegroundColor Yellow
}
