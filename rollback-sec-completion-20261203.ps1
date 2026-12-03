$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
# Deployed images only. Do not run while a background SEC scan is active.
# Preserve the live database and all volumes, including the additive scan-job table.
docker tag finance-job-command-center-api:pre-completion-20261203 finance-job-command-center-api:local
if ($LASTEXITCODE -ne 0) { throw 'Previous API image is unavailable.' }
docker tag finance-job-command-center-frontend:pre-completion-20261203 finance-job-command-center-frontend:local
if ($LASTEXITCODE -ne 0) { throw 'Previous frontend image is unavailable.' }
docker compose up -d --no-build --force-recreate --no-deps api worker beat frontend
if ($LASTEXITCODE -ne 0) { throw 'Application rollback failed.' }
Write-Host 'Previous deployed application images restored. Live database, settings, and volumes retained.'
Write-Host 'Working source files remain updated. Private source and database backup: backups\2026-12-03-sec-completion'
