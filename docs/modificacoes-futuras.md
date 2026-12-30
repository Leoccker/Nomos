# Modificações futuras — corpus jurídico e divisão dos textos

**Estado:** propostas para depois do MVP. CC, CDC, CLT, CP, CPC, CPP, CTN, a EC 141/2026 e 16 leis de uso frequente já entraram no corpus ([lista](caminho-para-produto.md#quais-fontes-do-planalto-entram)); o restante deste arquivo registra decisões de expansão e não declara que outras fontes já foram importadas ou validadas.

Este documento complementa o [plano de implementação](../plano-implementacao.md). O escopo segue o [caminho para produto](caminho-para-produto.md), e a [matriz de aceite](../matriz-aceite.md) define as evidências de conclusão de cada requisito. As propostas de contexto, remissões e revisão de atualizações abaixo detalham a evolução do corpus; os compromissos trazidos do plano devem ser preservados em cada expansão. O estado do MVP e as escolhas técnicas já realizadas devem ser conferidos em [mvp.md](mvp.md) e nos ADRs. A direção do produto está em [caminho para produto](caminho-para-produto.md).

## Ampliar a cobertura sem cadastrar todas as leis manualmente

- Expandir o corpus por áreas e casos de uso, começando pelas normas já previstas no [plano de implementação](../plano-implementacao.md): Código Civil, CDC, CLT, Código Penal e CPC. Leis específicas entram quando forem necessárias e avaliadas. Para o caso fictício de recusa de matrícula por discriminação racial, a Lei nº 7.716/1989 é uma candidata: ela contém a pena prevista para a conduta; o Código Penal trata das regras gerais de aplicação da pena.
- Tratar cada norma como uma fonte própria, mesmo quando várias aparecem juntas numa coletânea ou em um *Vade Mecum*. Um código é um diploma legal; uma coletânea não substitui as versões oficiais das normas. Evitar importar um volume inteiro como se fosse uma lei única.
- Automatizar a coleta e atualização **em lotes**, a partir de fontes oficiais. Registrar, para cada norma, URL de origem, data da coleta, hash do arquivo, versão do parser e identificadores dos dispositivos. Validar a completude antes de ativar um índice novo e manter as versões já citadas acessíveis.
- Mostrar na interface quais normas estão disponíveis. Quando a pergunta depender de uma lei ausente ou de vigência não verificada, informar o limite da cobertura e abster-se de afirmar uma resposta jurídica sem base.

## Dividir o conteúdo conforme o tipo de documento

**Princípio:** primeiro extrair a estrutura, depois criar os chunks. Não é necessário um algoritmo completamente diferente para cada lei; usam-se estratégias por tipo de fonte e adaptadores de extração para peculiaridades de cada norma ou formato.

| Tipo de fonte | Unidade principal e divisão de trechos | Referência preservada |
|---|---|---|
| Leis e códigos | Artigo com caminho hierárquico e rubrica, quando houver; dividir artigos extensos em parágrafos/incisos e, apenas se necessário, em sentenças. | Norma, artigo, subdivisão, redação/versão e situação temporal conhecida. |
| Jurisprudência futura | Separar ementa, relatório, fundamentos e dispositivo quando a estrutura estiver identificável. | Tribunal, decisão, data, seção e situação conhecida. |
| Contratos enviados pelo usuário | Cláusula e subcláusula; evitar que uma quebra de página interrompa a unidade lógica. | Documento do caso, versão, cláusula e intervalos de origem por página, com posições no texto extraído. |
| Outros documentos do caso | Títulos e seções, quando detectáveis; usar parágrafos/páginas como alternativa quando não houver estrutura confiável. | Documento do caso, versão e localização no arquivo. |

O [índice público atual](../backend/src/nomos/retrieval/index_corpus.py) parte dos artigos da CF/ADCT e usa uma [divisão genérica](../backend/src/nomos/retrieval/chunking.py) baseada em 220 palavras para textos longos. Essa regra não garante o limite de tokens do modelo e pode ultrapassar 220 palavras ao acrescentar o cabeçalho. O [processamento dos arquivos do caso](../backend/src/nomos/documents/worker.py) aplica essa divisão dentro de cada página. São limitações atuais a considerar na evolução do chunking.

**Orçamento de tokens:** medir a entrada completa com o tokenizer do modelo de embedding, incluindo cabeçalho, rubrica, prefixo de embedding e tokens especiais. O alvo inicial de aproximadamente 512 tokens previsto no plano deve respeitar o limite efetivo do modelo; o serviço atual está configurado para 512 tokens. Reservar espaço para esses elementos antes de dividir o corpo e verificar o tamanho final, sem depender de truncamento silencioso. Comparar tamanhos alternativos no conjunto de desenvolvimento e registrar o tokenizer, sua revisão e o orçamento na identidade do índice.

**Trechos entre páginas:** hoje, o armazenamento e as evidências documentais usam um único `page_no`. Preservar uma cláusula que atravessa páginas exige adaptar a extração, o armazenamento, o contrato das citações e o leitor de documentos. Cada chunk deverá manter uma lista ordenada de intervalos de origem, com página e posições inicial/final no texto extraído da versão imutável. O trecho citado deve conservar esse mapeamento para abrir e destacar todas as partes correspondentes. A migração deve manter as citações existentes resolvíveis na versão original, sem recalcular suas posições a partir de uma nova extração.

## Recuperar o contexto necessário de cada trecho

Guardar a relação entre inciso/parágrafo e artigo, entre subcláusula e cláusula, e entre excerto e seção de origem. Ao recuperar um trecho, avaliar a inclusão do caput, de condições e de exceções que sejam necessárias à sua interpretação. O cabeçalho identifica a origem, mas não substitui essas passagens.

O contexto complementar deve conservar seus próprios identificadores, versões e intervalos, passar pelos mesmos filtros de autorização e temporalidade e caber no orçamento total de contexto da geração. Evitar repetições quando vários resultados dependem da mesma passagem. Se uma condição necessária não puder ser recuperada ou incluída, registrar a insuficiência em vez de apresentar a regra como completa.

**Aceite:** perguntas sobre um inciso, uma exceção e uma subcláusula recuperam as condições necessárias; cada passagem usada pode ser aberta pela citação; a expansão respeita o orçamento de contexto e não inclui dados de outro caso.

## Resolver referências a outros dispositivos

Identificar remissões explícitas, como “conforme o art. X”, e registrar o dispositivo de origem e o destino quando este puder ser determinado com segurança. Resolver essas referências sobre o corpus já importado e autorizado, respeitando a data da consulta e a versão aplicável. Referências ambíguas ou a normas ausentes devem aparecer como lacunas; não inferir que a norma referenciada integra o corpus.

Limitar a expansão por quantidade de dispositivos, profundidade e orçamento de tokens, com detecção de ciclos e eliminação de resultados repetidos. Os limites serão escolhidos no desenvolvimento. Uma referência encontrada no texto não autoriza downloads, abertura de URLs ou execução de instruções. Se a conclusão depender de um destino indisponível, a resposta deve indicar base insuficiente para essa conclusão.

**Aceite:** cobrir destinos disponíveis, ausentes e ambíguos, referências circulares e limites atingidos. A evidência complementar deve participar da validação das afirmações e conservar versão, hash e trecho citado.

## Revisar e publicar atualizações do corpus

1. **Coletar e preservar a origem.** Guardar o arquivo bruto, URL, data e hash por snapshot. Reutilizar snapshots fixados nos testes. Conforme o pipeline do plano, conferir conteúdo esperado no download para rejeitar páginas de desafio que retornem HTTP 200.
2. **Conferir a completude.** Comparar os identificadores extraídos com um manifesto curado independentemente da saída do parser, incluindo artigos sufixados, CF/ADCT separados, rubricas e amostras temporais. O número terminal e a contagem total são diagnósticos auxiliares.
3. **Produzir um relatório de alterações.** Mostrar dispositivos incluídos, alterados ou ausentes em relação ao snapshot anterior, mudanças de hierarquia e metadados temporais. A ausência na extração não deve ser interpretada automaticamente como revogação. Encaminhar diferenças inesperadas e vigência ambígua à revisão e registrar responsável, data, decisão e pendências da aprovação.
4. **Construir uma geração inativa do índice.** Registrar hashes das fontes, versões do parser, chunker e tokenizer, modelo/revisão de embedding e parâmetros. Mudança nesses componentes exige avaliar a reconstrução mesmo quando o arquivo de origem permanece igual. O processamento deve permitir retomada e repetição sem duplicar dados publicados.
5. **Validar, ativar e permitir retorno.** Após o aceite, trocar atomicamente a geração ativa e manter uma geração anterior compatível para retorno em caso de regressão. O conjunto de fontes, versões e índices lexical/vetorial usados na busca deve ser coerente. Preservar os chunks públicos já citados mesmo quando deixam a busca ativa, inclusive os produzidos pela geração revertida.

**Aceite:** simular falha durante a construção, atualização incompleta, repetição do lote e retorno ao índice anterior. Falhas antes da ativação mantêm o índice anterior utilizável; citações públicas de ambas as gerações continuam resolvíveis. O retorno do índice público não restaura documentos privados nem desfaz exclusões de casos.

## Ajustar a fusão e o portão de suficiência

**Experimento posterior em branch:** reranker local opcional e portão por trecho citável implementados em `experimento/reranker-por-trecho`. Na amostra exploratória, a passagem esperada liberada passou de `10/18` para `12/18`; na fixture de desenvolvimento ficou em `5/6`. Na calibração ampliada proposta, negativas liberadas caíram de `3/9` para `0/9`, mas suportadas bloqueadas subiram de `0/3` para `1/3`. A variante não soma cobertura de artigos diferentes para aprovar uma pergunta e exige perfil calibrado por identidade/escopo; permanece desligada por padrão por falta de validação mais ampla e margem de robustez, além da latência. Comparador, resultados e instruções de ativação estão em [ajuste da recuperação](ajuste-recuperacao.md). Isso não encerra o aceite nem a avaliação de respostas indevidas.

**Andamento em 02/10/2026:** mecanismos de fusão e portão configuráveis implementados, sem reranker. A revisão identificou placares dependentes de empates na FTS e do histórico da conexão; foi adicionado desempate determinístico antes do `LIMIT` e as medições foram repetidas. Na verificação rápida corrigida, o padrão atual liberou a passagem esperada em `10/18`, a variante em `9/18` e o portão histórico em `9/18`; o antigo `8/18` não sustenta a conclusão inicial de piora. O portão lexical ainda pode contar palavras de chunks irrelevantes ou bloquear vocabulário doutrinário; sua correção fica para outra etapa. A fusão conservadora e o resgate semântico desativado permanecem como padrões, sem ganho geral demonstrado que justifique a troca. Resultados, configuração e pendências de aceite estão em [ajuste da recuperação](ajuste-recuperacao.md); esta seção não declara a calibração ou o aceite final concluídos.

**Problema medido.** Na comparação de 02/10/2026 ([ADR-002](adr/002-embeddings-mvp.md), `scripts/comparar_embeddings.py`, 18 perguntas em linguagem jurídica), o `gemini-embedding-001` pôs o dispositivo esperado no top 5 da busca vetorial em 15 perguntas, contra 12 do E5. Mesmo assim, a evidência chegou ao gerador em 9 perguntas com os dois modelos. O gargalo está depois da busca vetorial:

- **Fusão.** O RRF com `k = 60` premia o consenso entre listas, e um acerto que só a lista vetorial encontrou perde posições quando a FTS não o encontra. Exemplo: "imunidade tributária recíproca" ficou em 1º na vetorial e em 6º após a fusão, fora das cinco evidências. A FTS conjuntiva retornou resultados em 1 de 18 perguntas, e quando retorna acrescenta ruído. Vários chunks do mesmo artigo ocupam vagas entre as cinco evidências (10 de 18 perguntas).
- **Portão de suficiência.** `coverage` mede só a fração de termos da pergunta presentes nos três primeiros resultados. Ele bloqueia evidência correta quando a pergunta usa vocabulário ausente do texto legal ("impetração", "requisitos", "quórum") e oscila quando a ordem dos três primeiros muda: ao trocar o modelo, duas perguntas passaram a ser bloqueadas e duas deixaram de ser.

**Proposta.**

1. **Fusão:** comparar no desenvolvimento a remoção da FTS conjuntiva, um RRF ponderado com peso maior para a lista vetorial e valores de `k` diferentes de 60. Limitar a quantidade de chunks do mesmo artigo antes de escolher as cinco evidências, conferindo o efeito em artigos longos, como o art. 5º, em que chunks diferentes trazem incisos diferentes.
2. **Portão:** combinar o sinal lexical com um sinal vetorial, como a similaridade do melhor candidato ou a margem para o seguinte, e avaliar um reranker local como sinal adicional. As escalas de distância diferem entre modelos, então os limiares são calibrados por modelo de embedding. As duas barreiras de abstenção, na recuperação e na geração, permanecem. Um portão mais permissivo transfere carga para a validação das afirmações, por isso as respostas indevidas também precisam ser medidas, não só as abstenções indevidas.
3. **Preservar:** o bônus do artigo citado explicitamente e a cobertura zero quando o artigo citado não está entre os primeiros resultados.

**Restrições.** A fusão é escolhida no desenvolvimento e os limiares na calibração; o teste final continua intocado. Sinais, pesos e limiares entram na identidade da configuração avaliada. Trocar o modelo de embedding exige recalibrar o portão.

**Aceite:** para cada configuração, medir Recall@5 após a fusão, a taxa de perguntas cuja evidência correta chega ao gerador, as abstenções indevidas e as respostas indevidas (perguntas sem base no corpus que passam no portão). Separar perguntas que usam o vocabulário do texto legal das que usam vocabulário doutrinário. `scripts/comparar_embeddings.py` serve como verificação rápida, não como conjunto de avaliação.

## Compromissos do plano a preservar na expansão

### Vigência e consulta histórica — RF14, ensaio E

Separar versão mais recente armazenada, período de eficácia (`valid_from`/`valid_to`) e situação jurídica. A data da coleta e a presença de texto consolidado não comprovam vigência na data da pergunta. Aplicar o filtro temporal antes do ranking e também na recuperação de contexto e remissões. Redações históricas entram em consultas explícitas por `as_of`; lacunas de histórico e de conferência devem ser visíveis. Quando não houver base temporal verificada para a conclusão, informar a limitação e abster-se dessa conclusão.

Preservar marcações históricas na extração e encaminhar ambiguidades à revisão. Reutilizar as amostras temporais do plano e conferir que uma citação antiga abre sua versão mesmo após atualização.

### Jurisprudência com curadoria — RF15, ensaios A/E

Começar pelo catálogo de 20–50 entradas previsto no plano, com fontes oficiais, critério de inclusão, tribunal, identificação, data, snapshot/hash e situação conferida. Incluir pelo menos três entradas com superação documentada e sua fonte de comprovação. Situação não verificável permanece `indeterminada`; material `superada` não fundamenta silenciosamente resposta atual.

Congelar o catálogo antes de dividir a avaliação. A divisão por ementa, fundamentos e dispositivo deve preservar a origem de cada excerto e evitar tratar um argumento citado no relatório como conclusão do tribunal.

### Qualidade de extração e anotações — RF05/RF20/RF23, ensaio J

Preservar os estados de processamento e a qualidade por página. Só versões `ready`/`partial` entram na busca; páginas sem extração aproveitável ficam excluídas e sinalizadas. Avaliar OCR com texto de referência e amostras humanas, além da existência de caracteres. Um chunk entre páginas não pode esconder uma página ilegível nem unir passagens distantes como se fossem contínuas.

Citações e grifos continuam ligados ao texto extraído de uma versão imutável. Reprocessar com outro extrator exige preservar a representação antiga e suas âncoras; restaurar uma versão não desloca grifos de outra. O leitor previsto no plano mostra texto extraído, sem prometer destaque sobre a diagramação do PDF original.

### Navegação, citações e suporte das respostas — RF03/RF12/RF13, ensaios C/H/I

Manter a árvore navegável e a busca textual independentes do chat para cada nova norma. A URN identifica o dispositivo; `source_version_id`, `chunk_id`, `content_sha256` e `quoted_text` fixam a evidência usada. As citações devem distinguir legislação, jurisprudência e documento do caso, com prévia e abertura da versão correta, inclusive por teclado e no celular.

Validar o suporte de cada afirmação pelas passagens recuperadas. Identificador existente e trecho literal correto não demonstram, sozinhos, que a conclusão é sustentada. Texto gerado só é exibido depois da validação; afirmações sem suporte são removidas ou reparadas e, se nenhuma permanecer, o resultado é `insufficient_basis`. Manter avaliação humana de suporte, correção e fidelidade temporal, conforme o plano.

### Isolamento, sigilo e exclusão — RN01, ensaios F/K/L

Aplicar autorização por usuário/caso antes da recuperação e em toda expansão de contexto, remissão, prévia e exportação. Repetir testes entre usuários e entre dois casos do mesmo usuário ao alterar extratores, índices ou caches. Novos jobs devem revalidar o caso antes de publicar; excluir o caso remove também novos chunks, vetores, arquivos temporários e caches. Restaurações de backup reaplicam as exclusões antes de liberar acesso.

Desde 15/10/2026, todos os casos, inclusive os confidenciais, geram embeddings com o `gemini-embedding-2` ([ADR-002](adr/002-embeddings-mvp.md)). O modo confidencial retorna `evidence_only` quando há base ou `insufficient_basis` quando não há, sem geração externa. Textos recuperados são dados não confiáveis: testar documentos e decisões com instruções maliciosas, mantendo a validação de evidências e a política de egresso. Logs de revisão e operação devem registrar metadados necessários sem copiar conteúdo privado.

### Medição e funcionalidades dependentes do corpus — ensaios B/D/G/H

Comparar FTS puro, recuperação vetorial e híbrida com RRF no corpus ampliado; medir também o efeito do contexto complementar e das remissões. Registrar latência por etapa, memória, custo e tempo de indexação, com hardware e carga documentados. Reutilizar as metas e os cenários do ensaio G, relatando falhas. Pgvector permanece a referência; avaliar outro banco apenas diante de um problema medido, conforme o [ADR-001](adr/001-pgvector.md).

As escolhas provisórias de embedding e geração já estão registradas nos [ADR-002](adr/002-embeddings-mvp.md) e [ADR-003](adr/003-geracao-hospedada.md). Reavaliá-las com o corpus ampliado e registrar a decisão antes de abrir o teste final. Os candidatos citados no plano não substituem automaticamente as escolhas atuais. Feedback de usuários alimenta triagem e revisão humana; não vira rótulo automático nem altera o teste final congelado.

A incorporação e avaliação do CPC precedem a futura contestação cível (RF17), que mantém as mesmas regras de evidência e fica indisponível no modo confidencial. Exportações preservam versões e estados das respostas; referências ABNT usam metadados conhecidos e sinalizam lacunas. Outros tipos de peça dependem do respectivo corpus; RF16 e RF19 permanecem fora do escopo, e prazos continuam manuais conforme RF22.

## Ordem de implementação e verificação

1. Escolher o próximo conjunto de normas e os tipos de documentos efetivamente suportados, com critérios de aceite e dependências. Priorizar contexto de caput/cláusula e revisão de atualizações antes de ampliar a recuperação por remissões. Preservar o recorte do MVP até a expansão ser aceita.
2. Criar ou adaptar extratores estruturais por fonte/formato e validar snapshots, manifestos e metadados temporais. Para leis, conferir artigos, parágrafos, incisos, rubricas e particularidades do plano (numeração do Código Civil, sufixos da CLT, rubricas do Código Penal e separação CF/ADCT). Na expansão completa, respeitar a sequência de validação CDC → CF → CP → CLT → CC → CPC, aproveitando os testes existentes.
3. Aplicar estratégias de chunking por tipo de fonte, preservando identificador do dispositivo ou seção, versão, posição no original e texto exato usado na citação. Validar o orçamento total de tokens e os intervalos de origem, incluindo trechos entre páginas. Implementar contexto complementar e, depois, remissões com os mesmos filtros de autorização e temporalidade. Versionar o parser, o chunker e o tokenizer junto com o índice.
4. Preparar a avaliação conforme a seção [Verificação do plano](../plano-implementacao.md#verificação): congelar as partições de desenvolvimento (50%), calibração (25%) e teste final (25%) antes dos experimentos, mantendo exemplos quase duplicados na mesma partição. Uma mudança de corpus exige uma nova versão completa do conjunto de avaliação antes de reiniciar os experimentos; não ajustar os exemplos de teste em função de resultados já observados.
5. Comparar chunking, modelos e parâmetros somente no desenvolvimento; ajustar o limiar de abstenção apenas na calibração. Medir Recall@5/@10, MRR e nDCG@10 por fonte/norma/área, correção das citações, respostas indevidas e falsas abstenções, além do custo e tempo de indexação. Escolher a configuração conforme os critérios do plano, incluindo Recall@10 de desenvolvimento e os limites de desempenho. Conferir também cortes que alterem o sentido e citações de trechos entre páginas. Congelar a configuração e o limiar antes de executar o teste final uma única vez para essa versão do experimento.
6. Executar os ensaios aplicáveis de extração, citações, vigência, isolamento, exclusão, modo confidencial, conteúdo malicioso e usabilidade. Só ativar o novo índice após revisar o relatório de alterações e as evidências de aceite e verificar o retorno à geração anterior. Registrar resultados e limitações na matriz de aceite, preservando as citações antigas.

**Critério de aceite:** entradas de embedding respeitam o orçamento total de tokens; citações abrem a versão e todos os intervalos corretos, inclusive entre páginas; atualizações preservam citações antigas; e perguntas fora da cobertura recebem aviso claro de base insuficiente. O aceite deve apresentar as métricas e verificações previstas no plano, com a separação entre desenvolvimento, calibração e teste final preservada.

## Evidências adicionais para encerrar cada expansão

| Mudança | Evidência mínima |
|---|---|
| Contexto complementar | Inciso/exceção/subcláusula recuperados com suas condições, fontes navegáveis e orçamento respeitado. |
| Remissões | Destinos disponíveis, ausentes, ambíguos e circulares tratados; limites e filtros de data/caso preservados. |
| Atualização do corpus | Manifesto conferido, diferenças revisadas, ativação/retorno ensaiados e citações antigas acessíveis. |
| Nova fonte ou formato | Extração e localização verificadas; lacunas temporais, estruturais e de OCR visíveis. |
| Mudança na recuperação | Comparação no desenvolvimento, limiar na calibração e teste final intocado até o congelamento. |
| Integração com o produto | Navegação e citação utilizáveis; evidências dos ensaios C/E/F/H/I/J/K/L aplicáveis registradas. |

Para cada entrega, registrar versão do corpus e do conjunto de avaliação, configuração do índice/modelos, data, hardware, resultados e falhas. Cumprir os itens correspondentes da matriz antes de declarar a expansão concluída.
