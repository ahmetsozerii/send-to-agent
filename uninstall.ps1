#Requires -Version 5.1
<#
.SYNOPSIS
    One-line bilingual uninstaller for send-to-agent v1.9 (1.9.0) (Windows PowerShell).
    Usage:
      irm https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/uninstall.ps1 | iex
#>
param(
    [switch]$KeepData,
    [switch]$DryRun,
    [switch]$DeleteCloudflare,
    [switch]$Yes,
    [ValidateSet("", "tr", "en")]
    [string]$Lang = ""
)

$ErrorActionPreference = "Stop"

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

$InstallBase = Join-Path $env:USERPROFILE ".send-to-agent"
$Targets = New-Object System.Collections.Generic.List[string]

$SkillPaths = @(
    (Join-Path $env:USERPROFILE ".gemini\config\skills\send-to-agent"),
    (Join-Path $env:USERPROFILE ".codex\skills\send-to-agent"),
    (Join-Path $env:USERPROFILE ".claude\skills\send-to-agent"),
    (Join-Path $env:USERPROFILE ".agents\skills\send-to-agent")
)
foreach ($p in $SkillPaths) {
    if (Test-Path $p) { $Targets.Add($p) }
}

if (Test-Path $InstallBase) {
    if ($KeepData) {
        foreach ($sub in @("repo", ".env", "ajanina-yolla-android.json", "send-to-agent-android.json")) {
            $full = Join-Path $InstallBase $sub
            if (Test-Path $full) { $Targets.Add($full) }
        }
        $BackupsRoot = Join-Path $InstallBase "backups"
        if (Test-Path $BackupsRoot) {
            Get-ChildItem -Path $BackupsRoot -Filter ".env" -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object {
                $Targets.Add($_.FullName)
            }
        }
    } else {
        $Targets.Add($InstallBase)
    }
}

Write-Host ""
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host (Msg "  send-to-agent v1.9 — Kaldirma Araci (Windows)" "  send-to-agent v1.9 — Uninstaller (Windows)") -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host ""

if ($Targets.Count -eq 0) {
    Write-Host (Msg "Silinecek lokal send-to-agent dosyasi bulunamadi." "No local send-to-agent files found.") -ForegroundColor Yellow
} else {
    Write-Host (Msg "Kaldirilacak dosya ve klasorler:" "Files and directories to be removed:") -ForegroundColor Yellow
    foreach ($t in $Targets) { Write-Host "  - $t" }
    if ($KeepData) {
        Write-Host ""
        Write-Host (Msg "(-KeepData aktif: SQLite bilgi bankasi ve videolar korunacak.)" "(-KeepData active: SQLite knowledge DB and videos will be preserved.)") -ForegroundColor DarkGray
    }
}

if ($DryRun) {
    Write-Host ""
    Write-Host (Msg "[DRY-RUN] Hicbir dosya silinmedi." "[DRY-RUN] No files were deleted.") -ForegroundColor Green
    exit 0
}

if (-not $Yes -and $Targets.Count -gt 0) {
    $ans = Read-Host (Msg "Yukaridaki dosyalari silmek istiyor musun? [e/H]" "Delete the files above? [y/N]")
    if ($ans -notmatch '^(y|yes|e|evet)$') {
        Write-Host (Msg "Iptal edildi." "Cancelled.")
        exit 0
    }
}

$WorkerDir = Join-Path $InstallBase "repo\worker"
$ShouldDeleteCf = [bool]$DeleteCloudflare
if (-not $ShouldDeleteCf -and -not $Yes -and (Test-Path $WorkerDir)) {
    $cfAns = Read-Host (Msg "Opsiyonel: Cloudflare'daki 'send-to-agent-inbox' Worker ve 'send-to-agent-db' D1 de silinsin mi? (Diger sitelerine dokunmaz) [e/H]" "Optional: Also delete 'send-to-agent-inbox' Worker and 'send-to-agent-db' D1 from Cloudflare? (Never touches other sites) [y/N]")
    if ($cfAns -match '^(y|yes|e|evet)$') { $ShouldDeleteCf = $true }
}

if ($ShouldDeleteCf) {
    if ((Test-Path $WorkerDir) -and (Get-Command "npx" -ErrorAction SilentlyContinue)) {
        Write-Host ""
        Write-Host (Msg "Yalnizca 'send-to-agent-inbox' Worker ve 'send-to-agent-db' D1 siliniyor..." "Deleting ONLY 'send-to-agent-inbox' Worker and 'send-to-agent-db' D1...") -ForegroundColor Yellow
        Push-Location $WorkerDir
        try {
            & npx cf workers delete send-to-agent-inbox
            & npx cf d1 delete send-to-agent-db
        } catch {
            Write-Host (Msg "  (Cloudflare kaynaklari zaten silinmis veya giris yapilmamis olabilir.)" "  (Cloudflare resources may already be deleted or unauthenticated.)") -ForegroundColor DarkGray
        } finally {
            Pop-Location
        }
    } else {
        Write-Host (Msg "Not: Cloudflare panelinden yalnizca 'send-to-agent-inbox' Worker ve 'send-to-agent-db' D1'i silebilirsin." "Note: Delete only 'send-to-agent-inbox' Worker and 'send-to-agent-db' D1 in Cloudflare Dashboard.") -ForegroundColor DarkGray
    }
}

# Automatically remove ONLY 'send-to-agent' from known agent MCP configs (creates .bak backups)
$McpDir = Join-Path $InstallBase "repo\mcp-server"
if ((Test-Path $McpDir) -and (Get-Command "uv" -ErrorAction SilentlyContinue)) {
    Push-Location $McpDir
    try {
        & uv run --no-sync python -c "from pathlib import Path; from send_to_agent.lifecycle import remove_mcp_config_entries; r=remove_mcp_config_entries(Path.home()); [print('  [OK] MCP config cleaned:', p) for p in r['cleaned']]" 2>$null
    } catch {} finally { Pop-Location }
}

foreach ($t in $Targets) {
    try {
        Remove-Item -Path $t -Recurse -Force
        Write-Host "  [OK] $t" -ForegroundColor Green
    } catch {
        Write-Host "  [WARN] $t : $($_.Exception.Message)" -ForegroundColor Yellow
    }
}

Write-Host ""
Write-Host "==================================================" -ForegroundColor Green
Write-Host (Msg "  Tam kaldirma tamamlandi!" "  Full uninstall complete!") -ForegroundColor Green
Write-Host "==================================================" -ForegroundColor Green
if ($isTr) {
    Write-Host "Not: Ajan MCP ayarlarindaki 'send-to-agent' girdileri (.bak yedegiyle) otomatik temizlendi."
    Write-Host "Telefonda 'Ajanina Yolla' PWA yukluyse normal uygulama gibi kaldirabilirsin."
} else {
    Write-Host "Note: 'send-to-agent' entries were automatically cleaned from detected MCP configs (.bak backup saved)."
    Write-Host "If you installed the 'Send to Agent' PWA on your phone, uninstall it like any app."
}
Write-Host ""
