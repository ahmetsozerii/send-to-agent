#!/usr/bin/env bash
# One-line bilingual uninstaller for send-to-agent (macOS / Linux).
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/uninstall.sh | bash
# Options:
#   --keep-data          Keep downloaded videos & SQLite knowledge DB
#   --dry-run            Preview what would be removed without deleting anything
#   --delete-cloudflare  Also delete ONLY send-to-agent-inbox Worker & send-to-agent-db D1
#   --yes / -y           Skip confirmation prompts
#   --lang tr|en         Force Turkish or English output

set -euo pipefail

KEEP_DATA="no"
DRY_RUN="no"
DELETE_CLOUDFLARE="no"
ASSUME_YES="no"
LANG_CODE=""

while [ "$#" -gt 0 ]; do
  case "$1" in
    --keep-data) KEEP_DATA="yes" ;;
    --dry-run) DRY_RUN="yes" ;;
    --delete-cloudflare) DELETE_CLOUDFLARE="yes" ;;
    --yes|-y) ASSUME_YES="yes" ;;
    --lang) shift; LANG_CODE="${1:-tr}" ;;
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
if [ "${LANG_CODE}" = "tr" ]; then
  IS_TR="yes"
fi

msg() {
  if [ "${IS_TR}" = "yes" ]; then
    printf "%s" "$1"
  else
    printf "%s" "$2"
  fi
}

INSTALL_BASE="${HOME}/.send-to-agent"
TARGETS=()

for p in \
  "${HOME}/.gemini/config/skills/send-to-agent" \
  "${HOME}/.codex/skills/send-to-agent" \
  "${HOME}/.claude/skills/send-to-agent" \
  "${HOME}/.agents/skills/send-to-agent"; do
  if [ -e "${p}" ] || [ -L "${p}" ]; then
    TARGETS+=("${p}")
  fi
done

if [ -d "${INSTALL_BASE}" ]; then
  if [ "${KEEP_DATA}" = "yes" ]; then
    for sub in \
      "${INSTALL_BASE}/repo" \
      "${INSTALL_BASE}/.env" \
      "${INSTALL_BASE}/ajanina-yolla-android.json" \
      "${INSTALL_BASE}/send-to-agent-android.json"; do
      if [ -e "${sub}" ] || [ -L "${sub}" ]; then
        TARGETS+=("${sub}")
      fi
    done
  else
    TARGETS+=("${INSTALL_BASE}")
  fi
fi

printf "\n==================================================\n"
printf "  %s\n" "$(msg "send-to-agent — Kaldirma Araci" "send-to-agent — Uninstaller")"
printf "==================================================\n\n"

if [ "${#TARGETS[@]}" -eq 0 ]; then
  printf "%s\n" "$(msg "Silinecek lokal send-to-agent dosyasi bulunamadi." "No local send-to-agent files found.")"
else
  printf "%s\n" "$(msg "Kaldirilacak dosya ve klasorler:" "Files and directories to be removed:")"
  for t in "${TARGETS[@]}"; do
    printf "  - %s\n" "${t}"
  done
  if [ "${KEEP_DATA}" = "yes" ]; then
    printf "\n%s\n" "$(msg "(--keep-data aktif: SQLite bilgi bankasi ve videolar korunacak.)" "(--keep-data active: SQLite knowledge DB and videos will be preserved.)")"
  fi
fi

if [ "${DRY_RUN}" = "yes" ]; then
  printf "\n%s\n" "$(msg "[DRY-RUN] Hicbir dosya silinmedi." "[DRY-RUN] No files were deleted.")"
  exit 0
fi

if [ "${ASSUME_YES}" != "yes" ] && [ "${#TARGETS[@]}" -gt 0 ]; then
  printf "\n%s " "$(msg "Yukaridaki dosyalari silmek istiyor musun? [e/H]:" "Delete the files above? [y/N]:")"
  read -r confirm < "${TTY_IN}" || true
  case "${confirm:-n}" in
    y|Y|yes|YES|e|E|evet|EVET) ;;
    *)
      printf "%s\n" "$(msg "Iptal edildi." "Cancelled.")"
      exit 0
      ;;
  esac
fi

# Opt-in isolated Cloudflare deletion (NEVER touches any other Worker/site)
if [ "${DELETE_CLOUDFLARE}" != "yes" ] && [ "${ASSUME_YES}" != "yes" ] && [ -d "${INSTALL_BASE}/repo/worker" ]; then
  printf "\n%s " "$(msg "Opsiyonel: Cloudflare'daki 'send-to-agent-inbox' Worker ve 'send-to-agent-db' D1 de silinsin mi? (Diger sitelerine dokunmaz) [e/H]:" "Optional: Also delete 'send-to-agent-inbox' Worker and 'send-to-agent-db' D1 from Cloudflare? (Never touches other sites) [y/N]:")"
  read -r cf_ans < "${TTY_IN}" || true
  case "${cf_ans:-n}" in
    y|Y|yes|YES|e|E|evet|EVET) DELETE_CLOUDFLARE="yes" ;;
  esac
fi

if [ "${DELETE_CLOUDFLARE}" = "yes" ]; then
  if [ -d "${INSTALL_BASE}/repo/worker" ] && command -v npx >/dev/null 2>&1; then
    printf "\n%s\n" "$(msg "Yalnizca 'send-to-agent-inbox' Worker ve 'send-to-agent-db' D1 siliniyor..." "Deleting ONLY 'send-to-agent-inbox' Worker and 'send-to-agent-db' D1...")"
    (cd "${INSTALL_BASE}/repo/worker" && npx cf workers delete send-to-agent-inbox || true)
    (cd "${INSTALL_BASE}/repo/worker" && npx cf d1 delete send-to-agent-db || true)
  else
    printf "\n%s\n" "$(msg "Not: Cloudflare panelinden yalnizca 'send-to-agent-inbox' Worker ve 'send-to-agent-db' D1'i silebilirsin." "Note: Delete only 'send-to-agent-inbox' Worker and 'send-to-agent-db' D1 in Cloudflare Dashboard.")"
  fi
fi

for t in "${TARGETS[@]}"; do
  rm -rf "${t}"
  printf "  ✓ %s\n" "${t}"
done

printf "\n==================================================\n"
printf "  %s\n" "$(msg "Kaldirma tamamlandi!" "Uninstall complete!")"
printf "==================================================\n"
if [ "${IS_TR}" = "yes" ]; then
  printf "Son adimlar (istege bagli):\n"
  printf "  1. Ajaninin MCP ayar dosyasindaki \"send-to-agent\" blogunu sil.\n"
  printf "  2. Telefonda 'Ajanina Yolla' PWA yukluyse normal uygulama gibi kaldir.\n\n"
else
  printf "Final steps (optional):\n"
  printf "  1. Remove the \"send-to-agent\" entry from your AI agent's MCP config file.\n"
  printf "  2. If you installed the 'Send to Agent' PWA on your phone, uninstall it like any app.\n\n"
fi
