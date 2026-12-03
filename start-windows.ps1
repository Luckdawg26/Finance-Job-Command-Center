param(
  [switch]$Fresh
)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  throw 'Docker Desktop is required. Install it, launch Docker Desktop, then run this script again.'
}

if (-not (Test-Path '.env')) {
  Copy-Item '.env.example' '.env'
  Write-Host ''
  Write-Host 'Created .env from .env.example.' -ForegroundColor Yellow
  Write-Host 'Before continuing, open .env and replace POSTGRES_PASSWORD with a strong local password.' -ForegroundColor Yellow
  Write-Host 'OPTIONAL: add OPENAI_API_KEY only if you want AI-powered drafting.' -ForegroundColor Yellow
  Write-Host ''
  Read-Host 'Press Enter after you have saved .env'
}

if ($Fresh) {
  Write-Host ''
  Write-Host 'Removing previous local images for a clean rebuild…' -ForegroundColor Yellow
  docker compose down --remove-orphans
  docker image rm -f finance-job-command-center-api:local 2>$null
  docker image rm -f finance-job-command-center-frontend:local 2>$null
}

$BuildFlags = @('--progress=plain')
if ($Fresh) { $BuildFlags += '--no-cache' }

Write-Host ''
Write-Host 'Building the local API/worker image…' -ForegroundColor Cyan
docker build @BuildFlags -f backend/Dockerfile -t finance-job-command-center-api:local .
if ($LASTEXITCODE -ne 0) {
  throw 'The local API image did not build. Copy the last screen of output before trying again.'
}

Write-Host ''
Write-Host 'Building the local dashboard image…' -ForegroundColor Cyan
docker build @BuildFlags -f frontend/Dockerfile -t finance-job-command-center-frontend:local ./frontend
if ($LASTEXITCODE -ne 0) {
  throw 'The local dashboard image did not build. Copy the last screen of output before trying again.'
}

Write-Host ''
Write-Host 'Starting the local services…' -ForegroundColor Cyan
docker compose up --no-build --force-recreate
