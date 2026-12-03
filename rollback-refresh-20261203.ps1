$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
# Roll back deployed code only. Never delete or restore the live PostgreSQL volume automatically.
docker tag finance-job-command-center-api:pre-refresh-20261203 finance-job-command-center-api:local
if ($LASTEXITCODE -ne 0) { throw 'API rollback image is unavailable.' }
docker tag finance-job-command-center-frontend:pre-refresh-20261203 finance-job-command-center-frontend:local
if ($LASTEXITCODE -ne 0) { throw 'Frontend rollback image is unavailable.' }
docker compose up -d --no-build --force-recreate --no-deps api worker beat frontend
if ($LASTEXITCODE -ne 0) { throw 'Service rollback failed.' }
Write-Host 'Previous application images restored. Existing database, accounts, uploads, and settings retained.'
Write-Host 'Source/config backup and database snapshot: backups\2026-12-03-refresh'
