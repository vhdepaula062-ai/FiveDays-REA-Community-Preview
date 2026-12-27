# FiveDays REA ? Community Preview 0.2.5 (R39 P0Day)

Pr?via Community atualizada com a base R39 P0Day: Engine Talking local real, corre??es de cat?logo/RAM, agentes OpenCode (CLI, quando instalado) e sele??o livre de modelos no Pentest. **N?o ? a edi??o privada completa**. N?o inclui pesos treinados privados, dados, credenciais, hist?rico privado, modelos ou runtime do computador do mantenedor.

## Baixar

- **EXE (aplicativo):** `FiveDays Community Preview.exe` nesta pasta/tag.
- **Setup anterior (0.2.4-r1, ainda v?lido para instala??o limpa):** [FiveDays Community Setup.exe](https://github.com/vhdepaula062-ai/FiveDays-REA-Community-Preview/raw/refs/heads/main/FiveDays%20Community%20Setup.exe)

## Atualiza??o para quem j? est? no 0.2.4

1. Abra o FiveDays 0.2.4.
2. Na Home, clique **Verificar**.
3. Se aparecer atualiza??o para 0.2.5, clique **Atualizar agora**.
4. O app baixa o EXE oficial da tag, valida SHA-256 e aplica a atualiza??o.

Manifesto de atualiza??o: `update-manifest.json` (main). O instalador 0.2.4-r1 continua dispon?vel para instala??o limpa.

## O que muda no 0.2.5 (R39 P0Day)

- **Engine Talking:** cat?logo local real (GGUFs em `local-models`), sele??o chat x embedding, carregar/descarregar/atualizar, RAM total/usada/dispon?vel/prioridade.
- **Agentes:** integra??o OpenCode CLI detectada localmente (quando OpenCode estiver instalado). Sem execu??o autom?tica.
- **Pentest:** sele??o livre de modelos dispon?veis (locais detectados + OpenCode detectado) para planejamento/valida??o; automa??o de pentest continua desativada por padr?o.
- **Corre??es:** CSP/local fetch da UI, bloqueio falso ?seletor BYET?, thinking n?o bloqueante quando o modelo n?o declara n?veis.

## Modelos locais

Os modelos GGUF n?o s?o inclu?dos no reposit?rio. Coloque modelos em `local-models/models` (ou caminho configurado pelo app) e runtime em `local-models/runtime` quando aplic?vel. Veja [MODELOS.md](MODELOS.md).

## Avisos

- Ferramentas de pentest/seguran?a s?o para uso autorizado/ambientes pr?prios.
- OpenCode e modelos externos dependem do que estiver instalado/configurado na m?quina do usu?rio.
- O EXE ? grande (build PyInstaller). Windows/SmartScreen pode exigir confirma??o por falta de assinatura comercial.

## Fonte

C?digo-fonte desta pr?via est? neste reposit?rio. M?dulos privados, dados, credenciais e pesos privados n?o s?o distribu?dos.

SHA-256 do `FiveDays Community Preview.exe` (0.2.5): ver `update-manifest.json` / `setup-manifest.json`.
