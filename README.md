# FiveDays REA ? Community Preview 0.2.7 (R39 P0Day)

Pr?via Community atualizada com a base R39 P0Day. **N?o ? a edi??o privada completa**. N?o inclui pesos treinados privados, dados, credenciais, hist?rico privado, modelos ou runtime do computador do mantenedor.

## Atualizacao 0.2.7
- Corrigido: botoes minimizar / maximizar-restaurar / fechar da janela (bridge `window_control` no `brand_runner.py`).
- Mantem: Agentes OpenCode (texto), Engine Talking, Pentest Autonomo, catalogo/RAM.

## Baixar

- **EXE (aplicativo):** `FiveDays Community Preview.exe` nesta pasta/tag.
- **Setup (instala??o limpa, 0.2.4-r1):** [FiveDays Community Setup.exe](https://github.com/vhdepaula062-ai/FiveDays-REA-Community-Preview/raw/refs/heads/main/FiveDays%20Community%20Setup.exe)

## Atualiza??o para quem j? est? no 0.2.4+

1. Abra o FiveDays.
2. Na Home, clique **Verificar**.
3. Se aparecer atualiza??o para 0.2.7, clique **Atualizar agora**.
4. O app baixa o EXE oficial da tag, valida SHA-256 e aplica a atualiza??o.

Manifesto de atualiza??o: `update-manifest.json` (main).

## O que muda no 0.2.6 (R39 P0Day)

- **Pentest autom?tico (alvos autorizados):** ao rodar, seleciona automaticamente um modelo de IA de apoio (prioriza modelo local FiveDays/ativo; voc? pode trocar). Consentimento pr?-marcado para fluxo r?pido; desmarque para bloquear execu??o. Sem confirma??es redundantes.
- **Engine Talking:** cat?logo local real (GGUFs em `local-models`), sele??o chat x embedding, carregar/descarregar/atualizar, RAM total/usada/dispon?vel/prioridade.
- **Agentes:** integra??o OpenCode CLI detectada localmente (quando OpenCode estiver instalado). Sem execu??o autom?tica.
- **Modelos no Pentest:** sele??o livre de modelos dispon?veis (locais detectados + OpenCode detectado) para planejamento/valida??o.
- **Corre??es:** CSP/local fetch da UI, bloqueio falso "seletor BYET", thinking n?o bloqueante quando o modelo n?o declara n?veis.

## Modelos locais

Os modelos GGUF n?o s?o inclu?dos no reposit?rio. Coloque modelos em `local-models/models` (ou caminho configurado pelo app) e runtime em `local-models/runtime` quando aplic?vel. Veja [MODELOS.md](MODELOS.md).

## Avisos

- Ferramentas de pentest/seguran?a s?o para uso autorizado/ambientes pr?prios.
- OpenCode e modelos externos dependem do que estiver instalado/configurado na m?quina do usu?rio.
- O EXE ? grande (build PyInstaller). Windows/SmartScreen pode exigir confirma??o por falta de assinatura comercial.

## Fonte

C?digo-fonte desta pr?via est? neste reposit?rio. M?dulos privados, dados, credenciais e pesos privados n?o s?o distribu?dos.

SHA-256 do `FiveDays Community Preview.exe` (0.2.6): ver `update-manifest.json` / `setup-manifest.json`.
