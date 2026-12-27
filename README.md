# FiveDays REA — Community Preview 0.2.5 (R39 P0Day)

Prévia Community atualizada com a base R39 P0Day: Engine Talking local real, correções de catálogo/RAM, agentes OpenCode (CLI, quando instalado) e seleção livre de modelos no Pentest. **Não é a edição privada completa**. Não inclui pesos treinados privados, dados, credenciais, histórico privado, modelos ou runtime do computador do mantenedor.

## Baixar

- **EXE (aplicativo):** `FiveDays Community Preview.exe` nesta pasta/tag.
- **Setup (instalação limpa, 0.2.4-r1):** [FiveDays Community Setup.exe](https://github.com/vhdepaula062-ai/FiveDays-REA-Community-Preview/raw/refs/heads/main/FiveDays%20Community%20Setup.exe)

## Atualização para quem já está no 0.2.4

1. Abra o FiveDays 0.2.4.
2. Na Home, clique **Verificar**.
3. Se aparecer atualização para 0.2.5, clique **Atualizar agora**.
4. O app baixa o EXE oficial da tag, valida SHA-256 e aplica a atualização.

Manifesto de atualização: `update-manifest.json` (main). O instalador 0.2.4-r1 continua disponível para instalação limpa.

## O que muda no 0.2.5 (R39 P0Day)

- **Engine Talking:** catálogo local real (GGUFs em `local-models`), seleção chat x embedding, carregar/descarregar/atualizar, RAM total/usada/disponível/prioridade.
- **Agentes:** integração OpenCode CLI detectada localmente (quando OpenCode estiver instalado). Sem execução automática.
- **Pentest:** seleção livre de modelos disponíveis (locais detectados + OpenCode detectado) para planejamento/validação; automação de pentest continua desativada por padrão.
- **Correções:** CSP/local fetch da UI, bloqueio falso "seletor BYET", thinking não bloqueante quando o modelo não declara níveis.

## Modelos locais

Os modelos GGUF não são incluídos no repositório. Coloque modelos em `local-models/models` (ou caminho configurado pelo app) e runtime em `local-models/runtime` quando aplicável. Veja [MODELOS.md](MODELOS.md).

## Avisos

- Ferramentas de pentest/segurança são para uso autorizado/ambientes próprios.
- OpenCode e modelos externos dependem do que estiver instalado/configurado na máquina do usuário.
- O EXE é grande (build PyInstaller). Windows/SmartScreen pode exigir confirmação por falta de assinatura comercial.

## Fonte

Código-fonte desta prévia está neste repositório. Módulos privados, dados, credenciais e pesos privados não são distribuídos.

SHA-256 do `FiveDays Community Preview.exe` (0.2.5): ver `update-manifest.json` / `setup-manifest.json`.
