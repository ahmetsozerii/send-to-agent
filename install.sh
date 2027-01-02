#!/usr/bin/env bash
# One-line bilingual installer for send-to-agent v1.9 (1.9.0) (macOS / Linux).
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/install.sh | bash

set -euo pipefail

REPO_URL="https://github.com/ahmetsozerii/send-to-agent.git"
INSTALL_BASE="${HOME}/.send-to-agent"
REPO_DIR="${INSTALL_BASE}/repo"
TTY_IN="/dev/tty"

printf "\n==================================================\n"
printf "  send-to-agent v1.9 — Quick Installer\n"
printf "==================================================\n\n"

LANG_CHOICE="1"
if [ -r "${TTY_IN}" ]; then
  printf "Dil secin / Choose language:\n"
  printf "  1) Turkce\n"
  printf "  2) English\n"
  printf "Secim / Choice [1 or 2, default: 1]: "
  read -r LANG_CHOICE < "${TTY_IN}" || true
  LANG_CHOICE="${LANG_CHOICE:-1}"
fi

IS_TR="yes"
LANG_CODE="tr"
OUT_FILENAME="ajanina-yolla-android.json"
if [ "${LANG_CHOICE}" = "2" ]; then
  IS_TR="no"
  LANG_CODE="en"
  OUT_FILENAME="send-to-agent-android.json"
fi

msg() {
  if [ "${IS_TR}" = "yes" ]; then
    printf "%s" "$1"
  else
    printf "%s" "$2"
  fi
}

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    printf "[MISSING] '%s' is required. Install: %s\n" "$1" "$2" >&2
    exit 1
  fi
}

check_node_version() {
  local raw major minor
  raw="$(node -v 2>/dev/null | sed 's/^v//')"
  major="${raw%%.*}"
  minor="${raw#*.}"
  minor="${minor%%.*}"
  if [ -z "${major}" ] || [ -z "${minor}" ]; then
    return 1
  fi
  if { [ "${major}" -eq 22 ] && [ "${minor}" -ge 19 ]; } || { [ "${major}" -eq 24 ] && [ "${minor}" -ge 11 ]; } || [ "${major}" -ge 26 ]; then
    return 0
  fi
  return 1
}

require_cmd git "https://git-scm.com/downloads"

if ! command -v uv >/dev/null 2>&1; then
  printf "%s\n" "$(msg "[BILGI] 'uv' bulunamadi, kuruluyor..." "[INFO] 'uv' not found. Installing uv...")"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="${HOME}/.local/bin:${PATH}"
  require_cmd uv "https://docs.astral.sh/uv/getting-started/installation/"
fi

mkdir -p "${INSTALL_BASE}"

if [ -d "${REPO_DIR}/.git" ]; then
  printf "%s\n" "$(msg "[1/5] Mevcut kurulum guvenle guncelleniyor (eski videolar ve .env korunur)..." "[1/5] Safely upgrading existing install (preserving videos & .env)...")"
  if [ -f "${REPO_DIR}/.env" ] && [ ! -f "${INSTALL_BASE}/.env" ]; then
    cp "${REPO_DIR}/.env" "${INSTALL_BASE}/.env"
    chmod 600 "${INSTALL_BASE}/.env" 2>/dev/null || true
  fi
  if [ -f "${INSTALL_BASE}/knowledge.db" ] || [ -f "${INSTALL_BASE}/.env" ]; then
    BACKUP_DIR="${INSTALL_BASE}/backups/pre-upgrade-$(date -u +%Y%m%d-%H%M%S)"
    mkdir -p "${BACKUP_DIR}"
    [ -f "${INSTALL_BASE}/knowledge.db" ] && cp "${INSTALL_BASE}/knowledge.db" "${BACKUP_DIR}/knowledge.db"
    [ -f "${INSTALL_BASE}/knowledge.db-wal" ] && cp "${INSTALL_BASE}/knowledge.db-wal" "${BACKUP_DIR}/knowledge.db-wal"
    [ -f "${INSTALL_BASE}/knowledge.db-shm" ] && cp "${INSTALL_BASE}/knowledge.db-shm" "${BACKUP_DIR}/knowledge.db-shm"
    if [ -f "${INSTALL_BASE}/.env" ]; then
      cp "${INSTALL_BASE}/.env" "${BACKUP_DIR}/.env"
      chmod 600 "${BACKUP_DIR}/.env" 2>/dev/null || true
    fi
  fi
  git -C "${REPO_DIR}" fetch --depth 1 origin main
  git -C "${REPO_DIR}" reset --hard origin/main
  git -C "${REPO_DIR}" clean -fd -e ".env"
else
  printf "%s\n" "$(msg "[1/5] send-to-agent indiriliyor (${REPO_DIR})..." "[1/5] Cloning send-to-agent into ${REPO_DIR}...")"
  git clone --depth 1 "${REPO_URL}" "${REPO_DIR}"
fi

AGENT_PICK="1"
if [ -r "${TTY_IN}" ]; then
  printf "\n%s\n" "$(msg "Hangi yapay zeka ajanini kullaniyorsun?" "Which AI coding agent do you use?")"
  printf "  1) %s\n" "$(msg "Antigravity (videoyu dogrudan izler — hizli kurulum)" "Antigravity (native video — fast install)")"
  printf "  2) %s\n" "$(msg "Codex" "Codex")"
  printf "  3) %s\n" "$(msg "Claude Code / Claude Desktop" "Claude Code / Claude Desktop")"
  printf "  4) %s\n" "$(msg "Cursor" "Cursor")"
  printf "  5) %s\n" "$(msg "Birden fazla / Hepsi" "Multiple / All agents")"
  printf "%s: " "$(msg "Secim [1-5, varsayilan: 1]" "Choose [1-5, default: 1]")"
  read -r AGENT_PICK < "${TTY_IN}" || true
  AGENT_PICK="${AGENT_PICK:-1}"
fi

TARGET_CLIENT="all"
case "${AGENT_PICK}" in
  1) TARGET_CLIENT="antigravity" ;;
  2) TARGET_CLIENT="codex" ;;
  3) TARGET_CLIENT="claude" ;;
  4) TARGET_CLIENT="cursor" ;;
  *) TARGET_CLIENT="all" ;;
esac

INSTALL_TRANSCRIBE="no"
for arg in "$@"; do
  if [ "${arg}" = "--with-transcribe" ]; then
    INSTALL_TRANSCRIBE="yes"
  fi
done
if [ "${INSTALL_TRANSCRIBE}" = "no" ] && [ "${AGENT_PICK}" != "1" ] && [ -r "${TTY_IN}" ]; then
  printf "%s: " "$(msg "Opsiyonel: Altyazisiz videolar icin lokal Whisper (~90 MB) kurulsun mu? (Altyazilar zaten ucretsiz cekilir) [e/H]" "Optional: Install local faster-whisper (~90 MB) for uncaptioned videos? (Platform subtitles already work at \$0) [y/N]")"
  read -r WHISPER_ANS < "${TTY_IN}" || true
  case "${WHISPER_ANS:-N}" in
    [YyEe]*) INSTALL_TRANSCRIBE="yes" ;;
  esac
fi

printf "\n%s\n" "$(msg "[2/5] Python MCP sunucu bagimliliklari hizli kuruluyor (uv sync --frozen --no-dev)..." "[2/5] Fast-installing Python MCP dependencies (uv sync --frozen --no-dev)...")"
(
  cd "${REPO_DIR}/mcp-server"
  if [ "${INSTALL_TRANSCRIBE}" = "yes" ]; then
    uv sync --frozen --no-dev --extra transcribe
  else
    uv sync --frozen --no-dev
  fi
)

printf "\n%s\n" "$(msg "[3/5] Algilanan AI ajanlarina SKILL.md kopyalaniyor..." "[3/5] Installing universal SKILL.md for detected local AI agents...")"
SKILL_SRC="${REPO_DIR}/skills/send-to-agent/SKILL.md"
for pair in \
  "${HOME}/.gemini/config:${HOME}/.gemini/config/skills/send-to-agent/SKILL.md:Antigravity" \
  "${HOME}/.codex:${HOME}/.codex/skills/send-to-agent/SKILL.md:Codex" \
  "${HOME}/.claude:${HOME}/.claude/skills/send-to-agent/SKILL.md:Claude Code" \
  "${HOME}/.agents:${HOME}/.agents/skills/send-to-agent/SKILL.md:Universal Agents"; do
  IFS=":" read -r root_dir dest_file label <<< "${pair}"
  if [ -d "${root_dir}" ]; then
    mkdir -p "$(dirname "${dest_file}")"
    cp "${SKILL_SRC}" "${dest_file}"
    printf "  + %s: %s\n" "${label}" "${dest_file}"
  fi
done

printf "\n%s\n" "$(msg "[4/5] Telefondan 7/24 video yollamak icin istege bagli kisisel Cloudflare Worker (ucretsiz, izole)..." "[4/5] Optional personal Cloudflare Worker for 24/7 phone sharing (free tier, isolated)...")"
SHOULD_DEPLOY="no"
for arg in "$@"; do
  if [ "${arg}" = "--deploy-cloudflare" ]; then
    SHOULD_DEPLOY="yes"
  fi
done
if [ "${SHOULD_DEPLOY}" = "no" ] && [ -r "${TTY_IN}" ]; then
  printf "%s: " "$(msg "Kendi Cloudflare hesabina simdi deploy edilsin mi? (Sadece link yapistiracaksan Enter'a bas) [e/H]" "Deploy your personal Cloudflare Worker inbox now? (Press Enter for local pasted-link mode) [y/N]")"
  read -r DEPLOY_NOW < "${TTY_IN}" || true
  case "${DEPLOY_NOW:-N}" in
    [YyEe]*) SHOULD_DEPLOY="yes" ;;
    *) SHOULD_DEPLOY="no" ;;
  esac
fi

if [ "${SHOULD_DEPLOY}" = "yes" ]; then
  require_cmd node "https://nodejs.org/ (Node.js 22.19+ or 24.11+)"
  if ! check_node_version; then
    printf "%s\n" "$(msg "[HATA] Node.js surumun Cloudflare cf CLI icin eski. Node 22.19+ veya 24.11+ gerekir." "[ERROR] Node.js version is too old for Cloudflare cf CLI. Requires Node 22.19+ or 24.11+.")" >&2
    exit 1
  fi
  (
    cd "${REPO_DIR}/worker"
    npm ci --prefer-offline --no-audit --no-fund
    if ! npx cf auth whoami 2>/dev/null | grep -q '"authenticated": true'; then
      printf "%s\n" "$(msg "Tarayicinda Cloudflare giris sayfasi aciliyor..." "Opening Cloudflare sign-in in your browser...")"
      npx cf auth login
    fi
  )
fi

ANDROID_OUT="${INSTALL_BASE}/${OUT_FILENAME}"
if [ -d "${HOME}/Desktop" ]; then
  ANDROID_OUT="${HOME}/Desktop/${OUT_FILENAME}"
fi

printf "\n%s\n" "$(msg "[5/5] Kurulum sihirbazi calistiriliyor..." "[5/5] Running setup wizard...")"
(
  cd "${REPO_DIR}/mcp-server"
  EXTRA_AGENT_ARGS=()
  if [ "${TARGET_CLIENT}" != "all" ]; then
    EXTRA_AGENT_ARGS=(--agent "${TARGET_CLIENT}")
  fi
  if [ -r "${TTY_IN}" ]; then
    if [ "${SHOULD_DEPLOY}" = "yes" ]; then
      uv run --no-sync send-to-agent setup --deploy --lang "${LANG_CODE}" --target-client "${TARGET_CLIENT}" ${EXTRA_AGENT_ARGS[@]+"${EXTRA_AGENT_ARGS[@]}"} --android-out "${ANDROID_OUT}" < "${TTY_IN}"
    else
      uv run --no-sync send-to-agent setup --lang "${LANG_CODE}" --target-client "${TARGET_CLIENT}" ${EXTRA_AGENT_ARGS[@]+"${EXTRA_AGENT_ARGS[@]}"} --android-out "${ANDROID_OUT}" < "${TTY_IN}"
    fi
  else
    uv run --no-sync send-to-agent setup --non-interactive --lang "${LANG_CODE}" --target-client "${TARGET_CLIENT}" ${EXTRA_AGENT_ARGS[@]+"${EXTRA_AGENT_ARGS[@]}"} --android-out "${ANDROID_OUT}"
  fi
)

printf "\n==================================================\n"
printf "  %s\n" "$(msg "Kurulum tamamlandi!" "Installation complete!")"
printf "==================================================\n"
printf "Repo   : %s\n" "${REPO_DIR}"
if [ "${IS_TR}" = "yes" ]; then
  printf "Rehber : https://github.com/ahmetsozerii/send-to-agent/blob/main/docs/setup-guide.tr.md\n\n"
else
  printf "Guide  : https://github.com/ahmetsozerii/send-to-agent/blob/main/docs/setup-guide.md\n\n"
fi
