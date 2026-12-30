# Guia Completo — ARTEMIS no Redmi / Xiaomi Pad 7 (Sem PC)

Esta edição adaptada do **[google/artemis](https://github.com/google/artemis)** foi preparada especialmente para rodar **diretamente em tablets Android ARM64 (como o Redmi / Xiaomi Pad 7 com HyperOS)** usando **Termux + Ubuntu (`proot-distro`)**, sem precisar de computador e sem root.

### O que mudou em relação à versão de PC?
- **Sem Node.js / Angular / `scrcpy`**: remove o build pesado de desktop e usa um **Painel Web leve para toque** (`http://127.0.0.1:8000`) pronto na hora.
- **Dependências enxutas para ARM64**: usa `opencv-python-headless` (wheels pré-compilados) e remove pacotes não utilizados (`scipy`, `matplotlib`, etc.).
- **Pareamento Wi-Fi ADB (`adb pair`) integrado**: permite parear Android 11+ com código de 6 dígitos direto pelo navegador do tablet ou pelo assistente `artemis-wifi`.
- **Compatível com Gemini e OpenRouter**: aceita `GEMINI_API_KEY` e também `OPEN_ROUTER_API_KEY` / `OPENROUTER_API_KEY`.

---

## Passo 1 — Instalar o Termux (Versão Oficial)

> **Importante:** NÃO instale o Termux da Google Play Store (aquela versão está congelada/desatualizada).

Baixe o `.apk` oficial por um destes links:
- **GitHub Releases (recomendado):** https://github.com/termux/termux-app/releases (baixe o arquivo `termux-app_..._arm64-v8a.apk`)
- **F-Droid:** https://f-droid.org/packages/com.termux/

Após instalar, desative a restrição de bateria do Termux no HyperOS:
- **Configurações > Apps > Gerenciar apps > Termux > Economia de bateria > Sem restrições**

---

## Passo 2 — Configurar o HyperOS (Xiaomi / Redmi Pad 7)

Faça isso no aparelho que será controlado (no próprio Pad 7 e/ou no celular Android que você quiser controlar):

1. Vá em **Configurações > Sobre o tablet** e toque **7 vezes** em **Versão do OS** até aparecer *"Você agora é um desenvolvedor"*.
2. Vá em **Configurações > Configurações adicionais > Opções do desenvolvedor** e ative:
   - **Depuração USB**
   - **Instalar via USB** *(para permitir o Artemis Accessibility Helper)*
   - **Depuração USB (Configurações de segurança)** — **OBRIGATÓRIO no Xiaomi/HyperOS** para permitir cliques e digitação simulados via ADB (exige estar logado na Conta Mi).
   - **Depuração por Wi-Fi** (ligue quando estiver conectado ao Wi-Fi).

---

## Passo 3 — Instalar o ARTEMIS Pad 7 com 1 Comando

Abra o **Termux** no seu Pad 7 e cole este comando:

```bash
curl -fsSL https://raw.githubusercontent.com/Chagas74/artemis-pad7/main/tablet/install-termux.sh | bash
```

O instalador vai automaticamente:
1. Instalar `proot-distro`, `git`, `curl` e `android-tools`;
2. Baixar o Ubuntu ARM64 dentro do Termux (sem root);
3. Clonar este repositório e instalar o Python 3.12+ e as dependências enxutas;
4. Criar atalhos diretos no Termux: `artemis-pad`, `artemis-wifi`, `artemis-run`, `artemis-update` e `artemis-shell`.

*(A primeira instalação leva cerca de 5 a 10 minutos dependendo do Wi-Fi. Mantenha o tablet ligado durante o processo.)*

---

## Passo 4 — Abrir o Painel Web para Tablet

No Termux, digite:

```bash
artemis-pad
```

Abra o navegador do seu Pad 7 (Chrome, Brave, etc.) e acesse:

```text
http://127.0.0.1:8000
```

Você verá 3 abas pensadas para tela sensível ao toque:
- **Controlar**: escolher dispositivo, modo **Flash** (rápido) ou **Pro** (com planejamento/verificação), escrever a tarefa e acompanhar em tempo real.
- **Wi-Fi ADB**: parear (6 dígitos) e conectar o tablet ou celular sem cabos.
- **Configuração**: inserir sua chave de IA e ver o diagnóstico do sistema.

---

## Passo 5 — Parear e Conectar via Depuração por Wi-Fi

### Cenário A: Controlar o próprio Pad 7 (use Tela Dividida!)
No Android, o código de pareamento de 6 dígitos fecha automaticamente se você sair da janela de Configurações. Por isso:

1. Coloque o navegador em `http://127.0.0.1:8000` (aba **Wi-Fi ADB**) em **uma metade da tela** (Tela Dividida ou Janela Flutuante do HyperOS).
2. Na **outra metade**, abra **Configurações > Configurações adicionais > Opções do desenvolvedor > Depuração por Wi-Fi**.
3. Toque em **Parear dispositivo com código de pareamento**.
4. Copie o **IP:Porta de pareamento** e o **Código de 6 dígitos** no card **1. Parear** do painel e toque em **Parear Dispositivo**.
5. Volte 1 tela em **Depuração por Wi-Fi** e olhe o **Endereço IP e porta** principal *(a porta muda depois de parear!)*.
6. Digite esse IP e porta no card **2. Conectar** e toque em **Conectar via Wi-Fi**.

Pronto! Seu Pad 7 vai aparecer em **Dispositivos Conectados**.

### Cenário B: Usar o Pad 7 para controlar outro celular Android
1. Conecte o Pad 7 e o celular na **mesma rede Wi-Fi**.
2. No celular, ative **Depuração por Wi-Fi** (e no Xiaomi, *Depuração USB (Config. de segurança)*).
3. No Pad 7, use a aba **Wi-Fi ADB** (ou digite `artemis-wifi` no Termux) para digitar o IP:Porta + código de 6 dígitos do celular e depois conectar na porta principal.

---

## Passo 6 — Configurar a Chave de IA

No painel web (`http://127.0.0.1:8000`), vá na aba **Configuração**:

- **Google Gemini (`GEMINI_API_KEY`) — Recomendado:** melhor precisão de toque visual (suporta o detector espacial nativo do ARTEMIS). Basta colar a chave e clicar em **Salvar no Tablet (.env)**.
- **OpenRouter (`OPEN_ROUTER_API_KEY`):** também funciona! Após salvar a chave na aba Configuração (ou no `.env`), rode uma única vez no Termux para ativar o perfil pronto do OpenRouter:

```bash
artemis-shell
cp tablet/config-openrouter.jsonc config/artemis.jsonc
exit
```

Depois reinicie o `artemis-pad`.

---

## Comandos Rápidos no Termux (Dia a Dia)

| Comando | O que faz |
|---|---|
| `artemis-pad` | Inicia o servidor + Painel Web para Tablet (`http://127.0.0.1:8000`) |
| `artemis-wifi` | Abre o assistente interativo de pareamento e conexão ADB por Wi-Fi |
| `artemis-run "Abra Configurações e veja a bateria"` | Executa uma tarefa direta pela linha de comando |
| `artemis-update` | Baixa atualizações deste repositório do GitHub |
| `artemis-shell` | Entra no Ubuntu com o ambiente virtual `.venv` já ativado |

---

## Solução de Problemas Comuns no HyperOS

- **O ARTEMIS lê a tela mas não consegue clicar:**
  Verifique se **Depuração USB (Configurações de segurança)** está ligada nas Opções do desenvolvedor.
- **Erro ao instalar o Accessibility Helper:**
  Ative **Instalar via USB** nas Opções do desenvolvedor, ou rode `artemis-wifi` → opção `4`.
- **O Termux fecha sozinho em segundo plano:**
  Confira se a economia de bateria do Termux está em **Sem restrições** e trave o app do Termux na tela de aplicativos recentes (ícone de cadeado no HyperOS).
- **A porta da Depuração por Wi-Fi mudou:**
  Sempre que o Wi-Fi reconecta ou o tablet reinicia, o Android gera uma nova porta em *Depuração por Wi-Fi*. Não precisa parear de novo — basta conectar com a nova porta no card **2. Conectar** (ou `artemis-wifi` → opção `2`).
