#!/usr/bin/env bash
# ==============================================================================
# ARTEMIS Pad 7 — Instalador Automático para Termux (Xiaomi / Redmi Pad 7)
# ==============================================================================
# Execute no Termux (instalado via F-Droid ou GitHub — NÃO use a versão antiga da Play Store):
#
#   curl -fsSL https://raw.githubusercontent.com/Chagas74/artemis-pad7/main/tablet/install-termux.sh | bash
#
# O que este script faz:
#   1. Instala proot-distro, git, curl e android-tools no Termux
#   2. Instala Ubuntu ARM64 dentro do Termux (sem precisar de root!)
#   3. Clona Chagas74/artemis-pad7 e instala Python 3.12 + dependências enxutas (sem Node/Angular/scrcpy)
#   4. Cria atalhos diretos no Termux: artemis-pad, artemis-wifi, artemis-run, artemis-shell, artemis-update
# ==============================================================================

set -euo pipefail

REPO_URL="${ARTEMIS_REPO_URL:-https://github.com/Chagas74/artemis-pad7.git}"
REPO_BRANCH="${ARTEMIS_REPO_BRANCH:-main}"
UBUNTU_DIR="/root/artemis-pad7"

BOLD='\033[1m'
GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${BOLD}${CYAN}"
echo "=========================================================="
echo "      ARTEMIS Pad 7 — Instalador para Termux (ARM64)      "
echo "=========================================================="
echo -e "${NC}"

if [ -z "${PREFIX:-}" ] || [[ "${PREFIX}" != *"com.termux"* ]]; then
    echo -e "${YELLOW}[Aviso] Este script foi feito para rodar dentro do Termux no Android.${NC}"
    echo "Se você está em um Linux/Ubuntu normal, rode diretamente: bash tablet/setup-ubuntu.sh"
    exit 1
fi

# Evita que o HyperOS suspenda a instalação se a tela apagar
if command -v termux-wake-lock >/dev/null 2>&1; then
    termux-wake-lock || true
    echo -e "${GREEN}✔ Wake-lock ativado para evitar suspensão durante a instalação.${NC}"
fi

echo -e "\n${BOLD}[1/5] Atualizando pacotes base do Termux...${NC}"
yes | pkg update -y || pkg update -y
pkg install -y proot-distro git curl android-tools

echo -e "\n${BOLD}[2/5] Preparando ambiente Ubuntu ARM64 (proot-distro)...${NC}"
if proot-distro list 2>/dev/null | grep -E "ubuntu.*installed" >/dev/null 2>&1; then
    echo -e "${GREEN}✔ Ubuntu já está instalado no proot-distro.${NC}"
else
    echo "Baixando e instalando Ubuntu ARM64 (pode levar 1-3 minutos)..."
    proot-distro install ubuntu
fi

echo -e "\n${BOLD}[3/5] Baixando/atualizando Chagas74/artemis-pad7 dentro do Ubuntu...${NC}"
proot-distro login ubuntu -- bash -lc "
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
if ! command -v git >/dev/null 2>&1; then
    apt-get update -y && apt-get install -y git ca-certificates curl
fi
if [ -d '${UBUNTU_DIR}/.git' ]; then
    echo 'Atualizando repositório existente em ${UBUNTU_DIR}...'
    cd '${UBUNTU_DIR}'
    git fetch origin '${REPO_BRANCH}'
    git checkout '${REPO_BRANCH}'
    git pull --ff-only origin '${REPO_BRANCH}' || true
else
    git clone --depth 1 --branch '${REPO_BRANCH}' '${REPO_URL}' '${UBUNTU_DIR}'
fi
chmod +x '${UBUNTU_DIR}'/tablet/*.sh
"

echo -e "\n${BOLD}[4/5] Instalando dependências enxutas do ARTEMIS no Ubuntu ARM64...${NC}"
proot-distro login ubuntu -- bash -lc "cd '${UBUNTU_DIR}' && bash tablet/setup-ubuntu.sh"

echo -e "\n${BOLD}[5/5] Criando atalhos rápidos no Termux (${PREFIX}/bin)...${NC}"

cat > "${PREFIX}/bin/artemis-pad" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
set -e
if command -v termux-wake-lock >/dev/null 2>&1; then
    termux-wake-lock || true
fi
# Inicia o servidor ADB nativo do Termux (com suporte real a mDNS OpenScreen fora do proot)
if command -v adb >/dev/null 2>&1; then
    export ADB_MDNS_OPENSCREEN=1
    adb start-server >/dev/null 2>&1 || true
fi
exec proot-distro login ubuntu -- bash -lc 'cd ${UBUNTU_DIR} && exec bash tablet/artemis-pad.sh "\$@"' artemis-pad "\$@"
EOF

cat > "${PREFIX}/bin/artemis-wifi" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
set -e
exec proot-distro login ubuntu -- bash -lc 'cd ${UBUNTU_DIR} && exec bash tablet/connect-wifi.sh "\$@"' artemis-wifi "\$@"
EOF

cat > "${PREFIX}/bin/artemis-run" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
set -e
if [ \$# -eq 0 ]; then
    echo "Uso: artemis-run \"Sua instrução em linguagem natural\" [--profile flash|pro]"
    exit 1
fi
exec proot-distro login ubuntu -- bash -lc 'cd ${UBUNTU_DIR} && source .venv/bin/activate && export ARTEMIS_DISABLE_SCRCPY=true && exec artemis run "\$@"' artemis-run "\$@"
EOF

cat > "${PREFIX}/bin/artemis-shell" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
exec proot-distro login ubuntu -- bash -lc 'cd ${UBUNTU_DIR} && source .venv/bin/activate && exec bash'
EOF

cat > "${PREFIX}/bin/artemis-update" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
set -e
exec proot-distro login ubuntu -- bash -lc 'cd ${UBUNTU_DIR} && git pull --ff-only && bash tablet/setup-ubuntu.sh --skip-prompts'
EOF

cat > "${PREFIX}/bin/artemis-key" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
set -e
exec proot-distro login ubuntu -- bash -lc 'cd ${UBUNTU_DIR} && exec bash tablet/set-key.sh'
EOF

chmod +x \
    "${PREFIX}/bin/artemis-pad" \
    "${PREFIX}/bin/artemis-wifi" \
    "${PREFIX}/bin/artemis-run" \
    "${PREFIX}/bin/artemis-shell" \
    "${PREFIX}/bin/artemis-update" \
    "${PREFIX}/bin/artemis-key"

echo -e "\n${BOLD}${GREEN}==========================================================${NC}"
echo -e "${BOLD}${GREEN}   ✔ ARTEMIS Pad 7 instalado com sucesso!${NC}"
echo -e "${BOLD}${GREEN}==========================================================${NC}"
echo ""
echo -e "Comandos prontos direto no Termux:"
echo -e "  ${CYAN}artemis-pad${NC}     → Abre o Painel Web para Tablet em ${BOLD}http://127.0.0.1:8000${NC}"
echo -e "  ${CYAN}artemis-wifi${NC}    → Assistente para parear/conectar via Depuração por Wi-Fi"
echo -e "  ${CYAN}artemis-key${NC}     → Trocar, apagar ou testar sua chave de IA (OpenRouter/Gemini)"
echo -e "  ${CYAN}artemis-run${NC}     → Executa uma tarefa direta pelo terminal"
echo -e "  ${CYAN}artemis-update${NC}  → Atualiza o ARTEMIS Pad 7 pelo GitHub"
echo -e "  ${CYAN}artemis-shell${NC}   → Abre o shell Ubuntu na pasta do projeto"
echo ""
echo -e "${YELLOW}Próximo passo recomendado:${NC}"
echo "  1. Ative Depuração por Wi-Fi + Depuração USB (Config. de segurança) no HyperOS"
echo "  2. Rode: artemis-pad"
echo "  3. Abra http://127.0.0.1:8000 no navegador do Pad 7 (ideal em Tela Dividida para parear!)"
echo ""
