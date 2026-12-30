#!/usr/bin/env bash
# ==============================================================================
# ARTEMIS Pad 7 — Trocar, Apagar ou Testar Chave de IA (Rápido, sem reinstalar)
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"

BOLD='\033[1m'
GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

[ -f "${ENV_FILE}" ] || cp "${ROOT_DIR}/.env.example" "${ENV_FILE}"

set_env_var() {
    local key="$1"
    local val="$2"
    python3 - "${ENV_FILE}" "${key}" "${val}" <<'PYEOF'
import sys
from pathlib import Path
p, k, v = Path(sys.argv[1]), sys.argv[2], sys.argv[3].strip()
lines = p.read_text(encoding="utf-8").splitlines()
out, replaced = [], False
for line in lines:
    if line.startswith(f"{k}="):
        out.append(f"{k}={v}")
        replaced = True
    else:
        out.append(line)
if not replaced:
    out.append(f"{k}={v}")
p.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF
}

test_openrouter_key() {
    local key="$1"
    echo -e "${CYAN}Testando chave no OpenRouter...${NC}"
    local code
    code="$(curl -s -o /tmp/or_check.json -w "%{http_code}" \
        -H "Authorization: Bearer ${key}" \
        https://openrouter.ai/api/v1/auth/key || echo "000")"
    if [ "${code}" = "200" ]; then
        echo -e "${GREEN}✔ Chave OpenRouter VÁLIDA e funcionando!${NC}"
    else
        echo -e "${RED}✘ OpenRouter retornou HTTP ${code}:$(cat /tmp/or_check.json 2>/dev/null || true)${NC}"
    fi
    rm -f /tmp/or_check.json
}

echo -e "${BOLD}${CYAN}==================================================${NC}"
echo -e "${BOLD}${CYAN}     ARTEMIS Pad 7 — Gerenciador de Chave de IA   ${NC}"
echo -e "${BOLD}${CYAN}==================================================${NC}"
echo "  1) Trocar chave do OpenRouter (apaga antiga, salva nova e testa)"
echo "  2) Trocar chave do Google Gemini (apaga antiga e ativa perfil Gemini)"
echo "  3) Apagar TODAS as chaves salvas no .env"
echo "  0) Sair"
echo ""
read -r -p "Escolha [0-3]: " opt

case "${opt}" in
    1)
        set_env_var "OPEN_ROUTER_API_KEY" ""
        set_env_var "OPENROUTER_API_KEY" ""
        read -r -p "Cole a NOVA chave do OpenRouter (sk-or-v1-...): " new_key
        if [ -z "${new_key}" ]; then
            echo -e "${YELLOW}Nenhuma chave digitada. A chave antiga foi apagada.${NC}"
            exit 0
        fi
        set_env_var "OPEN_ROUTER_API_KEY" "${new_key}"
        if [ -f "${ROOT_DIR}/tablet/config-openrouter.jsonc" ]; then
            [ -f "${ROOT_DIR}/config/artemis.google.jsonc.bak" ] || cp "${ROOT_DIR}/config/artemis.jsonc" "${ROOT_DIR}/config/artemis.google.jsonc.bak"
            cp "${ROOT_DIR}/tablet/config-openrouter.jsonc" "${ROOT_DIR}/config/artemis.jsonc"
        fi
        echo -e "${GREEN}✔ Nova chave OpenRouter salva em .env!${NC}"
        test_openrouter_key "${new_key}"
        echo -e "${YELLOW}Se o artemis-pad estiver aberto, pare (Ctrl+C) e rode 'artemis-pad' novamente.${NC}"
        ;;
    2)
        set_env_var "GEMINI_API_KEY" ""
        set_env_var "GOOGLE_API_KEY" ""
        read -r -p "Cole a NOVA chave do Google Gemini: " new_key
        if [ -z "${new_key}" ]; then
            echo -e "${YELLOW}Nenhuma chave digitada. A chave antiga foi apagada.${NC}"
            exit 0
        fi
        set_env_var "GEMINI_API_KEY" "${new_key}"
        if [ -f "${ROOT_DIR}/config/artemis.google.jsonc.bak" ]; then
            cp "${ROOT_DIR}/config/artemis.google.jsonc.bak" "${ROOT_DIR}/config/artemis.jsonc"
        fi
        echo -e "${GREEN}✔ Nova chave Gemini salva em .env!${NC}"
        echo -e "${YELLOW}Se o artemis-pad estiver aberto, pare (Ctrl+C) e rode 'artemis-pad' novamente.${NC}"
        ;;
    3)
        for k in GEMINI_API_KEY GOOGLE_API_KEY OPEN_ROUTER_API_KEY OPENROUTER_API_KEY OPENAI_API_KEY ANTHROPIC_API_KEY; do
            set_env_var "${k}" ""
        done
        echo -e "${GREEN}✔ Todas as chaves antigas foram apagadas do .env!${NC}"
        ;;
    *)
        echo "Saindo."
        ;;
esac
