#Requires -Version 5.1
<#
.SYNOPSIS
    One-line bilingual installer for send-to-agent v1.9 (1.9.0) (Windows PowerShell).
    Usage:
      irm https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/install.ps1 | iex
#>

param(
    [switch]$DeployCloudflare
)

$ErrorActionPreference = "Stop"

$RepoUrl = "https://github.com/ahmetsozerii/send-to-agent.git"
$InstallBase = Join-Path $env:USERPROFILE ".send-to-agent"
$RepoDir = Join-Path $InstallBase "repo"

Write-Host ""
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "  send-to-agent v1.9 — Quick Installer (Windows)" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Dil secin / Choose language:" -ForegroundColor Cyan
Write-Host "  1) Turkce"
Write-Host "  2) English"
$langChoice = Read-Host "Secim / Choice [1 veya 2, varsayilan: 1]"
$isTr = ($langChoice -ne "2")
$lang = if ($isTr) { "tr" } else { "en" }

function Msg {
    param([string]$Tr, [string]$En)
    if ($isTr) { return $Tr } else { return $En }
}

function Require-Command {
    param([string]$Name, [string]$InstallHint)
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        Write-Host (Msg "[EKSIK] '$Name' kurulu degil." "[MISSING] '$Name' is required.") -ForegroundColor Red
        Write-Host (Msg "Once su komutla kur: $InstallHint" "Install it first: $InstallHint") -ForegroundColor Yellow
        exit 1
    }
}

function Test-NodeVersionSupported {
    $raw = (& node -v 2>$null).Trim()
    if ($raw -match '^v(\d+)\.(\d+)\.') {
        $major = [int]$Matches[1]
        $minor = [int]$Matches[2]
        if (($major -eq 22 -and $minor -ge 19) -or ($major -eq 24 -and $minor -ge 11) -or ($major -ge 26)) {
            return $true
        }
    }
    return $false
}

Require-Command -Name "git" -InstallHint "winget install Git.Git"

if (-not (Get-Command "uv" -ErrorAction SilentlyContinue)) {
    Write-Host (Msg "[BILGI] 'uv' bulunamadi, kuruluyor..." "[INFO] 'uv' not found. Installing uv...") -ForegroundColor Yellow
    irm https://astral.sh/uv/install.ps1 | iex
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
    Require-Command -Name "uv" -InstallHint "winget install astral-sh.uv"
}

New-Item -ItemType Directory -Force -Path $InstallBase | Out-Null

if (Test-Path (Join-Path $RepoDir ".git")) {
    Write-Host (Msg "[1/5] Mevcut kurulum guvenle guncelleniyor (eski videolar ve .env korunur)..." "[1/5] Safely upgrading existing install (preserving videos & .env)...") -ForegroundColor Green
    $legacyEnv = Join-Path $RepoDir ".env"
    $targetEnv = Join-Path $InstallBase ".env"
    if ((Test-Path $legacyEnv) -and -not (Test-Path $targetEnv)) { Copy-Item $legacyEnv $targetEnv -Force }
    $dbPath = Join-Path $InstallBase "knowledge.db"
    if ((Test-Path $dbPath) -or (Test-Path $targetEnv)) {
        $backupDir = Join-Path $InstallBase ("backups\pre-upgrade-" + (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss"))
        New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
        if (Test-Path $dbPath) { Copy-Item $dbPath (Join-Path $backupDir "knowledge.db") -Force }
        foreach ($side in @("knowledge.db-wal", "knowledge.db-shm")) {
            $sidePath = Join-Path $InstallBase $side
            if (Test-Path $sidePath) { Copy-Item $sidePath (Join-Path $backupDir $side) -Force }
        }
        if (Test-Path $targetEnv) { Copy-Item $targetEnv (Join-Path $backupDir ".env") -Force }
    }
    git -C $RepoDir fetch --depth 1 origin main
    git -C $RepoDir reset --hard origin/main
    git -C $RepoDir clean -fd -e ".env"
} else {
    Write-Host (Msg "[1/5] send-to-agent indiriliyor ($RepoDir)..." "[1/5] Cloning send-to-agent into $RepoDir...") -ForegroundColor Green
    git clone --depth 1 $RepoUrl $RepoDir
}

Write-Host ""
Write-Host (Msg "Hangi yapay zeka ajanini kullaniyorsun?" "Which AI coding agent do you use?") -ForegroundColor Cyan
Write-Host (Msg "  1) Antigravity (videoyu dogrudan izler — hizli kurulum)" "  1) Antigravity (native video — fast install)")
Write-Host (Msg "  2) Codex" "  2) Codex")
Write-Host (Msg "  3) Claude Code / Claude Desktop" "  3) Claude Code / Claude Desktop")
Write-Host (Msg "  4) Cursor" "  4) Cursor")
Write-Host (Msg "  5) Birden fazla / Hepsi" "  5) Multiple / All agents")
$agentPick = Read-Host (Msg "Secim [1-5, varsayilan: 1]" "Choose [1-5, default: 1]")
if ([string]::IsNullOrWhiteSpace($agentPick)) { $agentPick = "1" }

$targetClient = switch ($agentPick) {
    "1" { "antigravity" }
    "2" { "codex" }
    "3" { "claude" }
    "4" { "cursor" }
    default { "all" }
}
$installTranscribe = $false
if ($agentPick -ne "1") {
    $whisperAns = Read-Host (Msg "Opsiyonel: Altyazisiz videolar icin lokal Whisper (~90 MB) kurulsun mu? (Altyazilar zaten ucretsiz cekilir) [e/H]" "Optional: Install local faster-whisper (~90 MB) for uncaptioned videos? (Platform subtitles already work at `$0) [y/N]")
    if ($whisperAns -match '^[YyEe]') { $installTranscribe = $true }
}

Write-Host ""
Write-Host (Msg "[2/5] Python MCP sunucu bagimliliklari hizli kuruluyor (uv sync --frozen --no-dev)..." "[2/5] Fast-installing Python MCP dependencies (uv sync --frozen --no-dev)...") -ForegroundColor Green
Push-Location (Join-Path $RepoDir "mcp-server")
try {
    if ($installTranscribe) {
        uv sync --frozen --no-dev --extra transcribe
    } else {
        uv sync --frozen --no-dev
    }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host (Msg "[3/5] Algilanan AI ajanlarina SKILL.md kopyalaniyor..." "[3/5] Installing universal SKILL.md for detected local AI agents...") -ForegroundColor Green
$SkillSrc = Join-Path $RepoDir "skills\send-to-agent\SKILL.md"
$SkillTargets = @(
    @{ Root = (Join-Path $env:USERPROFILE ".gemini\config"); Dest = (Join-Path $env:USERPROFILE ".gemini\config\skills\send-to-agent\SKILL.md"); Label = "Antigravity" },
    @{ Root = (Join-Path $env:USERPROFILE ".codex"); Dest = (Join-Path $env:USERPROFILE ".codex\skills\send-to-agent\SKILL.md"); Label = "Codex" },
    @{ Root = (Join-Path $env:USERPROFILE ".claude"); Dest = (Join-Path $env:USERPROFILE ".claude\skills\send-to-agent\SKILL.md"); Label = "Claude Code" },
    @{ Root = (Join-Path $env:USERPROFILE ".agents"); Dest = (Join-Path $env:USERPROFILE ".agents\skills\send-to-agent\SKILL.md"); Label = "Universal Agents" }
)
foreach ($t in $SkillTargets) {
    if (Test-Path $t.Root) {
        $destDir = Split-Path $t.Dest -Parent
        New-Item -ItemType Directory -Force -Path $destDir | Out-Null
        Copy-Item -Path $SkillSrc -Destination $t.Dest -Force
        Write-Host "  + $($t.Label): $($t.Dest)" -ForegroundColor DarkGreen
    }
}

Write-Host ""
Write-Host (Msg "[4/5] Telefondan 7/24 video yollamak icin istege bagli kisisel Cloudflare Worker (ucretsiz, mevcut sitelerine dokunmaz)..." "[4/5] Optional personal Cloudflare Worker for 24/7 phone sharing (free tier, isolated from existing sites)...") -ForegroundColor Green
if ($DeployCloudflare) {
    $shouldDeploy = $true
} else {
    $deployPrompt = Msg "Kendi Cloudflare hesabina simdi deploy edilsin mi? (Sadece sohbete link yapistiracaksan Enter'a bas) [e/H]" "Deploy your personal Cloudflare Worker inbox now? (Press Enter for local pasted-link mode) [y/N]"
    $deployNow = Read-Host $deployPrompt
    $shouldDeploy = (-not [string]::IsNullOrWhiteSpace($deployNow) -and $deployNow -match '^[YyEe]')
}

if ($shouldDeploy) {
    Require-Command -Name "node" -InstallHint "winget install OpenJS.NodeJS.LTS"
    if (-not (Test-NodeVersionSupported)) {
        $ver = (& node -v 2>$null)
        Write-Host (Msg "[HATA] Node.js surumun ($ver) Cloudflare cf CLI icin eski. Node 22.19+ veya 24.11+ gerekir (winget install OpenJS.NodeJS.LTS)." "[ERROR] Your Node.js version ($ver) is too old for Cloudflare cf CLI. Requires Node 22.19+ or 24.11+.") -ForegroundColor Red
        exit 1
    }
    Push-Location (Join-Path $RepoDir "worker")
    try {
        npm ci --prefer-offline --no-audit --no-fund
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            $whoami = & npx cf auth whoami 2>&1 | Out-String
            $whoamiCode = $LASTEXITCODE
        } finally {
            $ErrorActionPreference = $prevEap
        }
        if ($whoami -match '"authenticated":\s*false' -or $whoamiCode -ne 0) {
            Write-Host (Msg "Tarayicinda Cloudflare giris sayfasi aciliyor..." "Opening Cloudflare sign-in in your browser...") -ForegroundColor Yellow
            npx cf auth login
        }
    } finally {
        Pop-Location
    }
}

Write-Host ""
Write-Host (Msg "[5/5] Kurulum sihirbazi calistiriliyor..." "[5/5] Running setup wizard...") -ForegroundColor Green
$outFileName = if ($isTr) { "ajanina-yolla-android.json" } else { "send-to-agent-android.json" }
$desktopPath = [Environment]::GetFolderPath("Desktop")
$androidOut = if (Test-Path $desktopPath) { Join-Path $desktopPath $outFileName } else { Join-Path $InstallBase $outFileName }

Push-Location (Join-Path $RepoDir "mcp-server")
try {
    $wizardArgs = @("run", "send-to-agent", "setup", "--lang", $lang, "--target-client", $targetClient, "--android-out", $androidOut)
    if ($targetClient -ne "all") {
        $wizardArgs += @("--agent", $targetClient)
    }
    if ($shouldDeploy) {
        $wizardArgs += "--deploy"
    }
    & uv @wizardArgs
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "==================================================" -ForegroundColor Green
Write-Host (Msg "  Kurulum tamamlandi!" "  Installation complete!") -ForegroundColor Green
Write-Host "==================================================" -ForegroundColor Green
Write-Host (Msg "Repo klasoru : $RepoDir" "Repo folder  : $RepoDir")
Write-Host (Msg "Rehber       : https://github.com/ahmetsozerii/send-to-agent/blob/main/docs/setup-guide.tr.md" "Visual guide : https://github.com/ahmetsozerii/send-to-agent/blob/main/docs/setup-guide.md")
Write-Host ""
