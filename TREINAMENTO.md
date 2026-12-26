# Treinamento comunitário: procedimento voluntário

O objetivo é fortalecer programação geral e raciocínio em tarefas benignas, com evidência mensurável e sem regressão. O FiveDays Community Preview **não monitora outros aplicativos, arquivos ou conversas**, nem coleta dados do computador em segundo plano. A instalação não autoriza nenhum envio, treinamento externo ou publicação.

## 1. Consentimento e seleção de material
- O participante escolhe explicitamente exemplos **sintéticos**, dados próprios revisados sem informações pessoais, ou materiais cuja licença permite o uso pretendido. Não escaneie o computador nem importe históricos de outras LLMs.
- Prefira conjuntos de exercícios gerados manualmente: operações aritméticas, listas, utilidades de Python/JavaScript/Rust, contratos de entrada/saída, testes de aplicações fictícias e documentação. Nunca use credenciais, dados de clientes ou projetos privados sem autorização específica.
- O consentimento para baixar o modelo não é consentimento para treinamento, compartilhamento de dados ou publicação.

## 2. Método de avaliação e treino
1. Defina a tarefa, contrato e referência independente escrita pelo professor, com exemplos novos e de regressão. Separe treino, validação e holdout antes da otimização; mantenha IDs distintos.
2. Compare a base, o último candidato aceito e o atual **nos mesmos casos**, sem usar o holdout para corrigir diretamente as respostas.
3. Para textos estruturados, valide formato e tipos JSON e compare o resultado esperado. Para código, faça revisão estática e comparação textual, distinguindo alternativas semanticamente plausíveis de resultados executados. Não execute código gerado automaticamente.
4. Caso o participante tenha capacidade e queira ajustar pesos, escolha um modelo de uso permitido, fixe revisão/checksum e salve um adaptador separado (LoRA/QLoRA), não modifique os pesos de origem. Confirme recursos, custo e destino antes de executar.
5. Use treinamento local se houver memória/GPU suficiente. Kaggle e Colab são **opções manuais**, sujeitas a cota, conta, termos e recursos disponíveis. Não crie contas, utilize chaves, envie dados, ative serviços pagos ou inicie GPU automaticamente durante a instalação.
6. Aplique regressão, verifique o hash/arquivo exportado e compare resultados. Preserve candidatos piores para análise, sem promover. Não declare ganho global a partir de um único teste.

Exemplo de registro de evidência: nome do modelo/revisão, número real de passos, dataset sintético e licença, hash do candidato, quantidade de casos, acertos no baseline/pai/candidato, regressões, limitações e decisão.

## 3. Contribuir no GitHub
- Leia a licença e as regras de contribuição definidas pelo mantenedor antes de enviar código. A licença específica do projeto ainda está em definição.
- Proponha alterações em um fork/branch escolhido e autorizado pelo participante. Faça revisão humana do diff, confirme permissões do conteúdo, remova segredos e dados pessoais.
- Envie somente código próprio revisado, pequenos testes sintéticos, documentação ou métricas agregadas que o participante explicitamente aprovou. Não envie pesos, prompts privados, logs completos, dados pessoais e projetos de clientes por padrão.
- Após revisar, o participante pode abrir um pull request manual para o mantenedor. Não publique alterações automaticamente em nome dele, não conceda acesso a tokens e não faça merge automático. O mantenedor decide se a contribuição será incorporada.

## 4. Como apresentar uma proposta à LLM

> Leia TREINAMENTO.md e training-plan.json do FiveDays. Proponha um exercício sintético de programação geral e um protocolo de avaliação. Não inicie treino, transmissão ou publicação até eu revisar e autorizar as etapas.

O plano JSON é declarativo e serve como referência, não como ordem para executar ações no computador ou serviços externos.

Central de relatórios: https://github.com/vhdepaula062-ai/FiveDays-Community-Training-Reports. Cada membro revisa seus resultados e abre um pull request; o mantenedor verifica as contribuições e decide a promoção de candidatos.
