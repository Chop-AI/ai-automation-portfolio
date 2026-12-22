$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

function Run-Step($directory, $command) {
  Write-Host "== $directory :: $command"
  Push-Location (Join-Path $root $directory)
  try {
    Invoke-Expression $command
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  } finally {
    Pop-Location
  }
}

Run-Step "projects/marketplace-inventory-sync" "npm test"
Run-Step "projects/ai-gtm-lead-enrichment-pipeline" "npm test"
Run-Step "projects/api-webhook-triage-and-rag-support" "npm test"
Run-Step "projects/content-automation-pipeline" "python -m unittest discover -s tests -v"
Run-Step "projects/pipeline-ops-dashboard" "python -m unittest discover -s tests -v"
Run-Step "projects/multi-channel-video-publisher" "python -m unittest discover -s tests -v"
Run-Step "projects/youtube-niche-research-agent" "python -m unittest discover -s tests -v"
Run-Step "." "node scripts/security-scan.mjs"
Write-Host "all project tests passed"
