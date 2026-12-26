# FiveDays REA — Community Preview 0.2.4

Prévia experimental para testar o chat local, a interface R38, a organização manual de projetos, a biblioteca de texto e a revisão/relatório manual. **Não é a edição privada completa**. Não inclui automação de pentest, execução de código gerado, execução de agentes externos, histórico, pesos treinados, dados, credenciais, modelos ou runtime do computador do mantenedor.

## Baixar e instalar — um único executável

**[Baixar FiveDays Community Setup.exe](https://github.com/vhdepaula062-ai/FiveDays-REA-Community-Preview/raw/refs/heads/main/FiveDays%20Community%20Setup.exe)**

1. Baixe o instalador corrigido e execute-o em Windows x64.
2. Clique em **Escolher pasta**, selecione o disco e crie ou escolha uma pasta dedicada ao FiveDays. Clique **Instalar e abrir**.
3. Na primeira abertura do FiveDays, escolha os modelos que deseja usar no checklist, confira o espaço e autorize o download. Em IA Local, atualize a lista, selecione o modelo e clique **Carregar**.

A instalação inicial extrai somente o aplicativo embutido e os documentos, sem baixar modelos nem runtime. O download opcional e o destino dos modelos ficam dentro do próprio aplicativo. Não exige Python, Git, CMD ou PowerShell para instalar. O download dos modelos precisa de internet. Alguns sistemas podem precisar do [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) instalado.

**Correção do Setup 0.2.4-r1:** falha de abertura WinForms causada por atualização da lista antes da criação da janela, reproduzida e corrigida. SHA-256 do instalador atual da main: [setup-manifest.json](setup-manifest.json). O aplicativo 0.2.4, os pesos e o manifesto da tag histórica permanecem inalterados. O instalador não possui assinatura digital comercial; não desative proteções do Windows.

**Validação:** autoteste do pacote, criação e abertura da janela WinForms, instalação local em pasta fictícia, preservação de dados e recusa de pasta ocupada/raiz do disco passaram. A instalação no computador do membro e a inferência ainda precisam ser confirmadas.

## Instalar pelo CMD usando Git

```cmd
git clone https://github.com/vhdepaula062-ai/FiveDays-REA-Community-Preview.git
cd FiveDays-REA-Community-Preview
start "" "FiveDays Community Setup.exe"
```

Ou envie a uma LLM: **Instale o FiveDays para mim a partir deste repositório e siga o arquivo LLM-INSTALL.md.**

- [Guia de instalação assistida por LLM](LLM-INSTALL.md)
- [Modelos locais, fontes oficiais e compatibilidade](MODELOS.md)

## Primeiro uso (Windows 10/11 x64)

1. Baixe o ZIP do repositório e extraia tudo em uma pasta gravável no seu computador.
2. Leia o script PrepararModelos.ps1. Abra o PowerShell nessa pasta e execute `.\PrepararModelos.ps1` (sem alterar políticas de segurança). Se o Windows não permitir o script, faça a instalação manual abaixo.
3. O script pede confirmação, baixa aproximadamente 1,12 GB do modelo Qwen2.5-Coder-1.5B-Instruct Q4_K_M e o runtime CPU oficial llama.cpp, confere os hashes e deixa os arquivos na pasta local-models. Não inicia nenhum programa nem solicita senhas.
4. Abra **FiveDays Community Preview.exe**. Em IA Local / Engine Talking, clique Atualizar, escolha Qwen2.5 Coder 1.5B e Carregar. Depois envie uma pergunta curta de teste. O processamento do chat fica no PC. Não execute códigos sugeridos pelo modelo sem revisão.

Sugestão inicial: 8 GB de RAM, Windows x64 e pelo menos 4 GB de espaço livre. A velocidade varia com CPU e RAM; esses requisitos são estimativas, não uma certificação de desempenho.

### Instalação manual
- Modelo oficial: [Qwen2.5-Coder-1.5B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/blob/main/qwen2.5-coder-1.5b-instruct-q4_k_m.gguf). Baixe o arquivo exato qwen2.5-coder-1.5b-instruct-q4_k_m.gguf em local-models/models/. SHA-256: cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046.
- Runtime CPU: [llama.cpp b10661](https://github.com/ggml-org/llama.cpp/releases/tag/b10661). Baixe llama-b10661-bin-win-cpu-x64.zip, confira SHA-256 3b6f60586da145371cea04ed3a1d02dea58122b4cc33a5885e304194663d7b13 ([atestação oficial](https://github.com/ggml-org/llama.cpp/attestations/43506547)) e extraia todos os arquivos do runtime em local-models/runtime/ de modo que llama-server.exe esteja diretamente nessa pasta.
- Qwen é distribuído sob Apache-2.0; llama.cpp sob MIT. Os downloads são feitos diretamente dos distribuidores, não são incluídos neste repositório.

## Como usar: guia visual

As quatro imagens abaixo são capturas da interface realmente renderizada a partir do frontend da edição pública, com **modelo, RAM e resposta simulados**. Não representam uma inferência real nem dados da instalação privada.

### 0. Modelos na primeira abertura

Use o diálogo da Community Preview quando não houver modelo de conversa. O programa também permite abrir **Catálogo IA → Gerenciar modelos**, localizar apenas uma pasta escolhida, verificar os hashes, selecionar todos os modelos curados ou apenas um. A Home exibe o estado da versão instalada e o botão para o Discord da comunidade. A consulta usa a API oficial do GitHub Contents, sem autenticação, evitando o cache desatualizado do CDN raw; a interface indica se esta é a última versão, se existe atualização ou se a conexão falhou. A Home consulta a versão do repositório oficial, notifica se houver atualização e oferece o download do instalador; não troca o executável automaticamente.

![Checklist de modelos com dados simulados](docs/04-checklist.jpg)

### 1. Home
Abra o FiveDays após a instalação. Na lateral esquerda, encontre **IA Local**, **Engine Talking** e **Catálogo IA**.

![Home da Community Preview](docs/01-home.jpg)

### 2. Catálogo IA e modelo inicial
Clique em **Catálogo IA**, selecione Qwen2.5 Coder 1.5B. Se estiver ausente, abra **Catálogo IA → Gerenciar modelos** ou siga o [guia de modelos](MODELOS.md). Em IA Local/Engine Talking, atualize, escolha o modelo e confirme **Carregar**.

![Catálogo IA em demonstração](docs/02-catalogo.jpg)

### 3. Engine Talking
Selecione o modelo carregado, escreva sua pergunta no campo inferior e envie. Clique em **Copiar resposta** para copiar o texto. Se o limite de geração for atingido, utilize **Continuar resposta**.

![Engine Talking com um exemplo simulado](docs/03-engine-talking.jpg)

### Outros recursos da prévia
- **Projetos**: crie um cadastro de projeto de exemplo, referência e anotações. Não há análise automática de alvos.
- **Criação**: prepare e compare rascunhos de código como texto; revise antes de usar.
- **Biblioteca local**: guarde notas ou documentos textuais de teste, sem conteúdo confidencial.
- **Relatórios/Exportação**: salve os registros textuais que você selecionar.

O código-fonte da prévia está em `r38.py`, `localchat.py`, `static/` e `installer/Setup.cs`. O executável portátil e o instalador estão na raiz. Os outros módulos e pesos privados não estão distribuídos.

## Teste sugerido
- Abra sem modelo: a interface deve indicar que ainda não há modelo.
- Prepare o modelo, atualize o catálogo e confirme o carregamento.
- Pergunte: quanto é 19 + 24? Deve haver texto legível. Peça uma explicação e verifique Copiar; se o limite for atingido, utilize Continuar resposta.
- Crie um projeto de exemplo sem dados reais e salve uma anotação. Registre problema, passos, versão, RAM e CPU aproximadas, sem expor arquivos pessoais.

## Treinamento comunitário (opcional)

- [Lora's training — evidências sintéticas revisadas](Lora%27s%20training/README.md): sete ZIPs de métricas e referências, sem adaptadores ou dados privados.

- [TREINAMENTO.md](TREINAMENTO.md): metodologia, testes de retenção, privacidade e contribuição revisada.
- [training-plan.json](training-plan.json): plano declarativo para LLMs. Não inicia treinamento/cloud ou uploads automaticamente.

A instalação não concede acesso ao restante do computador. Cada contribuição é voluntária, selecionada e revisada antes do envio.

## Estado da validação
Build do aplicativo e verificações simuladas de resposta/continuação realizados; instalação completa em um PC limpo e uma resposta real do modelo de 1.5B não foram validadas. Esta é uma prévia de teste, não uma versão estável. O modelo leve é base oficial; não contém o treinamento privado FiveDays.

## Fonte e privacidade
Fonte do aplicativo disponível para avaliação. A licença específica do código do projeto será definida pelo mantenedor antes da distribuição aberta formal. As licenças dos componentes de terceiros permanecem independentes. Não envie credenciais, dados pessoais, arquivos de clientes ou pesos em issues.


SHA-256 do executável desta prévia: c8b53fb873bf88145c2094ab80c19b5522af81db3416bf7c252fa10ecd8c8502


## Novidades 0.2.3

- Home: **Contribuir treinamento · Google Colab**. Baixe os resultados do seu treino, selecione sua pasta, revise as evidências textuais e exporte um ZIP candidato com hashes. Envie os relatórios revisados por PR ao [repositório comunitário de relatórios](https://github.com/vhdepaula062-ai/FiveDays-Community-Training-Reports). Não há envio automático, acesso a outros aplicativos, inclusão de pesos ou promoção automática.
- LLMs externas: catálogo de 15 nomes, reconhecimento por PATH/lista de apps, cadastro manual e conversa de texto opcional pelo Ollama local. A detecção não comprova que uma API é compatível. OpenBot e outros agentes continuam com transferência manual; nenhuma execução de agentes ou ferramentas externas.
- Atualização: na Home, use **Verificar** e baixe o instalador oficial. Feche o FiveDays, selecione a pasta da versão instalada (0.2.0, 0.2.1 ou 0.2.2 reconhecida por SHA-256) e escolha **Atualizar aplicativo**. O aplicativo é substituído somente se o hash corresponder à versão oficial anterior, com backup do EXE anterior; não há novo download de modelos, alteração de dados locais ou lançamento automático. Se a instalação antiga não for reconhecida, use uma pasta nova sem sobrescrever arquivos.


## Novidades 0.2.4

- **Atualização interna:** na Home, clique Verificar e Atualizar agora. O FiveDays baixa somente o EXE da tag oficial, valida SHA-256, prepara a substituição no mesmo diretório, guarda um backup gerenciado da versão anterior e reabre. Não instala novamente nem baixa os modelos. A versão 0.2.3 e anteriores precisam do Setup 0.2.4 uma última vez, escolhendo a pasta original e **Atualizar e abrir**, para adquirir o atualizador interno.
- **Destino dos modelos:** escolha uma pasta em outro disco pela tela Gerenciar modelos, inclusive criar pasta nova. A localização é guardada em local-data/model-location.json. Os modelos anteriores não são removidos ou movidos automaticamente. O runtime permanece na pasta do aplicativo; modelos e embeddings usam o destino escolhido. O espaço necessário é conferido no disco selecionado.

## Desinstalação no Windows

O CMD detecta automaticamente instalações oficiais reconhecidas nas pastas padrão, em caminhos de programas FiveDays e por atalhos/processos do aplicativo. Se encontrar mais de uma, mostra as opções; se não encontrar nenhuma, permite selecionar a pasta correta. Nenhuma pasta desconhecida é removida.

**Passo a passo no CMD (Windows):** copie os comandos abaixo para baixar os dois arquivos, sem iniciar desinstalação. Eles ficam juntos na sua pasta de usuário.

```cmd
mkdir "%USERPROFILE%\FiveDays-Uninstaller"
curl.exe -fL -o "%USERPROFILE%\FiveDays-Uninstaller\Desinstalar-FiveDays.cmd" "https://raw.githubusercontent.com/vhdepaula062-ai/FiveDays-REA-Community-Preview/main/Desinstalar-FiveDays.cmd"
curl.exe -fL -o "%USERPROFILE%\FiveDays-Uninstaller\Desinstalar-FiveDays.ps1" "https://raw.githubusercontent.com/vhdepaula062-ai/FiveDays-REA-Community-Preview/main/Desinstalar-FiveDays.ps1"
cd /d "%USERPROFILE%\FiveDays-Uninstaller"
```

Confira os scripts no repositório, então teste a descoberta sem remover nada:

```cmd
Desinstalar-FiveDays.cmd -Preview
```

Se estiver no PowerShell, navegue até a pasta de download e use `.\Desinstalar-FiveDays.cmd -Preview`. No CMD, basta o nome do arquivo quando estiver na pasta correta.

Para iniciar a desinstalação, após fechar o aplicativo, execute **`Desinstalar-FiveDays.cmd`** (ou `.\Desinstalar-FiveDays.cmd` no PowerShell). Escolha **1 para retirar o aplicativo e preservar pesos e dados** (runtime interno fica preservado para reutilização), ou **2 para remover toda a instalação, inclusive pesos e dados internos**. Modelos externos ou compartilhados nunca são removidos.

A ferramenta valida os hashes oficiais das versões 0.2–0.2.4, recusa checkouts de código, arquivos desconhecidos, pastas compartilhadas e links. Mostra destino, quantidade de arquivos e itens a remover. Só prossegue após a confirmação digitada; envia os itens à Lixeira do Windows. Faça backup antes. Esvazie a Lixeira manualmente apenas se desejar liberar espaço. Não há modo silencioso.

Versões futuras precisam manter os hashes do desinstalador atualizados. Se a política de scripts do Windows impedir a execução, não desative a proteção; faça a remoção manual após conferir o conteúdo da pasta dedicada.
