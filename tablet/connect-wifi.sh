#!/usr/bin/env bash
# ==============================================================================
# ARTEMIS Pad 7 — Assistente de Pareamento & Conexão ADB por Wi-Fi
# ==============================================================================
# Funciona tanto para:
#   - Controlar o próprio Redmi/Xiaomi Pad 7 (use Tela Dividida!)
#   - Controlar outro celular Android na mesma rede Wi-Fi
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

BOLD='\033[1m'
GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

if ! command -v adb >/dev/null 2>&1; then
    echo -e "${RED}Erro: comando 'adb' não encontrado.${NC}"
    exit 1
fi

adb start-server >/dev/null 2>&1 || true

show_devices() {
    echo -e "\n${BOLD}${CYAN}Dispositivos ADB conectados agora:${NC}"
    adb devices -l
    echo ""
}

pair_and_connect() {
    echo -e "\n${BOLD}${YELLOW}--- Passo 1: Parear com código de 6 dígitos (Android 11+) ---${NC}"
    echo "No aparelho alvo (Pad 7 ou celular):"
    echo "  Configurações > Configurações adicionais > Opções do desenvolvedor"
    echo "  > Depuração por Wi-Fi > Parear dispositivo com código de pareamento"
    echo -e "${YELLOW}IMPORTANTE (se for o próprio Pad 7): abra Configurações e Termux em TELA DIVIDIDA${NC}"
    echo -e "${YELLOW}para o código de 6 dígitos não sumir quando você digitar aqui!${NC}"
    echo ""
    read -r -p "Digite IP:PORTA de PAREAMENTO (ex: 192.168.1.50:37421): " pair_addr
    read -r -p "Digite o CÓDIGO de 6 dígitos: " pair_code

    if [ -z "${pair_addr}" ] || [ -z "${pair_code}" ]; then
        echo -e "${RED}Endereço ou código vazio. Operação cancelada.${NC}"
        return
    fi

    echo -e "\nPareando com ${pair_addr}..."
    if adb pair "${pair_addr}" "${pair_code}"; then
        echo -e "${GREEN}✔ Pareado com sucesso!${NC}"
    else
        echo -e "${RED}✘ Falha ao parear. Verifique se o popup do código ainda estava aberto e na mesma rede Wi-Fi.${NC}"
        return
    fi

    echo -e "\n${BOLD}${YELLOW}--- Passo 2: Conectar na porta principal de Depuração por Wi-Fi ---${NC}"
    echo "Volte 1 tela (em 'Depuração por Wi-Fi') e veja 'Endereço IP e porta'"
    echo "(Atenção: a porta de conexão é DIFERENTE da porta de pareamento!)"
    read -r -p "Digite IP:PORTA de CONEXÃO (ex: 192.168.1.50:41289): " conn_addr
    if [ -n "${conn_addr}" ]; then
        adb connect "${conn_addr}" || true
        show_devices
    fi
}

connect_only() {
    echo -e "\n${BOLD}${CYAN}--- Conectar a dispositivo já pareado ---${NC}"
    read -r -p "Digite IP:PORTA de conexão (ex: 192.168.1.50:41289): " conn_addr
    if [ -n "${conn_addr}" ]; then
        adb connect "${conn_addr}" || true
        show_devices
    fi
}

install_helper() {
    if [ -f "${ROOT_DIR}/.venv/bin/activate" ]; then
        # shellcheck disable=SC1091
        source "${ROOT_DIR}/.venv/bin/activate"
        echo -e "\n${BOLD}${CYAN}Instalando Artemis Accessibility Helper no dispositivo conectado...${NC}"
        artemis helper install || true
    else
        echo -e "${YELLOW}Ambiente .venv não encontrado em ${ROOT_DIR}.${NC}"
    fi
}

while true; do
    echo -e "${BOLD}${CYAN}==================================================${NC}"
    echo -e "${BOLD}${CYAN}    ARTEMIS Pad 7 — Assistente ADB por Wi-Fi      ${NC}"
    echo -e "${BOLD}${CYAN}==================================================${NC}"
    echo "  1) Parear e conectar novo dispositivo (1ª vez — código 6 dígitos)"
    echo "  2) Conectar dispositivo já pareado (IP:PORTA)"
    echo "  3) Ver dispositivos conectados (adb devices)"
    echo "  4) Instalar Artemis Accessibility Helper no dispositivo"
    echo "  5) Reiniciar servidor ADB"
    echo "  0) Sair"
    echo ""
    read -r -p "Escolha uma opção [0-5]: " opt || break
    case "${opt}" in
        1) pair_and_connect ;;
        2) connect_only ;;
        3) show_devices ;;
        4) install_helper ;;
        5)
            adb kill-server || true
            adb start-server || true
            echo -e "${GREEN}✔ Servidor ADB reiniciado.${NC}"
            show_devices
            ;;
        0) break ;;
        *) echo "Opção inválida." ;;
    esac
done
