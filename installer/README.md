# Fonte do instalador

Setup.cs é o código-fonte do instalador WinForms para Windows x64. A distribuição embute FiveDays Community Preview.exe e os documentos da edição pública (arquivo de recurso FiveDaysPayload). O runtime e o modelo são baixados das fontes oficiais e seus SHA-256 são validados antes do uso. Não há execução automática de código produzido pelo modelo.

Para recompilar com o compilador C# do .NET Framework 4.x no Windows: crie installer/payload-v024.zip com FiveDays Community Preview.exe, README.md, MODELOS.md, LLM-INSTALL.md e third-party-notices/ no nível da raiz do ZIP. O SHA-256 do aplicativo deve corresponder ao valor fixado em Setup.cs. Compile o Setup.cs com /target:winexe /platform:x64 /resource:installer/payload-v024.zip,FiveDaysPayload /resource:static/models-approved.json,FiveDaysModels e referências System.Windows.Forms.dll, System.Drawing.dll, System.IO.Compression.dll e System.IO.Compression.FileSystem.dll e System.Web.Extensions.dll. O executável pré-compilado está na raiz do repositório. O payload.zip de compilação não é versionado.


Upgrade: builds oficiais 0.2.0–0.2.2 são identificados pelo hash do aplicativo. O modo de atualização troca somente o EXE numa operação de substituição com backup e preserva a máquina e os dados; não é necessário baixar um modelo novamente.

Na 0.2.4, o helper interno é compilado separadamente e empacotado no aplicativo. Para primeira instalação, o Setup permite destino separado de modelos. Para atualizações posteriores, usar o atualizador interno no FiveDays.

Antes de gerar o EXE com PyInstaller, compile updater/UpdateHelper.cs com C# .NET Framework 4.x: /target:winexe /platform:x64 /reference:System.Web.Extensions.dll /out:build/FiveDaysUpdateHelper.exe. Atualize HELPER_SHA em r38.py com o SHA-256 exato desse auxiliar. O resultado é embutido no EXE; não é baixado separadamente ao atualizar.


## Setup 0.2.4-r1 (instalação rápida)

O instalador da main instala apenas o aplicativo embutido na pasta escolhida, sem downloads. O checklist, a localização e a escolha de destino dos modelos ficam no próprio FiveDays. A correção remove a inicialização defeituosa do CheckedListBox antes do handle da janela. Os testes SetupTests.cs e UIProof.cs são executáveis independentes de prova; compile com as mesmas referências e recursos, usando /target:exe e /main:FiveDaysCommunitySetup.SetupTests ou /main:FiveDaysCommunitySetup.UIProof. Forneça uma pasta de prova nova/gravável ao SetupTests e um caminho PNG dedicado ao UIProof. O teste de UI abre a janela fora da área visível e fecha após renderizar.

No EXE publicado, --self-test verifica pacote e --ui-self-test instancia a janela sem instalar. O update-manifest.json fica associado à tag histórica do aplicativo; o SHA do Setup corrigido na main está em setup-manifest.json.
