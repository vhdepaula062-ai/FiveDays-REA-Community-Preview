# Fonte do instalador

Setup.cs é o código-fonte do instalador WinForms para Windows x64. A distribuição embute FiveDays Community Preview.exe e os documentos da edição pública (arquivo de recurso FiveDaysPayload). O runtime e o modelo são baixados das fontes oficiais e seus SHA-256 são validados antes do uso. Não há execução automática de código produzido pelo modelo.

Para recompilar com o compilador C# do .NET Framework 4.x no Windows: crie installer/payload-v023.zip com FiveDays Community Preview.exe, README.md, MODELOS.md, LLM-INSTALL.md e third-party-notices/ no nível da raiz do ZIP. O SHA-256 do aplicativo deve corresponder ao valor fixado em Setup.cs. Compile o Setup.cs com /target:winexe /platform:x64 /resource:installer/payload-v023.zip,FiveDaysPayload /resource:static/models-approved.json,FiveDaysModels e referências System.Windows.Forms.dll, System.Drawing.dll, System.IO.Compression.dll e System.IO.Compression.FileSystem.dll e System.Web.Extensions.dll. O executável pré-compilado está na raiz do repositório. O payload.zip de compilação não é versionado.


Upgrade: builds oficiais 0.2.0–0.2.2 são identificados pelo hash do aplicativo. O modo de atualização troca somente o EXE numa operação de substituição com backup e preserva a máquina e os dados; não é necessário baixar um modelo novamente.
