# FiveDays REA ? R39 P0Day

?ltima vers?o (R39 P0Day) ? build completa que voc? abriu: interface desktop (pywebview) com Engine Talking, cat?logo/modelos locais, Agentes (OpenCode Infinite, conversa textual) e o motor Pentest Aut?nomo (R37) de volta.

## O que tem nesta vers?o
- **Corre??o de janela (esta atualiza??o):** bot?es minimizar / maximizar-restaurar / fechar da interface voltaram a funcionar (bridge `window_control` exposto no `brand_runner` para a UI frameless).
- **Agentes (OpenCode Infinite):** cria/gerencia agentes de conversa textual usando os modelos do OpenCode instalado no PC (cat?logo local). Padr?o seguro: somente texto (sem shell/MCP/arquivos/navegador/automa??o).
- **Motor Pentest Aut?nomo (R37):** planejamento por modelo, execu??o determin?stica, valida??o independente/replay, or?amento, timeline, relat?rio e reteste (rotas `/api/pentest/*`). Apenas alvos locais autorizados.
- Base: R37 Pentest Aut?nomo + m?dulo Agentes R39.

## Executar
1. Abra `FiveDays REA - R39 P0Day.exe` (Windows x64). N?o exige Python instalado.
2. Engine Talking / Cat?logo IA: carregar um modelo local `.gguf` (pasta `local-models/`, n?o inclu?da no repo).
3. Aba **Agentes** -> Atualizar modelos -> criar agente -> enviar: `Responda apenas com: OK`.
4. Aba Pentest -> usar alvo local autorizado.

## Agentes / OpenCode
- Detecta o CLI do OpenCode instalado no PC (ex.: `opencode-cli.exe` do OpenCode Desktop / OpenCode Infinite).
- Endpoint local padr?o: `http://127.0.0.1:4096/v1` (loopback). Ajuste na UI se usar outra porta.
- Chave local (se houver): informe na UI; fica s? local, n?o ? publicada.
- Limites de uso do provedor (ex.: "free usage limit") s?o do provedor OpenCode, n?o do FiveDays.

## Estrutura (c?digo-fonte)
- `desktop_runner.py` / `catalog_runner.py` / `brand_runner.py` ? shell desktop + janela nativa (frameless).
- `server.py`, `unified_runner.py`, `local_runner.py` ? servidor local e orquestra??o.
- `static/` ? UI (R35/R38 + m?dulos).
- `agents_opencode.py` ? integra??o Agentes/OpenCode (texto).
- `pentest_*.py`, `security_arsenal.py` ? motor pentest/autorizado.
- `local-models/` (modelos `.gguf` + runtime) e `data/` ficam fora do git (ver `.gitignore`).

## Notas
- N?o duplica pesos de modelos e n?o reinstala/modifica clientes OpenCode existentes.
- Ferramentas/shell/MCP/PC/navegador/automa??o dos agentes: desligados por padr?o.
- Build gerado com PyInstaller (`FiveDays REA - R39 P0Day.spec`).
