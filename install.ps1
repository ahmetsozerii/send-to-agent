#Requires -Version 5.1
<#
.SYNOPSIS
    One-line installer for send-to-agent (Windows PowerShell).
    Usage:
      irm https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/install.ps1 | iex
#>

$ErrorActionPreference = "Stop"

$RepoUrl = "https://github.com/ahmetsozerii/send-to-agent.git"
$InstallBase = Join-Path $env:USERPROFILE ".send-to-agent"
$RepoDir = Join-Path $InstallBase "repo"

Write-Host ""
Write-Host "==============================================" -ForegroundColor Cyan
Write-Host "  send-to-agent — One-Line Installer (Windows)" -ForegroundColor Cyan
Write-Host "==============================================" -ForegroundColor Cyan
Write-Host ""

function Require-Command {
    param(
        [string]$Name,
        [string]$InstallHint
    )
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        Write-Host "[MISSING] '$Name' is required." -ForegroundColor Red
        Write-Host "Install it first: $InstallHint" -ForegroundColor Yellow
        exit 1
    }
}

Require-Command -Name "git" -InstallHint "winget install Git.Git"
Require-Command -Name "node" -InstallHint "winget install OpenJS.NodeJS.LTS"

if (-not (Get-Command "uv" -ErrorAction SilentlyContinue)) {
    Write-Host "[INFO] 'uv' not found. Installing uv (Astral Python package manager)..." -ForegroundColor Yellow
    irm https://astral.sh/uv/install.ps1 | iex
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
    Require-Command -Name "uv" -InstallHint "https://docs.astral.sh/uv/getting-started/installation/"
}

New-Item -ItemType Directory -Force -Path $InstallBase | Out-Null

if (Test-Path (Join-Path $RepoDir ".git")) {
    Write-Host "[1/5] Updating existing repository at $RepoDir..." -ForegroundColor Green
    git -C $RepoDir pull --ff-only
} else {
    Write-Host "[1/5] Cloning send-to-agent into $RepoDir..." -ForegroundColor Green
    git clone --depth 1 $RepoUrl $RepoDir
}

Write-Host ""
Write-Host "Which AI agents do you use on this computer?" -ForegroundColor Cyan
Write-Host "  1) Antigravity / Gemini only (native video — fast lightweight install)"
Write-Host "  2) Codex / Claude Code / Cursor / All (includes `$0 local Whisper transcription)"
$agentChoice = Read-Host "Choose [1 or 2, default: 2]"
if ([string]::IsNullOrWhiteSpace($agentChoice)) { $agentChoice = "2" }

Write-Host ""
Write-Host "Shortcut language for your phone?" -ForegroundColor Cyan
Write-Host "  1) Turkish ('Ajanina Yolla')"
Write-Host "  2) English ('Send to Agent')"
$langChoice = Read-Host "Choose [1 or 2, default: 1]"
$lang = if ($langChoice -eq "2") { "en" } else { "tr" }

Write-Host ""
Write-Host "[2/5] Installing Python MCP server dependencies..." -ForegroundColor Green
Push-Location (Join-Path $RepoDir "mcp-server")
try {
    if ($agentChoice -eq "1") {
        uv sync
    } else {
        uv sync --extra transcribe
    }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "[3/5] Installing universal SKILL.md for detected local AI agents..." -ForegroundColor Green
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
        Write-Host "  + Installed skill for $($t.Label): $($t.Dest)" -ForegroundColor DarkGreen
    }
}

Write-Host ""
Write-Host "[4/5] Preparing your personal Cloudflare Worker (free tier, isolated from existing sites)..." -ForegroundColor Green
Push-Location (Join-Path $RepoDir "worker")
try {
    npm install --no-audit --no-fund
    $deployNow = Read-Host "Deploy your personal Cloudflare Worker inbox now? [Y/n]"
    $shouldDeploy = ([string]::IsNullOrWhiteSpace($deployNow) -or $deployNow -match '^[YyEe]')
    if ($shouldDeploy) {
        $whoami = npx cf auth whoami 2>&1 | Out-String
        if ($whoami -match '"authenticated":\s*false' -or $LASTEXITCODE -ne 0) {
            Write-Host "Opening Cloudflare sign-in in your browser..." -ForegroundColor Yellow
            npx cf auth login
        }
    }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "[5/5] Running setup wizard & exporting Android HTTP Shortcuts JSON..." -ForegroundColor Green
$outFileName = if ($lang -eq "tr") { "ajanina-yolla-android.json" } else { "send-to-agent-android.json" }
$desktopPath = [Environment]::GetFolderPath("Desktop")
$androidOut = if (Test-Path $desktopPath) { Join-Path $desktopPath $outFileName } else { Join-Path $InstallBase $outFileName }

Push-Location (Join-Path $RepoDir "mcp-server")
try {
    if ($shouldDeploy) {
        uv run send-to-agent setup --deploy --lang $lang --android-out $androidOut
    } else {
        uv run send-to-agent setup --lang $lang --android-out $androidOut
    }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "==============================================" -ForegroundColor Green
Write-Host "  Installation complete!" -ForegroundColor Green
Write-Host "==============================================" -ForegroundColor Green
Write-Host "Repo location : $RepoDir"
Write-Host "Phone import  : $androidOut"
Write-Host "Visual guide  : https://github.com/ahmetsozerii/send-to-agent/blob/main/docs/setup-guide.tr.md"
Write-Host ""
