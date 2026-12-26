#!/usr/bin/env bash
# One-line installer for send-to-agent (macOS / Linux).
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/install.sh | bash

set -euo pipefail

REPO_URL="https://github.com/ahmetsozerii/send-to-agent.git"
INSTALL_BASE="${HOME}/.send-to-agent"
REPO_DIR="${INSTALL_BASE}/repo"

printf "\n==============================================\n"
printf "  send-to-agent — One-Line Installer\n"
printf "==============================================\n\n"

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    printf "[MISSING] '%s' is required. Install it first: %s\n" "$1" "$2" >&2
    exit 1
  fi
}

require_cmd git "https://git-scm.com/downloads"
require_cmd node "https://nodejs.org/ (Node.js 22+)"

if ! command -v uv >/dev/null 2>&1; then
  printf "[INFO] 'uv' not found. Installing uv...\n"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="${HOME}/.local/bin:${PATH}"
  require_cmd uv "https://docs.astral.sh/uv/getting-started/installation/"
fi

mkdir -p "${INSTALL_BASE}"

if [ -d "${REPO_DIR}/.git" ]; then
  printf "[1/5] Updating existing repository at %s...\n" "${REPO_DIR}"
  git -C "${REPO_DIR}" pull --ff-only
else
  printf "[1/5] Cloning send-to-agent into %s...\n" "${REPO_DIR}"
  git clone --depth 1 "${REPO_URL}" "${REPO_DIR}"
fi

# Read user prompts from /dev/tty so `curl ... | bash` stays interactive
TTY_IN="/dev/tty"
AGENT_CHOICE="2"
LANG_CHOICE="1"
DEPLOY_NOW="Y"

if [ -r "${TTY_IN}" ]; then
  printf "\nWhich AI agents do you use on this computer?\n"
  printf "  1) Antigravity / Gemini only (native video — fast lightweight install)\n"
  printf "  2) Codex / Claude Code / Cursor / All (includes \$0 local Whisper transcription)\n"
  printf "Choose [1 or 2, default: 2]: "
  read -r AGENT_CHOICE < "${TTY_IN}" || true
  AGENT_CHOICE="${AGENT_CHOICE:-2}"

  printf "\nShortcut language for your phone?\n"
  printf "  1) Turkish ('Ajanina Yolla')\n"
  printf "  2) English ('Send to Agent')\n"
  printf "Choose [1 or 2, default: 1]: "
  read -r LANG_CHOICE < "${TTY_IN}" || true
  LANG_CHOICE="${LANG_CHOICE:-1}"
fi

LANG_CODE="tr"
OUT_FILENAME="ajanina-yolla-android.json"
if [ "${LANG_CHOICE}" = "2" ]; then
  LANG_CODE="en"
  OUT_FILENAME="send-to-agent-android.json"
fi

printf "\n[2/5] Installing Python MCP server dependencies...\n"
(
  cd "${REPO_DIR}/mcp-server"
  if [ "${AGENT_CHOICE}" = "1" ]; then
    uv sync
  else
    uv sync --extra transcribe
  fi
)

printf "\n[3/5] Installing universal SKILL.md for detected local AI agents...\n"
SKILL_SRC="${REPO_DIR}/skills/send-to-agent/SKILL.md"
for pair in \
  "${HOME}/.gemini/config:${HOME}/.gemini/config/skills/send-to-agent/SKILL.md:Antigravity" \
  "${HOME}/.codex:${HOME}/.codex/skills/send-to-agent/SKILL.md:Codex" \
  "${HOME}/.claude:${HOME}/.claude/skills/send-to-agent/SKILL.md:Claude Code"; do
  IFS=":" read -r root_dir dest_file label <<< "${pair}"
  if [ -d "${root_dir}" ]; then
    mkdir -p "$(dirname "${dest_file}")"
    cp "${SKILL_SRC}" "${dest_file}"
    printf "  + Installed skill for %s: %s\n" "${label}" "${dest_file}"
  fi
done

printf "\n[4/5] Preparing your personal Cloudflare Worker (free tier, isolated)...\n"
SHOULD_DEPLOY="yes"
(
  cd "${REPO_DIR}/worker"
  npm install --no-audit --no-fund
)

if [ -r "${TTY_IN}" ]; then
  printf "Deploy your personal Cloudflare Worker inbox now? [Y/n]: "
  read -r DEPLOY_NOW < "${TTY_IN}" || true
  case "${DEPLOY_NOW:-Y}" in
    [Nn]*) SHOULD_DEPLOY="no" ;;
    *) SHOULD_DEPLOY="yes" ;;
  esac
fi

if [ "${SHOULD_DEPLOY}" = "yes" ]; then
  (
    cd "${REPO_DIR}/worker"
    if ! npx cf auth whoami 2>/dev/null | grep -q '"authenticated": true'; then
      printf "Opening Cloudflare sign-in in your browser...\n"
      npx cf auth login
    fi
  )
fi

ANDROID_OUT="${INSTALL_BASE}/${OUT_FILENAME}"
if [ -d "${HOME}/Desktop" ]; then
  ANDROID_OUT="${HOME}/Desktop/${OUT_FILENAME}"
fi

printf "\n[5/5] Running setup wizard & exporting Android HTTP Shortcuts JSON...\n"
(
  cd "${REPO_DIR}/mcp-server"
  if [ -r "${TTY_IN}" ]; then
    if [ "${SHOULD_DEPLOY}" = "yes" ]; then
      uv run send-to-agent setup --deploy --lang "${LANG_CODE}" --android-out "${ANDROID_OUT}" < "${TTY_IN}"
    else
      uv run send-to-agent setup --lang "${LANG_CODE}" --android-out "${ANDROID_OUT}" < "${TTY_IN}"
    fi
  else
    uv run send-to-agent setup --non-interactive --lang "${LANG_CODE}" --android-out "${ANDROID_OUT}"
  fi
)

printf "\n==============================================\n"
printf "  Installation complete!\n"
printf "==============================================\n"
printf "Repo location : %s\n" "${REPO_DIR}"
printf "Phone import  : %s\n" "${ANDROID_OUT}"
printf "Visual guide  : https://github.com/ahmetsozerii/send-to-agent/blob/main/docs/setup-guide.md\n\n"
