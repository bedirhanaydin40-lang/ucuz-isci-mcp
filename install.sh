#!/usr/bin/env bash
# ucuz-isci MCP'yi Claude Code'a kaydeder.
# Laptop:  anahtarlari ortam degiskeni olarak ver, sonra:  bash install.sh
# Bulut:   ISCI_BULUT=1 bash install.sh   (anahtarlari ag proxy'si ekler; yer tutucu kullanilir)
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
ARGS=()
for v in CEREBRAS_API_KEY ZAI_API_KEY GROQ_API_KEY GEMINI_API_KEY OPENROUTER_API_KEY NVIDIA_API_KEY CLOUDFLARE_API_KEY; do
  val="${!v}"
  if [ -z "$val" ] && [ "${ISCI_BULUT:-0}" = "1" ]; then val="proxy-injected"; fi
  [ -n "$val" ] && ARGS+=(-e "$v=$val")
done
[ -n "$CLOUDFLARE_ACCOUNT_ID" ] && ARGS+=(-e "CLOUDFLARE_ACCOUNT_ID=$CLOUDFLARE_ACCOUNT_ID")
claude mcp remove ucuz-isci --scope user >/dev/null 2>&1 || true
claude mcp add ucuz-isci --scope user "${ARGS[@]}" -- python3 "$DIR/ucuz_isci_mcp.py"
echo "ucuz-isci kuruldu: $((${#ARGS[@]}/2)) degisken."
