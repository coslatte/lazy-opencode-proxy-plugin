$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'uv is required. Install it using https://docs.astral.sh/uv/getting-started/installation/.'
}

uv sync --locked --all-extras
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
