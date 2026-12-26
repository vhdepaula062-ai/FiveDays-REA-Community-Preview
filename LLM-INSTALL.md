# Instalação assistida por LLM

Envie ao seu assistente de programação ou computador:

> Instale o FiveDays para mim a partir de https://github.com/vhdepaula062-ai/FiveDays-REA-Community-Preview e siga o arquivo LLM-INSTALL.md.

## Opção mais simples: instalador único

Baixe o [FiveDays Community Setup.exe](https://github.com/vhdepaula062-ai/FiveDays-REA-Community-Preview/raw/refs/heads/main/FiveDays%20Community%20Setup.exe), confira o SHA-256 em setup-manifest.json, peça que o usuário escolha uma pasta dedicada e clique Instalar e abrir. O Setup não baixa modelos. No primeiro uso, mostre o checklist de modelos no aplicativo, confira os GB e confirme os downloads desejados com o usuário. Não é necessário usar CMD ou PowerShell. Confirme o modelo e teste o chat após a instalação.

## Guia alternativo para o assistente (Git ou ZIP)

1. Confirme Windows 10/11 x64, espaço livre (sugestão inicial: 4 GB) e RAM (sugestão inicial: 8 GB). Escolha uma pasta gravável com o usuário.
2. Se Git estiver instalado, use no CMD:

```cmd
git clone https://github.com/vhdepaula062-ai/FiveDays-REA-Community-Preview.git
cd FiveDays-REA-Community-Preview
```

Sem Git, baixe o [ZIP deste repositório](https://github.com/vhdepaula062-ai/FiveDays-REA-Community-Preview/archive/refs/heads/main.zip) e extraia para a pasta escolhida.

3. Leia README.md, MODELOS.md e PrepararModelos.ps1. Explique que o primeiro uso exige internet e aproximadamente 1,12 GB para o modelo oficial, além do runtime CPU. Obtenha a confirmação do usuário para os downloads.
4. Abra o PowerShell na pasta do projeto:

```powershell
.\PrepararModelos.ps1
```

O usuário digita SIM se concordar. O script baixa e verifica os dois arquivos oficiais, não abre programas e não substitui arquivos de hash divergente. Se a política do Windows bloquear o script, use as instruções manuais do README. Não altere ou desative as proteções.

5. Confira local-models/models/qwen2.5-coder-1.5b-instruct-q4_k_m.gguf e local-models/runtime/llama-server.exe. O SHA-256 do modelo deve ser cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046.
6. Abra FiveDays Community Preview.exe somente se o usuário autorizar. Em IA Local e Engine Talking, atualize o catálogo, escolha Qwen2.5 Coder 1.5B, confirme Carregar e teste: "Quanto é 19 + 24? Responda apenas com o resultado." O esperado é 43. Verifique a resposta real e informe qualquer falha.
7. Informe claramente o resultado: pasta instalada, versão, modelo, teste e limitações.

## O que não fazer

Não instale os modelos experimentais ou privados, automações ou ferramentas não previstas. Não entre em outras contas, não leia credenciais ou arquivos pessoais, não encerre outros programas, não faça mudanças de segurança ou de administração, não execute código sugerido pelo chat. Não declare sucesso sem verificação. Em caso de RAM insuficiente, informe o problema e não force a instalação. Esta prévia ainda precisa de validação em computadores limpos dos testers.


Para atualização de instalação reconhecida, feche o aplicativo, execute o instalador corrigido da main e escolha a pasta anterior. O modo Atualizar e abrir preserva modelos, dados e backup do EXE original. Consulte o manifesto e confira hashes antes de executar. Relatórios de treinamento: https://github.com/vhdepaula062-ai/FiveDays-Community-Training-Reports.
