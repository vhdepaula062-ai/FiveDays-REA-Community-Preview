# FiveDays REA — R36 Security Arsenal — Avisos de terceiros (Third-Party Notices)

Este release integra cinco componentes de código aberto. O código do FiveDays REA não é derivado de nenhum deles; cada componente é executado como processo separado ou usado como dado, respeitando a respectiva licença. Os textos integrais das licenças estão em `tool-data/licenses/` e são empacotados no executável (também disponíveis no diretório de instalação).

## Componentes principais

| Componente | Versão | Licença | Onde fica | Como o FiveDays usa | Obrigações atendidas |
|---|---|---|---|---|---|
| Semgrep CE (`semgrep`) | 1.190.0 | LGPL-2.1-or-later | `tools-runtime/venv` (runtime externo, subprocesso) | Análise estática (SAST) com regras próprias do FiveDays em `tool-rules/semgrep/fivedays-security.yml` (MIT) | Processo separado (agregação); sem modificação do Semgrep; oferta de código-fonte; texto LGPL-2.1 em `tool-data/licenses/LGPL-2.1.txt`; nenhuma regra do Semgrep Registry é empacotada |
| Gitleaks (`gitleaks.exe`) | 8.30.1 | MIT | `tools-runtime/gitleaks` (runtime externo, subprocesso) | Detecção de segredos com regras padrão embutidas (MIT) + allowlist em `tool-rules/gitleaks/fivedays-gitleaks.toml`; relatório gerado com `--redact=100` | Binário não modificado; texto MIT em `tool-data/licenses/MIT-gitleaks.txt` |
| Dependabot Core CLI (`dependabot.exe`) | 1.99.0 | MIT | `tools-runtime/dependabot` (runtime externo, subprocesso) | Auditoria de dependências via job de segurança local quando o Docker está ativo; sem Docker, o FiveDays usa o motor nativo `osv-native` (consulta à API pública OSV.dev) | Binário não modificado; texto MIT em `tool-data/licenses/MIT-dependabot-core.txt` |
| Pytest (`pytest`) | 9.2.0 | MIT | `tools-runtime/venv` (runtime externo, subprocesso) | Execução dos testes do alvo, somente com consentimento explícito (`run_tests=true`); apenas contagens e nomes de testes falhos são armazenados | Texto MIT em `tool-data/licenses/MIT-pytest.txt` |
| OWASP ASVS 5.0.0 (dados) | 5.0.0 | CC BY-SA 4.0 | `tool-data/asvs/OWASP_Application_Security_Verification_Standard_5.0.0_en.flat.json` | Checklist e mapeamento de evidências (status `alerta` / `evidencia_parcial` / `nao_verificado`) | Dados de requisitos não modificados; atribuição à OWASP Foundation; texto CC BY-SA 4.0 em `tool-data/licenses/CC-BY-SA-4.0.txt`; alterações/derivações indicadas abaixo |

### Semgrep CE — LGPL-2.1 (uso por processo separado)

- O Semgrep CE é instalado em um ambiente Python próprio (`tools-runtime/venv`) e invocado pelo FiveDays REA apenas como subprocesso (`semgrep scan ...`), sem linkagem estática ou incorporação de seu código ao executável do FiveDays.
- O FiveDays REA não modifica o Semgrep. O ambiente virtual pode ser substituído integralmente pelo usuário (ou apontado por `FIVEDAYS_ARSENAL_RUNTIME`) sem alterar o executável, preservando o direito de relinkagem/substituição da biblioteca.
- **Oferta de código-fonte (LGPL-2.1 §6):** o código-fonte correspondente do Semgrep CE 1.190.0 está disponível em https://github.com/semgrep/semgrep (tag `v1.190.0`) e, mediante solicitação ao distribuidor desta cópia, por até 3 (três) anos a contar da distribuição, será fornecido em mídia ou meio equivalente, ao custo mínimo de transporte. Os metadados do pacote instalado (`semgrep-1.190.0.dist-info`) acompanham o runtime.
- **Regras:** o FiveDays REA não empacota nem consulta o Semgrep Registry. As 20 regras em `tool-rules/semgrep/fivedays-security.yml` são originais do FiveDays REA e distribuídas sob licença MIT.
- Métricas e verificação de versão do Semgrep ficam desativadas (`--metrics=off`, `--disable-version-check`, `SEMGREP_SEND_METRICS=off`).

### Gitleaks — MIT

- Binário `tools-runtime/gitleaks/gitleaks.exe` v8.30.1 não modificado. As regras usadas são as regras padrão embutidas do Gitleaks (MIT), estendidas por `tool-rules/gitleaks/fivedays-gitleaks.toml`, que contém apenas uma allowlist de pastas geradas/dependências.
- O relatório é gerado com `--redact=100`; o FiveDays descarta `Secret`, `Match` e `Line` antes de armazenar ou enviar evidências.

### Dependabot Core CLI — MIT

- Binário `tools-runtime/dependabot/dependabot.exe` v1.99.0 não modificado. Quando o Docker está disponível, o FiveDays executa `dependabot update -f job.yml --local <alvo> --directory / -o out.yml -t 90s` com um job de segurança (`security-updates-only: true`) e extrai somente metadados de atualização (nome do pacote, versão anterior, versão nova, tipo de evento e códigos de erro). Conteúdo de arquivos atualizados nunca é capturado.
- Sem daemon Docker, ou em falha do caminho Dependabot Core, o FiveDays executa o motor nativo `osv-native`: lê manifestos/lockfiles locais (`requirements*.txt`, `package-lock.json`, `Cargo.lock`, `go.mod`, `pyproject.toml`, `Pipfile.lock`) e consulta `https://api.osv.dev/v1/querybatch` enviando apenas ecossistema, nome e versão dos pacotes. O motor efetivo é sempre rotulado na evidência (`dependabot-core` ou `osv-native`).

### Pytest — MIT

- Instalado em `tools-runtime/venv` (MIT). Executa os testes do próprio alvo autorizado com `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `--junitxml` em diretório temporário, `--maxfail=25`, limite de 120 s e apenas com `run_tests=true`. Somente contagens e nomes de testes falhos/erros são preservados; saída bruta e tracebacks não são armazenados nem enviados a modelos.

### OWASP ASVS 5.0.0 — CC BY-SA 4.0

- Atribuição: **OWASP Application Security Verification Standard 5.0.0 — © OWASP Foundation — CC BY-SA 4.0** (https://creativecommons.org/licenses/by-sa/4.0/). Fonte: https://github.com/OWASP/ASVS (tag `v5.0.0_release`).
- O arquivo de dados `OWASP_Application_Security_Verification_Standard_5.0.0_en.flat.json` é reproduzido sem modificações (345 requisitos, 17 capítulos).
- **Alterações/derivações indicadas:** o mapeamento de categorias de achados para IDs de requisitos (`CATEGORY_ASVS` em `arsenal_asvs.py`), o cálculo de status (`alerta`, `evidencia_parcial`, `nao_verificado`) e os relatórios gerados são acréscimos originais do FiveDays REA, não fazem parte do ASVS e não constituem certificação ou aprovação da OWASP. Relatórios e checklists que reproduzam texto de requisitos ASVS são disponibilizados sob a mesma licença CC BY-SA 4.0 com esta atribuição; o código original do FiveDays REA permanece sob sua própria licença.
- Texto integral da licença: `tool-data/licenses/CC-BY-SA-4.0.txt`.

## Runtime externo e dependências transitivas

`tools-runtime/` fica ao lado do executável (não é embutido no EXE). No pacote de distribuição, `dist/` contém o executável e a cópia `dist/tools-runtime/`; a pasta `tools-runtime/` na raiz do projeto R36 é usada no modo de desenvolvimento/testes. Contém:

- `tools-runtime/venv` — ambiente virtual Python 3.14.7 com `semgrep==1.190.0` e `pytest==9.2.0` e suas dependências transitivas (tabela abaixo). O `pyvenv.cfg` referencia a instalação base do Python 3.14 usada na criação; em outra máquina, instale Python 3.14 x64 no mesmo caminho ou recrie o venv e/ou defina `FIVEDAYS_ARSENAL_RUNTIME` apontando para um diretório `tools-runtime` equivalente.
- `tools-runtime/gitleaks/gitleaks.exe` (8.30.1, MIT)
- `tools-runtime/dependabot/dependabot.exe` (1.99.0, MIT)
- `tools-runtime/dependabot` requer Docker Desktop ativo para o caminho Dependabot Core.

### Pacotes Python no ambiente gerenciado (`tools-runtime/venv`)

Licenças conforme metadados dos pacotes instalados (PEP 639 `License-Expression`, campo `License`, classificadores e arquivos de licença em `.dist-info`). Os textos integrais de cada pacote acompanham o próprio pacote em `site-packages/<pacote>-<versão>.dist-info/`.

| Pacote | Versão | Licença |
|---|---|---|
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| boltons | 21.0.0 | BSD-3-Clause |
| bracex | 3.4 | MIT |
| certifi | 2026.11.20 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.4.2 | BSD-3-Clause |
| click-option-group | 0.5.10 | BSD-3-Clause |
| colorama | 0.4.6 | BSD-3-Clause |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| exceptiongroup | 1.2.2 | MIT |
| face | 26.0.1 | BSD-3-Clause |
| glom | 25.12.0 | BSD-3-Clause |
| googleapis-common-protos | 1.76.0 | Apache-2.0 |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.29.0 | BSD-3-Clause |
| httpx-sse | 0.4.3 | MIT |
| idna | 3.22 | BSD-3-Clause |
| iniconfig | 2.3.1 | MIT |
| jsonschema | 4.25.1 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| markdown-it-py | 4.4.0 | MIT |
| mcp | 1.29.0 | MIT |
| mdurl | 0.1.2 | MIT |
| opentelemetry-api | 1.45.3 | Apache-2.0 |
| opentelemetry-exporter-http-transport | 0.66b3 | Apache-2.0 |
| opentelemetry-exporter-otlp-common | 0.66b3 | Apache-2.0 |
| opentelemetry-exporter-otlp-proto-common | 1.45.3 | Apache-2.0 |
| opentelemetry-exporter-otlp-proto-http | 1.45.3 | Apache-2.0 |
| opentelemetry-instrumentation | 0.66b3 | Apache-2.0 |
| opentelemetry-instrumentation-logging | 0.66b3 | Apache-2.0 |
| opentelemetry-instrumentation-requests | 0.66b3 | Apache-2.0 |
| opentelemetry-instrumentation-threading | 0.66b3 | Apache-2.0 |
| opentelemetry-proto | 1.45.3 | Apache-2.0 |
| opentelemetry-sdk | 1.45.3 | Apache-2.0 |
| opentelemetry-semantic-conventions | 0.66b3 | Apache-2.0 |
| opentelemetry-util-http | 0.66b3 | Apache-2.0 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| peewee | 3.19.0 | MIT |
| pip | 26.3.1 | MIT |
| pluggy | 1.7.0 | MIT |
| protobuf | 7.37.1 | BSD-3-Clause |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| Pygments | 2.21.1 | BSD-2-Clause |
| PyJWT | 2.15.1 | MIT |
| pytest | 9.2.0 | MIT |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.37 | Apache-2.0 |
| pywin32 | 312 | PSF |
| referencing | 0.37.0 | MIT |
| requests | 2.34.2 | Apache-2.0 |
| rich | 15.0.0 | MIT |
| rpds-py | 2026.12.2 | MIT |
| ruamel.yaml | 0.19.1 | MIT |
| semantic-version | 2.10.0 | BSD-3-Clause |
| semgrep | 1.190.0 | LGPL-2.1-or-later |
| sse-starlette | 4.0.1 | BSD-3-Clause |
| starlette | 1.11.2 | BSD-3-Clause |
| structlog | 26.1.0 | MIT OR Apache-2.0 |
| tomli | 2.4.1 | MIT |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| urllib3 | 2.8.1 | MIT |
| uvicorn | 0.58.0 | BSD-3-Clause |
| wcmatch | 8.5.2 | MIT |
| wrapt | 2.5.2 | BSD-2-Clause |

## Serviços externos opcionais

- **OSV.dev** (`https://api.osv.dev/v1/querybatch`): consultado pelo motor `osv-native` apenas quando a ferramenta Dependabot é executada sem Docker disponível. Nenhum código de terceiros é empacotado; o FiveDays envia somente ecossistema, nome e versão dos pacotes lidos dos manifestos locais.
- O Semgrep é configurado para não enviar métricas nem consultar o Registry.

## Textos de licença incluídos

- `tool-data/licenses/LGPL-2.1.txt` — GNU Lesser General Public License 2.1 (Semgrep CE)
- `tool-data/licenses/MIT-gitleaks.txt` — licença MIT do Gitleaks
- `tool-data/licenses/MIT-dependabot-core.txt` — licença MIT do Dependabot Core
- `tool-data/licenses/MIT-pytest.txt` — licença MIT do Pytest
- `tool-data/licenses/CC-BY-SA-4.0.txt` — Creative Commons Attribution-ShareAlike 4.0 International (OWASP ASVS 5.0.0)

## Pentest Autônomo R37

O R37 não adiciona código de terceiros ao bundle nem ao runtime externo: o cliente HTTP e as 21 sondas são implementados em Python stdlib (`http.client`), e os provedores de modelo reutilizam o `chat_bridge` e o llama.cpp já existentes.

Inspiração técnica (nenhum código ou payload copiado): PentestGPT, VulnBot, RESTler, Schemathesis, jwt_tool, PayloadsAllTheThings, nuclei e OWASP Web Security Testing Guide (WSTG). O mapeamento de testes referencia IDs do WSTG (OWASP Foundation, CC BY-SA 4.0) apenas como atribuição de técnica; consulte os textos oficiais em `https://owasp.org/www-project-web-security-testing-guide/`. As listas de chaves fracas de API e segredos JWT foram compiladas como strings literais próprias, sem incorporar arquivos de wordlists de terceiros.
