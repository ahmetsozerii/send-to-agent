#Requires -Version 5.1
<#
.SYNOPSIS
    One-line bilingual installer for send-to-agent (Windows PowerShell).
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
Write-Host "  send-to-agent — Quick Installer (Windows)" -ForegroundColor Cyan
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
    Write-Host (Msg "[1/5] Mevcut repo guncelleniyor ($RepoDir)..." "[1/5] Updating existing repository at $RepoDir...") -ForegroundColor Green
    git -C $RepoDir pull --ff-only
} else {
    Write-Host (Msg "[1/5] send-to-agent indiriliyor ($RepoDir)..." "[1/5] Cloning send-to-agent into $RepoDir...") -ForegroundColor Green
    git clone --depth 1 $RepoUrl $RepoDir
}

Write-Host ""
Write-Host (Msg "Hangi yapay zeka ajanini kullaniyorsun?" "Which AI coding agent do you use?") -ForegroundColor Cyan
Write-Host (Msg "  1) Antigravity (videoyu dogrudan izler — hafif kurulum)" "  1) Antigravity (native video — lightweight install)")
Write-Host (Msg "  2) Codex (`$0 lokal Whisper ses transkripti ile)" "  2) Codex (includes `$0 local Whisper transcription)")
Write-Host (Msg "  3) Claude Code / Claude Desktop (`$0 lokal Whisper ile)" "  3) Claude Code / Claude Desktop (includes `$0 local Whisper)")
Write-Host (Msg "  4) Cursor (`$0 lokal Whisper ile)" "  4) Cursor (includes `$0 local Whisper)")
Write-Host (Msg "  5) Birden fazla / Hepsi (`$0 lokal Whisper ile)" "  5) Multiple / All agents (includes `$0 local Whisper)")
$agentPick = Read-Host (Msg "Secim [1-5, varsayilan: 5]" "Choose [1-5, default: 5]")
if ([string]::IsNullOrWhiteSpace($agentPick)) { $agentPick = "5" }

$targetClient = switch ($agentPick) {
    "1" { "antigravity" }
    "2" { "codex" }
    "3" { "claude" }
    "4" { "cursor" }
    default { "all" }
}
$installTranscribe = ($agentPick -ne "1")

Write-Host ""
Write-Host (Msg "[2/5] Python MCP sunucu bagimliliklari kuruluyor..." "[2/5] Installing Python MCP server dependencies...") -ForegroundColor Green
Push-Location (Join-Path $RepoDir "mcp-server")
try {
    if ($installTranscribe) {
        uv sync --extra transcribe
    } else {
        uv sync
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
    @{ Root = (Join-Path $env:USERPROFILE ".claude"); Dest = (Join-Path $env:USERPROFILE ".claude\skills\send-to-agent\SKILL.md"); Label = "Claude Code" }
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
        npm ci --no-audit --no-fund
        $whoami = npx cf auth whoami 2>&1 | Out-String
        if ($whoami -match '"authenticated":\s*false' -or $LASTEXITCODE -ne 0) {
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
