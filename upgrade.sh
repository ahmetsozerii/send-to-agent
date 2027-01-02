#!/usr/bin/env bash
# One-line data-preserving upgrader for send-to-agent v1.9 (1.9.0) (macOS / Linux).
# Safely upgrades code, dependencies, SKILL.md, and DB schema while preserving ALL
# previously saved videos, transcripts, notes, knowledge.db, and .env credentials.
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/upgrade.sh | bash
# Options:
#   --deploy-cloudflare  Also redeploy the personal Cloudflare Worker (D1 data is preserved)
#   --with-transcribe    Install/keep $0 local faster-whisper extra
#   --lang tr|en         Force Turkish or English output
#   --yes / -y           Non-interactive mode

set -euo pipefail

REPO_URL="https://github.com/ahmetsozerii/send-to-agent.git"
INSTALL_BASE="${HOME}/.send-to-agent"
REPO_DIR="${INSTALL_BASE}/repo"

DEPLOY_CLOUDFLARE="no"
WITH_TRANSCRIBE="auto"
ASSUME_YES="no"
LANG_CODE=""

while [ "$#" -gt 0 ]; do
  case "$1" in
    --deploy-cloudflare) DEPLOY_CLOUDFLARE="yes" ;;
    --with-transcribe) WITH_TRANSCRIBE="yes" ;;
    --no-transcribe) WITH_TRANSCRIBE="no" ;;
    --yes|-y) ASSUME_YES="yes" ;;
    --lang)
      if [ "$#" -lt 2 ]; then printf "Missing value for --lang\n" >&2; exit 1; fi
      shift; LANG_CODE="$1"
      ;;
    *)
      printf "Unknown option: %s\n" "$1" >&2
      exit 1
      ;;
  esac
  shift
done

TTY_IN="/dev/tty"
if [ ! -r "${TTY_IN}" ]; then
  TTY_IN="/dev/stdin"
fi

if [ -z "${LANG_CODE}" ]; then
  if [ "${ASSUME_YES}" = "yes" ] || [ ! -r "/dev/tty" ]; then
    LANG_CODE="tr"
  else
    printf "\nChoose language / Dil secin:\n"
    printf "  1) Turkce\n"
    printf "  2) English\n"
    printf "Secim / Choice [1 veya 2, varsayilan: 1]: "
    read -r lang_pick < "${TTY_IN}" || true
    if [ "${lang_pick:-1}" = "2" ]; then
      LANG_CODE="en"
    else
      LANG_CODE="tr"
    fi
  fi
fi

IS_TR="no"
[ "${LANG_CODE}" = "tr" ] && IS_TR="yes"

msg() {
  if [ "${IS_TR}" = "yes" ]; then printf "%s" "$1"; else printf "%s" "$2"; fi
}

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    printf "%s\n" "$(msg "[EKSIK] '$1' kurulu degil. Kurulum: $2" "[MISSING] '$1' is required. Install: $2")" >&2
    exit 1
  fi
}

require_cmd git "https://git-scm.com/"
require_cmd uv "curl -LsSf https://astral.sh/uv/install.sh | sh"

printf "\n==================================================\n"
printf "  %s\n" "$(msg "send-to-agent v1.9 — Veri Korumali Guncelleme (Upgrade)" "send-to-agent v1.9 — Data-Preserving Upgrade")"
printf "==================================================\n\n"

mkdir -p "${INSTALL_BASE}"

# 1. Preserve legacy repo/.env and back up knowledge.db (+ WAL sidecars) & .env BEFORE touching repo
if [ -f "${REPO_DIR}/.env" ] && [ ! -f "${INSTALL_BASE}/.env" ]; then
  cp "${REPO_DIR}/.env" "${INSTALL_BASE}/.env"
  chmod 600 "${INSTALL_BASE}/.env" 2>/dev/null || true
  printf "  ✓ %s\n" "$(msg "Eski repo/.env guvenle ~/.send-to-agent/.env konumuna tasindi." "Migrated legacy repo/.env to ~/.send-to-agent/.env.")"
fi

STAMP="$(date -u +%Y%m%d-%H%M%S)"
BACKUP_DIR="${INSTALL_BASE}/backups/pre-upgrade-${STAMP}"
if [ -f "${INSTALL_BASE}/knowledge.db" ] || [ -f "${INSTALL_BASE}/.env" ]; then
  mkdir -p "${BACKUP_DIR}"
  [ -f "${INSTALL_BASE}/knowledge.db" ] && cp "${INSTALL_BASE}/knowledge.db" "${BACKUP_DIR}/knowledge.db"
  [ -f "${INSTALL_BASE}/knowledge.db-wal" ] && cp "${INSTALL_BASE}/knowledge.db-wal" "${BACKUP_DIR}/knowledge.db-wal"
  [ -f "${INSTALL_BASE}/knowledge.db-shm" ] && cp "${INSTALL_BASE}/knowledge.db-shm" "${BACKUP_DIR}/knowledge.db-shm"
  if [ -f "${INSTALL_BASE}/.env" ]; then
    cp "${INSTALL_BASE}/.env" "${BACKUP_DIR}/.env"
    chmod 600 "${BACKUP_DIR}/.env" 2>/dev/null || true
  fi
  printf "[1/5] %s (%s)\n" "$(msg "Mevcut videolar, DB ve .env yedeklendi" "Backed up existing DB and .env")" "${BACKUP_DIR}"
else
  printf "[1/5] %s\n" "$(msg "Ilk kurulum veya bos veri dizini algilandi." "Fresh or empty data directory detected.")"
fi

# Detect if faster-whisper was previously installed
if [ "${WITH_TRANSCRIBE}" = "auto" ]; then
  if [ -d "${REPO_DIR}/mcp-server/.venv" ] && (cd "${REPO_DIR}/mcp-server" && uv run --no-sync python -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('faster_whisper') else 1)" 2>/dev/null); then
    WITH_TRANSCRIBE="yes"
  else
    WITH_TRANSCRIBE="no"
  fi
fi

# 2. Cleanly update repo without old conflicts blocking upgrade
printf "[2/5] %s\n" "$(msg "En son surum GitHub'dan cekiliyor (eski surum catismalari otomatik temizlenir)..." "Fetching latest version from GitHub (cleanly resolving old version conflicts)...")"
if [ -d "${REPO_DIR}/.git" ]; then
  git -C "${REPO_DIR}" fetch --depth 1 origin main
  git -C "${REPO_DIR}" reset --hard origin/main
  git -C "${REPO_DIR}" clean -fd -e ".env"
else
  rm -rf "${REPO_DIR}"
  git clone --depth 1 "${REPO_URL}" "${REPO_DIR}"
fi

# 3. Fast pinned sync
printf "[3/5] %s\n" "$(msg "Python MCP bagimliliklari hizli guncelleniyor (uv sync --frozen --no-dev)..." "Updating Python MCP dependencies (uv sync --frozen --no-dev)...")"
(
  cd "${REPO_DIR}/mcp-server"
  if [ "${WITH_TRANSCRIBE}" = "yes" ]; then
    uv sync --frozen --no-dev --extra transcribe
  else
    uv sync --frozen --no-dev
  fi
)

# 4. Run non-destructive SQLite schema migration + update SKILL.md across agents
printf "[4/5] %s\n" "$(msg "Eski videolar yeni semaya aktariliyor ve ajan SKILL.md dosyalari guncelleniyor..." "Migrating existing video DB schema and refreshing agent SKILL.md files...")"
(
  cd "${REPO_DIR}/mcp-server"
  uv run --no-sync send-to-agent upgrade --skip-git --skip-sync --skip-backup --lang "${LANG_CODE}" --yes
)

# 5. Optional Cloudflare Worker upgrade (preserves D1 database & all cloud items)
if [ "${DEPLOY_CLOUDFLARE}" != "yes" ] && [ "${ASSUME_YES}" != "yes" ] && [ -f "${INSTALL_BASE}/.env" ] && grep -q "SEND_TO_AGENT_INBOX_URL=https://" "${INSTALL_BASE}/.env"; then
  printf "\n%s " "$(msg "[5/5] Kisisel Cloudflare Worker'in da yeni surume guncellensin mi? (Mevcut D1 verilerin korunur) [e/H]:" "[5/5] Also upgrade your personal Cloudflare Worker to the latest version? (D1 data is preserved) [y/N]:")"
  read -r cf_ans < "${TTY_IN}" || true
  case "${cf_ans:-n}" in
    y|Y|yes|YES|e|E|evet|EVET) DEPLOY_CLOUDFLARE="yes" ;;
  esac
fi

if [ "${DEPLOY_CLOUDFLARE}" = "yes" ]; then
  printf "[5/5] %s\n" "$(msg "Cloudflare Worker guncelleniyor (D1 verisi korunur)..." "Upgrading Cloudflare Worker (preserving D1 data)...")"
  (
    cd "${REPO_DIR}/worker"
    npm ci --prefer-offline --no-audit --no-fund
    npx cf deploy
  )
else
  printf "[5/5] %s\n" "$(msg "Cloudflare Worker guncellemesi atlandi (istediginde --deploy-cloudflare ile calistirabilirsin)." "Cloudflare Worker upgrade skipped (pass --deploy-cloudflare anytime).")"
fi

printf "\n==================================================\n"
printf "  %s\n" "$(msg "Guncelleme tamamlandi! Tum eski videolarin korundu." "Upgrade complete! All your previous videos are preserved.")"
printf "==================================================\n\n"
