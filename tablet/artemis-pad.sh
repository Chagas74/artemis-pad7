#!/usr/bin/env bash
# ==============================================================================
# ARTEMIS Pad 7 — Launcher do Painel Web Leve para Tablet
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT_DIR}"

HOST="127.0.0.1"
PORT="${PORT:-8000}"

while [ $# -gt 0 ]; do
    case "$1" in
        --lan)
            HOST="0.0.0.0"
            shift
            ;;
        --port)
            PORT="${2:-8000}"
            shift 2
            ;;
        --help|-h)
            echo "Uso: artemis-pad [--port 8000] [--lan]"
            echo "  --port N   Porta do servidor web (padrão: 8000)"
            echo "  --lan      Permite acesso pela rede Wi-Fi local (0.0.0.0)"
            exit 0
            ;;
        *)
            shift
            ;;
    esac
done

if [ ! -d "${ROOT_DIR}/.venv" ]; then
    echo "[Erro] Ambiente virtual .venv não encontrado. Rode: bash tablet/setup-ubuntu.sh"
    exit 1
fi

# shellcheck disable=SC1091
source "${ROOT_DIR}/.venv/bin/activate"

export ARTEMIS_UI_MODE="tablet"
export ARTEMIS_DISABLE_SCRCPY="true"
export ADB_MDNS_OPENSCREEN="1"
export PYTHONUNBUFFERED="1"

# Só inicia o ADB do Ubuntu se o servidor ADB nativo do Termux ainda não estiver ativo na porta 5037
if ! python3 -c "import socket; s=socket.create_connection(('127.0.0.1', 5037), 0.5); s.close()" 2>/dev/null; then
    if command -v adb >/dev/null 2>&1; then
        adb start-server >/dev/null 2>&1 || true
    fi
fi

BOLD='\033[1m'
GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${BOLD}${CYAN}==========================================================${NC}"
echo -e "${BOLD}${CYAN}        ARTEMIS Pad 7 — Painel Tablet Ativo!              ${NC}"
echo -e "${BOLD}${CYAN}==========================================================${NC}"
echo ""
echo -e "  Abra no navegador do Pad 7: ${BOLD}${GREEN}http://127.0.0.1:${PORT}${NC}"
if [ "${HOST}" = "0.0.0.0" ]; then
    echo -e "  Modo LAN ativo (0.0.0.0:${PORT})"
fi
echo -e "  ${YELLOW}Dica:${NC} Use Tela Dividida ou Janela Flutuante no HyperOS para"
echo -e "  parear a Depuração por Wi-Fi sem fechar o código de 6 dígitos!"
echo -e "  Pressione Ctrl+C para encerrar o servidor."
echo ""

exec python -m apps.admin_console.server --host "${HOST}" --port "${PORT}"
