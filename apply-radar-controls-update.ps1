param(
  [string]$TargetPath = "$env:USERPROFILE\Downloads\finance-job-command-center"
)

$ErrorActionPreference = 'Stop'
$SourcePath = $PSScriptRoot
$Marker = 'Install 20 researched targets'

function Assert-FileContains {
  param([string]$Path, [string]$Text, [string]$Label)
  if (-not (Test-Path $Path)) { throw "$Label is missing: $Path" }
  if (-not (Select-String -Path $Path -Pattern $Text -SimpleMatch -Quiet)) {
    throw "$Label does not contain the expected release marker: $Text"
  }
}

Write-Host ''
Write-Host 'Lucky CFO Advisory — Finance Job Command Center updater' -ForegroundColor Cyan
Write-Host 'This copies the new release into your existing local project, preserves private data, then performs a clean Docker rebuild.' -ForegroundColor Gray

Assert-FileContains (Join-Path $SourcePath 'frontend\src\App.tsx') $Marker 'The downloaded update'

if (-not (Test-Path $TargetPath)) {
  throw "The existing project folder was not found: $TargetPath`nMove this update ZIP next to the project or run this script with -TargetPath followed by the correct folder."
}
if (-not (Test-Path (Join-Path $TargetPath 'docker-compose.yml'))) {
  throw "The target does not look like the Finance Job Command Center project: $TargetPath"
}

$resolvedSource = (Resolve-Path $SourcePath).Path.TrimEnd('\')
$resolvedTarget = (Resolve-Path $TargetPath).Path.TrimEnd('\')
if ($resolvedSource -eq $resolvedTarget) {
  Write-Host 'This release is already extracted into the project folder. Skipping file copy.' -ForegroundColor Yellow
} else {
  Write-Host ''
  Write-Host "Copying updated application files into: $resolvedTarget" -ForegroundColor Cyan
  & robocopy $resolvedSource $resolvedTarget /E /R:2 /W:2 /XD '.venv' 'node_modules' 'dist' '__pycache__' 'data\local' /XF '.env' '*.zip' '*.db' '*.sqlite*' '*.pyc'
  $copyExit = $LASTEXITCODE
  if ($copyExit -ge 8) { throw "The update copy failed (Robocopy exit code $copyExit). Your existing project was not removed." }
}

Assert-FileContains (Join-Path $resolvedTarget 'frontend\src\App.tsx') $Marker 'The installed project'

Write-Host ''
Write-Host 'Release marker confirmed. Rebuilding the local Docker images with no cache…' -ForegroundColor Green
Push-Location $resolvedTarget
try {
  & .\start-windows.ps1 -Fresh
  if ($LASTEXITCODE -ne 0) { throw "The Docker launcher exited with code $LASTEXITCODE." }
} finally {
  Pop-Location
}
