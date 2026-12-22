# Checks why Itera might not start. Run: scripts\doctor.ps1
$ErrorActionPreference = 'Continue'
Set-Location (Join-Path $PSScriptRoot '..')
$script:fixes = 0
function Ok($m)   { Write-Host "OK    $m" -ForegroundColor Green }
function Note($m) { Write-Host "NOTE  $m" -ForegroundColor Yellow }
function Fix($m, $how) { Write-Host "FIX   $m" -ForegroundColor Red; Write-Host "      -> $how"; $script:fixes++ }

function Get-EnvValue($key, $default, $file = '.env') {
  if (-not (Test-Path $file)) { return $default }
  $line = Get-Content $file -Encoding UTF8 | Where-Object { $_ -match "^\s*$key\s*=" } | Select-Object -Last 1
  if (-not $line) { return $default }
  $v = ($line -split '=', 2)[1].Trim().Trim('"').Trim("'")
  if ($v) { return $v } else { return $default }
}

# 1. Docker
$dockerUp = $false
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  Fix 'Docker is not installed.' 'Install Docker Desktop from https://www.docker.com/products/docker-desktop and start it.'
} else {
  docker info *> $null
  if ($LASTEXITCODE -ne 0) { Fix 'Docker is installed but not running.' 'Start Docker Desktop and wait until it says it is running.' }
  else { $dockerUp = $true; Ok 'Docker is running' }
}

# 2. .env
if (Test-Path .env) { Ok '.env exists' }
elseif (Test-Path .env.example) { Copy-Item .env.example .env; Ok '.env was missing; created it from .env.example' }
else { Fix '.env and .env.example are both missing.' 'Re-clone the repository.' }

# 2b. Upgrade from the old setup: itera-backend/.env is no longer read
if ((Test-Path .env) -and (Test-Path itera-backend/.env)) {
  $moved = @('GROQ_API_KEY', 'YOUTUBE_API_KEY', 'ADMIN_EMAILS') | Where-Object {
    (Get-EnvValue $_ '' 'itera-backend/.env') -and -not (Get-EnvValue $_ '')
  }
  if ($moved) { Fix ("itera-backend/.env has a value that .env does not: " + ($moved -join ' ') + ". That old file is no longer read.") 'Copy those lines into .env (the repo root file), then run: docker compose up -d' }
}

# 3. Ports
$webPort = [int](Get-EnvValue 'WEB_PORT' '8080'); $apiPort = [int](Get-EnvValue 'API_PORT' '8000')
$ours = ''
if ($dockerUp) { $ours = ((docker compose port web 80 2>$null) + ' ' + (docker compose port api 8000 2>$null)) }
foreach ($p in @(@('web', $webPort, 'WEB_PORT'), @('api', $apiPort, 'API_PORT'))) {
  $name, $port, $var = $p
  $inUse = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
  if (-not $inUse) { Ok "Port $port ($name) is free" }
  elseif ($ours -like "*:$port*") { Ok "Port $port ($name) is used by Itera" }
  else { Fix "Port $port ($var) is already used by another program." "Open .env, change $var to a free number (for example $($port + 1)), then run: docker compose up --build" }
}

# 4. Compose state
if ($dockerUp) {
  $running = @(docker compose ps --status running --services 2>$null).Count
  if ($running -ge 3) { Ok "Itera containers are running ($running of 3)" }
  else { Fix "Itera is not fully running ($running of 3 containers)." 'Run: docker compose up --build   (then: docker compose logs api)' }
} else { Fix 'Cannot check Itera containers without Docker.' 'Fix the Docker problem above first.' }

# 5. API health
$code = 0
try { $code = (Invoke-WebRequest "http://localhost:$apiPort/health" -UseBasicParsing -TimeoutSec 5).StatusCode } catch { }
if ($code -eq 200) { Ok "API answers on http://localhost:$apiPort/health" }
else { Fix "API did not answer on http://localhost:$apiPort/health." 'Run: docker compose logs api' }

# 6. Optional keys
if (-not (Get-EnvValue 'GROQ_API_KEY' '')) { Note 'GROQ_API_KEY is empty: Itera runs, but AI features are limited. Add a free key from https://console.groq.com to .env.' }
if (-not (Get-EnvValue 'YOUTUBE_API_KEY' '')) { Note 'YOUTUBE_API_KEY is empty: AI-written pathways have no videos.' }

Write-Host ''
if ($script:fixes -eq 0) { Write-Host "All good. Open http://localhost:$webPort"; exit 0 }
Write-Host "$($script:fixes) thing(s) to fix (see FIX lines above)."; exit 1
