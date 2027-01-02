#Requires -Version 5.1
<#
.SYNOPSIS
    One-line data-preserving upgrader for send-to-agent v1.9 (1.9.0) (Windows PowerShell).
    Upgrades code, dependencies, SKILL.md, and DB schema cleanly while preserving ALL
    previously saved videos, transcripts, notes, knowledge.db, and .env credentials.
    Usage:
      irm https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/upgrade.ps1 | iex
#>
param(
    [switch]$DeployCloudflare,
    [switch]$WithTranscribe,
    [switch]$NoTranscribe,
    [switch]$Yes,
    [ValidateSet("", "tr", "en")]
    [string]$Lang = ""
)

$ErrorActionPreference = "Stop"

$RepoUrl = "https://github.com/ahmetsozerii/send-to-agent.git"
$InstallBase = Join-Path $env:USERPROFILE ".send-to-agent"
$RepoDir = Join-Path $InstallBase "repo"

if ([string]::IsNullOrWhiteSpace($Lang)) {
    if ($Yes) {
        $Lang = "tr"
    } else {
        Write-Host ""
        Write-Host "Choose language / Dil secin:" -ForegroundColor Cyan
        Write-Host "  1) Turkce"
        Write-Host "  2) English"
        $langPick = Read-Host "Secim / Choice [1 veya 2, varsayilan: 1]"
        $Lang = if ($langPick -eq "2") { "en" } else { "tr" }
    }
}
$isTr = ($Lang -eq "tr")

function Msg {
    param([string]$Tr, [string]$En)
    if ($isTr) { return $Tr } else { return $En }
}

foreach ($tool in @("git", "uv")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Write-Host (Msg "[EKSIK] '$tool' kurulu degil." "[MISSING] '$tool' is required.") -ForegroundColor Red
        exit 1
    }
}

Write-Host ""
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host (Msg "  send-to-agent v1.9 — Veri Korumali Guncelleme (Upgrade)" "  send-to-agent v1.9 — Data-Preserving Upgrade") -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host ""

New-Item -ItemType Directory -Force -Path $InstallBase | Out-Null

# 1. Preserve legacy repo/.env and back up knowledge.db (+ WAL sidecars) & .env
$LegacyEnv = Join-Path $RepoDir ".env"
$TargetEnv = Join-Path $InstallBase ".env"
if ((Test-Path $LegacyEnv) -and -not (Test-Path $TargetEnv)) {
    Copy-Item $LegacyEnv $TargetEnv -Force
    Write-Host (Msg "  [OK] Eski repo/.env ~/.send-to-agent/.env konumuna tasindi." "  [OK] Migrated legacy repo/.env to ~/.send-to-agent/.env.") -ForegroundColor Green
}

$DbFile = Join-Path $InstallBase "knowledge.db"
$Stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss")
$BackupDir = Join-Path $InstallBase "backups\pre-upgrade-$Stamp"
if ((Test-Path $DbFile) -or (Test-Path $TargetEnv)) {
    New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
    if (Test-Path $DbFile) { Copy-Item $DbFile (Join-Path $BackupDir "knowledge.db") -Force }
    foreach ($side in @("knowledge.db-wal", "knowledge.db-shm")) {
        $sidePath = Join-Path $InstallBase $side
        if (Test-Path $sidePath) { Copy-Item $sidePath (Join-Path $BackupDir $side) -Force }
    }
    if (Test-Path $TargetEnv) { Copy-Item $TargetEnv (Join-Path $BackupDir ".env") -Force }
    Write-Host (Msg "[1/5] Mevcut videolar, DB ve .env yedeklendi ($BackupDir)" "[1/5] Backed up existing DB and .env ($BackupDir)") -ForegroundColor Green
} else {
    Write-Host (Msg "[1/5] Ilk kurulum veya bos veri dizini algilandi." "[1/5] Fresh or empty data directory detected.") -ForegroundColor DarkGray
}

# Detect previous faster-whisper install
$KeepWhisper = $false
if ($WithTranscribe) {
    $KeepWhisper = $true
} elseif (-not $NoTranscribe) {
    $VenvDir = Join-Path $RepoDir "mcp-server\.venv"
    if (Test-Path $VenvDir) {
        Push-Location (Join-Path $RepoDir "mcp-server")
        try {
            & uv run --no-sync python -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('faster_whisper') else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) { $KeepWhisper = $true }
        } catch {} finally { Pop-Location }
    }
}

# 2. Cleanly update repo without old conflicts blocking upgrade
Write-Host (Msg "[2/5] En son surum GitHub'dan cekiliyor..." "[2/5] Fetching latest version from GitHub...") -ForegroundColor Green
if (Test-Path (Join-Path $RepoDir ".git")) {
    git -C $RepoDir fetch --depth 1 origin main
    git -C $RepoDir reset --hard origin/main
    git -C $RepoDir clean -fd -e ".env"
} else {
    if (Test-Path $RepoDir) { Remove-Item -Path $RepoDir -Recurse -Force }
    git clone --depth 1 $RepoUrl $RepoDir
}

# 3. Fast pinned sync
Write-Host (Msg "[3/5] Python MCP bagimliliklari hizli guncelleniyor (uv sync --frozen --no-dev)..." "[3/5] Updating Python MCP dependencies (uv sync --frozen --no-dev)...") -ForegroundColor Green
Push-Location (Join-Path $RepoDir "mcp-server")
try {
    if ($KeepWhisper) {
        uv sync --frozen --no-dev --extra transcribe
    } else {
        uv sync --frozen --no-dev
    }
} finally {
    Pop-Location
}

# 4. Run non-destructive SQLite schema migration + update SKILL.md across agents
Write-Host (Msg "[4/5] Eski videolar yeni semaya aktariliyor ve SKILL.md guncelleniyor..." "[4/5] Migrating existing video DB schema and refreshing agent SKILL.md files...") -ForegroundColor Green
Push-Location (Join-Path $RepoDir "mcp-server")
try {
    & uv run --no-sync send-to-agent upgrade --skip-git --skip-sync --skip-backup --lang $Lang --yes
} finally {
    Pop-Location
}

# 5. Optional Cloudflare Worker upgrade (preserves D1 data)
$ShouldDeployCf = [bool]$DeployCloudflare
if (-not $ShouldDeployCf -and -not $Yes -and (Test-Path $TargetEnv)) {
    $envContent = Get-Content $TargetEnv -Raw
    if ($envContent -match "SEND_TO_AGENT_INBOX_URL=https://") {
        $cfAns = Read-Host (Msg "[5/5] Kisisel Cloudflare Worker'in da yeni surume guncellensin mi? (Mevcut D1 verilerin korunur) [e/H]" "[5/5] Also upgrade your personal Cloudflare Worker to the latest version? (D1 data is preserved) [y/N]")
        if ($cfAns -match '^(y|yes|e|evet)$') { $ShouldDeployCf = $true }
    }
}

if ($ShouldDeployCf) {
    Write-Host (Msg "[5/5] Cloudflare Worker guncelleniyor (D1 verisi korunur)..." "[5/5] Upgrading Cloudflare Worker (preserving D1 data)...") -ForegroundColor Green
    Push-Location (Join-Path $RepoDir "worker")
    try {
        npm ci --prefer-offline --no-audit --no-fund
        npx cf deploy
    } finally {
        Pop-Location
    }
} else {
    Write-Host (Msg "[5/5] Cloudflare Worker guncellemesi atlandi (-DeployCloudflare ile istediginde calistirabilirsin)." "[5/5] Cloudflare Worker upgrade skipped (pass -DeployCloudflare anytime).") -ForegroundColor DarkGray
}

Write-Host ""
Write-Host "==================================================" -ForegroundColor Green
Write-Host (Msg "  Guncelleme tamamlandi! Tum eski videolarin korundu." "  Upgrade complete! All your previous videos are preserved.") -ForegroundColor Green
Write-Host "==================================================" -ForegroundColor Green
Write-Host ""
