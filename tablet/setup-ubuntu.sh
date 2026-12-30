#!/usr/bin/env bash
# ==============================================================================
# ARTEMIS Pad 7 — Setup Ubuntu ARM64 (proot-distro / Linux headless)
# ==============================================================================
# Instala apenas o essencial para rodar o ARTEMIS no tablet:
# - Python 3.12+, venv, adb, ffmpeg, libs do OpenCV headless
# - NÃO instala Node.js, Angular ou scrcpy (economiza GBs de RAM e espaço)
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT_DIR}"

SKIP_PROMPTS=false
for arg in "$@"; do
    case "${arg}" in
        --skip-prompts) SKIP_PROMPTS=true ;;
    esac
done

BOLD='\033[1m'
GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
NC='\033[0m'

export DEBIAN_FRONTEND=noninteractive

echo -e "${BOLD}${CYAN}==> [Ubuntu ARM64] Instalando pacotes de sistema essenciais...${NC}"
apt-get update -y
apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    git \
    adb \
    ffmpeg \
    python3 \
    python3-venv \
    python3-pip \
    python3-dev \
    build-essential \
    pkg-config \
    libgl1 \
    libglib2.0-0 \
    libgomp1

PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
echo -e "${GREEN}✔ Python ${PY_VER} e ADB ($(adb version | head -n 1)) prontos.${NC}"

echo -e "\n${BOLD}${CYAN}==> Criando ambiente virtual (.venv)...${NC}"
if [ ! -d "${ROOT_DIR}/.venv" ]; then
    python3 -m venv "${ROOT_DIR}/.venv"
fi

# shellcheck disable=SC1091
source "${ROOT_DIR}/.venv/bin/activate"

echo -e "\n${BOLD}${CYAN}==> Instalando dependências Python otimizadas para tablet (ARM64)...${NC}"
pip install --upgrade pip setuptools wheel
pip install --prefer-binary -r "${ROOT_DIR}/tablet/requirements-tablet.txt"
pip install --no-deps --no-build-isolation -e "${ROOT_DIR}/packages/artemis-client" -e "${ROOT_DIR}"

echo -e "\n${BOLD}${CYAN}==> Configurando .env padrão para modo Tablet...${NC}"
if [ ! -f "${ROOT_DIR}/.env" ]; then
    cp "${ROOT_DIR}/.env.example" "${ROOT_DIR}/.env"
    cat >> "${ROOT_DIR}/.env" <<'ENVEOF'

# === Configurações otimizadas para Tablet (Xiaomi / Redmi Pad 7) ===
ARTEMIS_UI_MODE=tablet
ARTEMIS_DISABLE_SCRCPY=true
ARTEMIS_KEEP_DEVICE_AWAKE=false
ENVEOF
    echo -e "${GREEN}✔ Arquivo .env criado com otimizações de tablet.${NC}"
else
    grep -q "^ARTEMIS_UI_MODE=" "${ROOT_DIR}/.env" || echo "ARTEMIS_UI_MODE=tablet" >> "${ROOT_DIR}/.env"
    grep -q "^ARTEMIS_DISABLE_SCRCPY=" "${ROOT_DIR}/.env" || echo "ARTEMIS_DISABLE_SCRCPY=true" >> "${ROOT_DIR}/.env"
    echo -e "${GREEN}✔ Arquivo .env existente preservado.${NC}"
fi

# Verifica se já há chave configurada e oferece configurar interativamente
has_key() {
    grep -Eq "^(GEMINI_API_KEY|GOOGLE_API_KEY|OPEN_ROUTER_API_KEY|OPENROUTER_API_KEY|OPENAI_API_KEY|ANTHROPIC_API_KEY)=.+" "${ROOT_DIR}/.env"
}

if [ "${SKIP_PROMPTS}" = false ] && [ -t 0 ] && ! has_key; then
    echo ""
    echo -e "${BOLD}${YELLOW}Configuração rápida de chave de IA (opcional — você também pode configurar depois pelo painel web):${NC}"
    echo "  1) Google Gemini (GEMINI_API_KEY) — Recomendado para melhor precisão espacial"
    echo "  2) OpenRouter (OPEN_ROUTER_API_KEY)"
    echo "  3) Pular por enquanto (configurar depois no navegador)"
    read -r -p "Escolha [1/2/3]: " key_choice || key_choice="3"
    case "${key_choice}" in
        1)
            read -r -p "Cole sua GEMINI_API_KEY: " user_key
            if [ -n "${user_key}" ]; then
                sed -i "s|^GEMINI_API_KEY=.*|GEMINI_API_KEY=${user_key}|" "${ROOT_DIR}/.env"
                echo -e "${GREEN}✔ GEMINI_API_KEY salva em .env!${NC}"
            fi
            ;;
        2)
            read -r -p "Cole sua OPEN_ROUTER_API_KEY: " user_key
            if [ -n "${user_key}" ]; then
                sed -i "s|^OPEN_ROUTER_API_KEY=.*|OPEN_ROUTER_API_KEY=${user_key}|" "${ROOT_DIR}/.env"
                echo -e "${GREEN}✔ OPEN_ROUTER_API_KEY salva em .env!${NC}"
                echo -e "${YELLOW}Dica: Para usar OpenRouter como provedor padrão, copie tablet/config-openrouter.jsonc para config/artemis.jsonc.${NC}"
            fi
            ;;
        *)
            echo "Ok! Você pode inserir sua chave depois em http://127.0.0.1:8000 na aba Configuração."
            ;;
    esac
fi

echo -e "\n${GREEN}✔ Setup Ubuntu ARM64 concluído com sucesso!${NC}"
