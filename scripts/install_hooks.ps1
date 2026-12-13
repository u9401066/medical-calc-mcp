$ErrorActionPreference = "Stop"
git -C "$PSScriptRoot/.." config core.hooksPath .githooks
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Installed staged pre-commit checks."
