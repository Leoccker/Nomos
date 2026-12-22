# Fusão e portão de suficiência — implementação e medição

> **Atualização de 21/12/2026:** com o `gemini-embedding-2`, as leis passam pelo portão por similaridade, não mais por cobertura. Ver o [plano do corpus](superpowers/plans/2026-12-21-corpus-outras-legislacoes.md). O texto abaixo registra o experimento anterior.

## Estado em 02/10/2026

Implementados RRF ponderado, controle da FTS conjuntiva, diversidade por artigo e portão lexical/semântico compartilhado pelo chat e pela verificação rápida. **A ativação da fusão experimental e do resgate semântico continua pendente de uma avaliação representativa.** Não foi adicionado reranker.

**Retificação após revisão:** o placar inicial de `8/18` da variante dependia da ordem de resultados empatados na FTS e do histórico da conexão. A conclusão inicial de piora baseada nesse número foi retirada. As medições abaixo foram repetidas após adicionar desempate determinístico: na geração atual do índice, o padrão atual liberou `10/18`, a variante `9/18` e o portão histórico de três resultados `9/18`. Esses números não equivalem a respostas juridicamente validadas.

O padrão preserva a fusão anterior: `k=60`, pesos lexical/vetorial `1/1`, FTS conjuntiva habilitada e limite de 30 chunks por artigo, sem redução efetiva das listas de até 30 candidatos. O portão considera as **cinco evidências efetivamente enviadas ao gerador**, não os três primeiros resultados nem os oito candidatos recuperados.

## O que foi feito

- Criado `backend/src/nomos/retrieval/ranking.py` para centralizar a fusão, a diversidade por artigo, a decisão de suficiência e a identidade da configuração.
- Adaptada a recuperação em `hybrid.py` para conservar a similaridade vetorial, aceitar a configuração e devolver os sinais e a decisão do portão; o chat passou a consumir essa decisão. A cobertura lexical ganhou uma janela configurável para avaliar as cinco evidências.
- Acrescentadas variáveis de configuração em `.env.example` e `docker-compose.yml`, sem alterar o `.env` existente.
- Ampliado `evaluate.py` com comparação de fusões, baseline histórico separado do padrão atual, calibração por identidade/escopo e contagem da passagem dentro do menu realmente enviado ao gerador.
- Adaptado `scripts/comparar_embeddings.py` para usar a mesma política do runtime, comparar antes/depois e permitir `--local-only`, sem chamadas ao Gemini.
- Adicionado desempate por `pc.id` antes do `LIMIT` nas listas FTS e vetoriais públicas/privadas e na consulta por artigo explícito, preservando seus critérios principais. A comparação Gemini também desempata por ID. Prepared statements não foram desativados no runtime; a correção é na ordenação das consultas.
- Atualizada a identidade para `weighted-rrf-sufficiency-v2`; versão, limite de evidências e `retrieval_tiebreak=chunk_id_ascending` participam do fingerprint, além dos parâmetros.
- Adicionados testes de ranking, suficiência, integração da recuperação, métricas e contrato de ordenação das consultas; executada a suíte de 72 testes, a comparação de desenvolvimento/calibração, a verificação rápida e seis execuções controladas das 18 perguntas. Resultados e limitações estão registrados neste documento e em `modificacoes-futuras.md`.

**O que não foi feito:** não foi adicionado reranker, não foi ampliado ou reindexado o corpus, não foi acessado o teste final e não foram ativados os parâmetros experimentais no `.env` ou em um serviço de produção. A implementação disponibiliza as opções, mas não declara ganho de qualidade ou aceite final.

## Comportamento e salvaguardas

- A busca vetorial conserva a similaridade cosseno (`1 - distância`) separada do score RRF. O score da fusão não é usado como similaridade.
- O resgate semântico exige um limiar configurado para **modelo, revisão e escopo** exatos e o piso lexical configurado. Sem perfil correspondente, somente a cobertura lexical pode liberar evidência. Não há limiar universal ou transferência automática para outra revisão/modelo/escopo.
- O artigo citado explicitamente conserva o bônus de `1.0`. Se ele não estiver nas cinco evidências, a cobertura é zero e o portão não pode ser liberado por similaridade de outro artigo. Quando presente, o suporte lexical e semântico é medido nas evidências desse artigo, não emprestado de outro dispositivo.
- A diversidade usa norma, artigo e versão. Artigos citados explicitamente são isentos do limite para preservar seus diferentes incisos; documentos privados não recebem um limite por artigo. Os ranks das listas públicas e privadas permanecem independentes.
- Pesos, limites, perfis e versão da política aparecem nos metadados de recuperação, com fingerprint SHA-256. Filtros de autorização, versões correntes, modo confidencial e validação das afirmações permanecem. O caminho de perguntas contextuais sobre o caso conserva suas verificações próprias.

## Configuração

Os padrões conservadores estão em `.env.example` e são encaminhados ao serviço `api` pelo Compose. Uma variante **experimental**, ainda não recomendada como padrão:

```dotenv
NOMOS_RRF_K=10
NOMOS_RRF_LEXICAL_WEIGHT=1
NOMOS_RRF_VECTOR_WEIGHT=3
NOMOS_FTS_CONJUNCTIVE=false
NOMOS_ARTICLE_CHUNK_LIMIT=2
```

O piso lexical do resgate é `NOMOS_SEMANTIC_LEXICAL_FLOOR=0.10`; o limiar lexical continua `NOMOS_COVERAGE_THRESHOLD=0.60`. Os perfis são JSON em `NOMOS_SEMANTIC_THRESHOLDS`, no formato `{"modelo@revisao":{"public":limiar}}`. Os escopos aceitos são `public`, `case` e `all`. `{}` desativa o resgate. Uma calibração pública não habilita o resgate em documentos privados ou no escopo misto.

O valor `0.88` foi ensaiado para `intfloat/multilingual-e5-small@614241f622f53c4eeff9890bdc4f31cfecc418b3`, apenas no escopo `public`. **Não foi ativado:** seis exemplos de calibração não sustentam um perfil de produção, sobretudo sem negativas jurídicas próximas e exemplos doutrinários revisados.

### O que ficou habilitado por padrão

O portão de cinco evidências, suas salvaguardas e o desempate determinístico fazem parte do comportamento padrão do código. **A fusão experimental não ficou como padrão**, e o resgate semântico permanece desligado (`NOMOS_SEMANTIC_THRESHOLDS={}`). A FTS conjuntiva continua habilitada e os pesos continuam iguais. Os padrões foram mantidos porque não há ganho de qualidade demonstrado que justifique a troca; o placar inicial instável de `8/18` não é usado como justificativa.

### Como ativar para experimentar

1. Em um ambiente de desenvolvimento, adicionar ou substituir no `.env` as cinco variáveis do bloco experimental acima. Isso ativa a fusão ponderada e o limite de dois chunks por artigo, mas **não** ativa o resgate semântico.
2. Para ensaiar também o resgate semântico, configurar separadamente o perfil. Este é o exemplo **experimental** efetivamente medido, não uma recomendação de produção:

   ```dotenv
   NOMOS_COVERAGE_THRESHOLD=0.60
   NOMOS_SEMANTIC_LEXICAL_FLOOR=0.10
   NOMOS_SEMANTIC_THRESHOLDS='{"intfloat/multilingual-e5-small@614241f622f53c4eeff9890bdc4f31cfecc418b3":{"public":0.88}}'
   ```

   O perfil só vale para essa revisão exata e para consultas com `scope="public"`. Ele não habilita o sinal vetorial em `scope="all"` ou `scope="case"`; esses escopos exigem calibração própria. Uma mudança de modelo/revisão também exige outro perfil calibrado.
3. Com banco, embeddings e demais pré-requisitos já operacionais, reconstruir e recriar somente a API para incorporar o código e as variáveis:

   ```bash
   docker compose up -d --build --no-deps api
   ```

   Apenas `docker compose restart api` não aplica mudanças nas variáveis do `.env`. Os comandos desta seção são instruções para ativação manual; não foram executados para habilitar a variante.
4. Conferir `retrieval.configuration`, `semantic_threshold` e `sufficient` nos metadados da resposta e repetir as verificações de desenvolvimento/calibração. Não usar o teste final para decidir parâmetros.

### Como voltar aos padrões conservadores

Restaurar no `.env` os valores abaixo, ou remover as respectivas sobrescritas para usar os defaults do Compose, e recriar a API com o comando anterior:

```dotenv
NOMOS_RRF_K=60
NOMOS_RRF_LEXICAL_WEIGHT=1
NOMOS_RRF_VECTOR_WEIGHT=1
NOMOS_FTS_CONJUNCTIVE=true
NOMOS_ARTICLE_CHUNK_LIMIT=30
NOMOS_COVERAGE_THRESHOLD=0.60
NOMOS_SEMANTIC_LEXICAL_FLOOR=0.10
NOMOS_SEMANTIC_THRESHOLDS='{}'
```

Essas alterações de ranking e portão não exigem reindexação. O retorno aos padrões mantém o portão de cinco evidências; não restaura o portão histórico de três resultados.

## Medições exploratórias

Corpus CF/ADCT do MVP, manifesto `constitution.json` com SHA-256 `d65a0e6ab27defd41af12b47130ddb9f2c6e48045d0695fa743504d53f36e52e`. Modelo/revisão E5 identificados acima. Fixture `retrieval_dev.json`, SHA-256 `c594ca3adec2ea95550200f44d1a69a4ab188a7b170df4ab5daf341b00125792`: seis perguntas de desenvolvimento e seis de calibração, sendo três positivas e três negativas. A fixture permanece inalterada.

### Por que as medições iniciais não eram reproduzíveis

As consultas FTS ordenavam somente por `ts_rank_cd DESC`, sem desempate antes de cortar os 30 resultados. No diagnóstico de leitura houve resultados empatados nas 18 perguntas e empate na fronteira do `LIMIT 30` em 16 delas. Na conexão compartilhada com prepared statements, foram observadas execuções com planos genéricos e customizados; a mudança de plano alterava os candidatos empatados retornados.

Antes da correção, mantendo os mesmos vetores e parâmetros:

| Condição de conexão | Padrão atual: liberada ao gerador | Variante: liberada ao gerador |
|---|---:|---:|
| Conexão física nova por pergunta | 9/18 | 9/18 |
| Conexão compartilhada, prepared statements desligados | 9/18 | 9/18 |
| Conexão compartilhada, prepared statements habilitados | 9/18 | 8/18 |

Na pergunta 9, um chunk do art. 121 aparecia na 23ª posição da FTS nas duas primeiras condições e desaparecia da lista na terceira. Isso alterava a composição do top 5 e a cobertura lexical da variante de `0.67` para `0.50`, mudando a decisão do portão. O `8/18` era um resultado possível da implementação sem desempate, não evidência suficiente de uma regressão intrínseca da fusão.

A correção ordena empates por ID do chunk em ordem crescente **antes** do `LIMIT`. As medições anteriores, incluindo a tabela de desenvolvimento/calibração, foram substituídas por execuções dessa política v2. O portão e seus limiares não foram alterados nesta correção.

### Desenvolvimento e calibração após o desempate

| Fusão | Artigo esperado no top 5 (desenvolvimento) | Artigo esperado liberado (desenvolvimento) | Falsas abstenções / falsas liberações (calibração, só lexical) |
|---|---:|---:|---:|
| Fusão histórica, agora com desempate, portão de três resultados | 5/6 | 5/6 | 0/3 / 0/3 |
| Padrão atual: mesma fusão, portão de cinco evidências | 5/6 | 5/6 | 0/3 / 0/3 |
| Remover apenas conjuntiva | 4/6 | 4/6 | 0/3 / 0/3 |
| `k=60`, pesos `1/2`, limite 2, sem conjuntiva | 4/6 | 4/6 | 0/3 / 0/3 |
| `k=20`, pesos `1/2`, limite 2, sem conjuntiva | 5/6 | 5/6 | 0/3 / 0/3 |
| `k=10`, pesos `1/3`, limite 2, sem conjuntiva | 5/6 | 5/6 | 1/3 / 0/3 |
| `k=10`, pesos `1/3`, limite 2, com conjuntiva | 5/6 | 5/6 | 1/3 / 0/3 |

Sem resgate semântico, a variante `k=10` continua bloqueando uma das três perguntas respondíveis da calibração. Perfis de similaridade foram ensaiados somente na pequena partição de calibração, e cada resultado publica sua própria identidade, modelo, revisão e escopo. Isso não sustenta um limiar de produção; nenhum perfil foi ativado.

### Verificação rápida após o desempate

Resultados com E5 local e ordenação corrigida em todas as configurações:

| Configuração | Passagem esperada no top 5 e menu | Passagem esperada liberada ao gerador |
|---|---:|---:|
| Fusão histórica + portão histórico de três resultados | 12/18 | 9/18 |
| Padrão atual: mesma fusão + portão de cinco evidências | 12/18 | 10/18 |
| Variante `k=10`, pesos `1/3`, limite 2, sem conjuntiva | 12/18 | 9/18 |
| Mesma variante + limiar semântico experimental `0.88` | 12/18 | 9/18 |

**Conclusão restrita à geração medida:** a variante empata com o portão histórico em `9/18`, mas libera uma passagem esperada a menos que o padrão atual (`9/18` contra `10/18`). O antigo `8/18` não é repetido com as consultas corrigidas. Adicionar um desempate também muda quais candidatos empatados são escolhidos, inclusive no baseline; por isso os totais corrigidos não precisam coincidir com os obtidos apenas desligando prepared statements. Não há alegação de superioridade ou piora geral.

O limite real do portão lexical permanece:

- Na pergunta 17, sobre a gestante, o padrão atual conta “provisória” em chunks do art. 62, sobre medidas provisórias. Esse ruído sobe a cobertura para `0.75`; a variante não conta esse termo em seu top 5 e fica em `0.50`, bloqueando a passagem correta. Portanto, a queda nessa pergunta não demonstra que a variante recuperou evidência pior.
- Na pergunta 9, a variante recupera a passagem esperada e passa com cobertura `0.67`, mas parte dos termos vem de outros dispositivos do top 5. Isso não comprova suporte por uma única passagem.
- Na pergunta 6, o trecho esperado sobe da 5ª para a 1ª posição, mas “quórum” e “aprovação” não aparecem literalmente nos chunks; a cobertura continua `0.33` e o portão bloqueia a evidência correta.
- Na pergunta 2, “mandado de segurança” é recuperado, mas “requisitos” e “impetração” não aparecem literalmente; a cobertura permanece `0.50` e bloqueia a evidência.
- Na pergunta 13, a passagem esperada fica na 5ª posição com a fusão conservadora; o portão de cinco evidências a libera e o histórico de três resultados a bloqueia. Essa é a liberação adicional que leva o padrão atual a `10/18` nesta ordenação.

O portão soma palavras de diferentes chunks sem verificar se elas sustentam a pergunta. Essa limitação **não foi corrigida nesta etapa**. O resgate em `0.88` não resolveu os bloqueios da verificação rápida: por exemplo, os melhores candidatos das perguntas 2 e 6 têm similaridades aproximadamente `0.863` e `0.856`, abaixo desse limiar.

### Estabilidade verificada

Foram executadas as 18 perguntas em três condições de conexão — nova por pergunta, compartilhada sem prepared statements e compartilhada com prepared statements — e em duas ordens de execução, normal e invertida: seis execuções, totalizando 108 consultas avaliadas. Os vetores de consulta foram mantidos fixos para isolar a ordenação lexical. As listas completas de candidatos e os resultados por pergunta foram idênticos nas seis execuções, não somente seus totais.

O SHA-256 da serialização canônica dessas listas/resultados foi `fa462a0f7d66c042c9dbd846acc64020d179ff39bc42f95a0d8fce22a893c9cb` em todas as execuções. Geração pública medida: `8691f314-6bd7-447d-a505-28d411270893`. Fingerprints v2 das configurações: padrão atual `ef2ad928806cf1305ba3200d11edb464d6807d15486193fdc4459752d7e49ff9`; variante sem resgate `767bbe1963546041193cc435f52d02adc72972437c7e50175632d67471b706a0`. A verificação vale para essa geração; uma reconstrução pode gerar outros IDs e precisa ser avaliada novamente.

As 18 perguntas não foram transformadas em conjunto de avaliação ou usadas para escolher um limiar. “Liberada ao gerador” é uma simulação do portão e do menu de trechos, não uma resposta gerada e validada. Na fixture de desenvolvimento a métrica é por artigo; `snippet` opcional permite medir a passagem. Os exemplos existentes não têm estratos de vocabulário rotulados, portanto não há alegação de melhoria doutrinária ou de superioridade geral.

## Reproduzir e concluir o aceite

No ambiente do backend, com um usuário e caso autorizados, executar `python -m nomos.retrieval.evaluate --user-id UUID --case-id UUID --compare-fusion`. `NOMOS_EVAL_DATASET` pode apontar para um conjunto **somente de desenvolvimento/calibração** revisado. O comando publica Recall@5 por artigo/passagem, liberação da evidência, cortes por `vocabulary` quando disponíveis e falsas abstenções/liberações do portão. Não gera respostas nem lê a partição final.

Para a verificação rápida, executar `python scripts/comparar_embeddings.py --local-only` com acesso ao banco e ao serviço de embeddings. Ela usa a mesma fusão e portão do runtime; nenhuma chamada ao Gemini é feita nesse modo.

Pendências de aceite: ampliar/revisar os conjuntos com vocabulário textual e doutrinário, negativas jurídicas próximas e escopos privado/misto; escolher a fusão no desenvolvimento; calibrar os perfis somente na calibração; avaliar também respostas geradas indevidas, não apenas liberações do portão. Só depois congelar configuração e limiares. **O teste final permanece intocado.**

Verificação da implementação: 72 testes do backend aprovados no Python 3.12, incluindo ranking, preservação de artigos explícitos, isolamento de perfis por identidade/escopo, contabilização dos menus de trechos e desempate antes do `LIMIT`. Os testes de consulta verificam o SQL emitido; a estabilidade em empates reais foi conferida separadamente no banco conforme o protocolo acima. A suíte emite avisos do PDFium no encerramento; não houve falha de teste. `git diff --check` também passou.

## Experimento seguinte: reranker por trecho

Implementado na branch `experimento/reranker-por-trecho`, sem commits e sem ativação em produção. As alterações anteriores ainda não commitadas acompanharam a criação da branch; não foram descartadas.

O reranker opcional usa `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, revisão `1427fd652930e4ba29e8149678df786c240d8825`, em CPU. Foi escolhido um modelo multilíngue menor para o experimento local; a tentativa inicial de baixar o BGE travou e seu contêiner temporário foi encerrado. Referência do modelo: https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1.

Depois da fusão, no máximo 30 candidatos são avaliados. Cada entrada do modelo é a pergunta e **um dos seis trechos literais efetivamente disponíveis no menu do gerador**; cabeçalhos de recuperação e instruções não citáveis não são usados. O candidato recebe o maior logit entre seus trechos. A reordenação é determinística, com prioridade para o artigo explicitamente solicitado. O menu e a resolução das citações permanecem iguais, evitando índices divergentes.

Com `NOMOS_RERANKER_ENABLED=true`, a suficiência exige um logit acima do limiar calibrado para **modelo, revisão e escopo exatos**, após filtrar artigos explícitos. Não há aprovação alternativa por soma lexical nem por similaridade E5. A cobertura lexical continua nos metadados apenas como diagnóstico. Perfil ausente implica abstenção; serviço indisponível/retorno inválido implica erro 503 no chat, sem fallback permissivo. A validação posterior de afirmações/citações e as barreiras próprias de perguntas contextuais continuam existentes; estas últimas não foram recalibradas por este experimento.

O cliente aceita somente HTTP para `reranker` ou loopback, sem credenciais, caminho, query ou fragmento, e não usa proxies de ambiente. O Compose não publica a porta do serviço no host; a inferência permanece local. O serviço reutiliza a imagem de embeddings, carrega um modelo separado sob demanda e tem limites de 6 GB/4 CPUs. Não há reindexação nem mudança do corpus.

### Medir e ativar manualmente

O comparador `scripts/comparar_reranker.py` faz transação explicitamente somente-leitura sobre CF/ADCT. Usa a calibração da fixture de desenvolvimento mais seis **negativas jurídicas propostas, ainda sem revisão humana**, envolvendo CPC, CC, CP, CLT, Lei 12.016 e CTN. Escolhe o limiar somente nessa calibração, priorizando evitar liberações negativas e depois reduzir abstenções; em empate nesses erros, escolhe o menor limiar, evitando restrição adicional sem benefício medido. A pontuação calibrada vem do próprio portão, incluindo o filtro de artigo explícito. Identidades de embeddings/reranker devem permanecer constantes em todas as consultas, inclusive depois da calibração.

Com os serviços de banco e embeddings disponíveis:

```sh
docker compose --profile reranker up -d --build --no-deps reranker
docker compose run --no-deps --rm -T \
  -v "$PWD:/workspace:ro" -e PYTHONPATH=/workspace/backend/src \
  --entrypoint python api /workspace/scripts/comparar_reranker.py
```

O JSON informa a configuração calibrada, resultados da fixture, verificação exploratória de 18 perguntas, falsas liberações/abstenções, identidade do índice/modelos e tempos por pergunta. **Não produz respostas geradas, não acessa documentos privados e não abre o teste final.** As 18 perguntas não participam da escolha do limiar; não são uma partição final independente.

Para ativar somente após revisão dos resultados (atualizado em 05/10/2026, etapa 7), configurar no `.env`:

- `NOMOS_RERANKER_ENABLED=true` e `NOMOS_RERANKER_PASSAGE_GATE=true`;
- `NOMOS_RERANKER_SCOPES=public` para o ensaio gradual (o padrão `public,case,all` preserva o comportamento histórico da flag);
- `NOMOS_RERANKER_REORDER=false` para a política fusão + trecho, que pontua só as cinco evidências lidas pelo portão;
- as mesmas opções de orçamento, glossário e regra de aspas da execução que calibrou o perfil;
- `NOMOS_RERANKER_THRESHOLDS` com o objeto `runtime_profile` da política escolhida, em `calibrations` do JSON do comparador.

Então recriar a API. O perfil do portão por trecho carrega `policy`, a identidade da decisão para a qual o corte foi calibrado. Com qualquer outra configuração (ordenação, orçamento, menu, fusão, glossário ou regra de aspas), o portão não reconhece o perfil e o escopo selecionado se abstém; perfis numéricos antigos nunca valem para ele. Não copiar um limiar arbitrário. Uma calibração `public` não autoriza os escopos `case`/`all`; eles precisam de avaliações próprias. Escopos não selecionados usam o portão padrão, e perguntas contextuais sobre o caso sempre usam o portão padrão. Cada resposta registra a política aplicada em `retrieval.retrieval_policy`. Para retornar ao padrão, usar `NOMOS_RERANKER_ENABLED=false` e recriar a API, sem reindexar. Nenhuma dessas ativações foi executada nesta implementação.

Os fingerprints passam a versão v3, incluindo os limites de 30 candidatos/seis trechos e os perfis do reranker. Isso não altera as métricas históricas v2 registradas acima nem o comportamento do padrão desligado.

### Resultado medido do reranker

Execução real somente-leitura sobre o mesmo índice `8691f314-6bd7-447d-a505-28d411270893`, com E5 na revisão `614241f622f53c4eeff9890bdc4f31cfecc418b3` e reranker na revisão fixada acima. Foram 36 consultas: 12 de calibração (três suportadas, três negativas fora do domínio, seis negativas jurídicas propostas), seis de desenvolvimento e 18 exploratórias. A inferência do serviço temporário rodou offline, com modelo previamente baixado; ele foi encerrado depois da medição. Nenhuma API de geração foi chamada.

| Medida | Padrão atual | Reranker por trecho |
|---|---:|---:|
| Passagem esperada no top 5 e menu, amostra exploratória | 12/18 | 13/18 |
| Passagem esperada liberada ao gerador, amostra exploratória | 10/18 | **12/18** |
| Passagem liberada, fixture de desenvolvimento | 5/6 | 5/6 |
| Negativas liberadas na calibração | 3/9 | **0/9** |
| Suportadas bloqueadas na calibração | 0/3 | 1/3 |

Na amostra exploratória, passaram a ser liberadas as perguntas sobre **mandado de segurança, quórum da emenda e inelegibilidade reflexa**. A pergunta sobre **estabilidade da gestante** deixou de passar, apesar de a passagem correta continuar no top 5/menu. Portanto houve ganho líquido de duas liberações de passagem, não solução completa: ainda faltam cinco passagens no top 5/menu e uma é bloqueada.

O limiar escolhido somente na calibração foi `-0.1977961957454681` (logit bruto, não probabilidade). Configuração medida: fingerprint `731736b8c1bde75ca3e20c0d7c80d5000285547ee4ed7467eaa6184b2b1bd7d1`. A pergunta suportada sobre férias recebeu melhor logit aproximadamente `-3.131`, enquanto a negativa sobre usucapião recebeu `-0.198`. Há sobreposição real: simplesmente baixar o limiar para resgatar todas as suportadas também libera negativas. Além disso, o corte está imediatamente acima de uma negativa da calibração: **não há margem de robustez demonstrada**, e `0/9` nesse conjunto não prova segurança fora dele.

Durante a validação, o desempate inicial do comparador escolhia o maior limiar entre soluções com os mesmos erros de calibração (`6.753`), bloqueando desnecessariamente outras consultas. Um teste reproduziu o problema; o desempate foi corrigido para o menor limiar que mantém esses erros, sem consultar as 18 perguntas para escolher o corte. A tabela acima vem de uma nova execução completa após essa correção, não da execução intermediária.

O tempo adicional de reranking, incluindo chamadas locais e preparação dos menus, foi em média **10,6 segundos por pergunta**, máximo **16,5 segundos** nessa execução CPU com quatro threads. Esses tempos não incluem a busca/embedding E5 nem geração e não são um benchmark de latência de produção.

**Conclusão:** melhorou neste diagnóstico, mas continua experimental e desligado por padrão: amostra pequena, negativas ainda sem revisão humana, uma suportada a mais bloqueada na calibração, custo de latência e falta de margem/validação em escopos privado/misto. Relevância por trecho não comprova que uma afirmação jurídica decorre da fonte; a avaliação de respostas geradas indevidas continua pendente.

Resultado completo local: `/tmp/nomos-reranker-resultados-final.json`, SHA-256 `b9420ff5bf77c0e07a4877e6fd522968afdbc9f10aad39c27160699ce5d72ef1`. A fixture original permaneceu inalterada, SHA-256 `c594ca3adec2ea95550200f44d1a69a4ab188a7b170df4ab5daf341b00125792`. Verificação final: **93 testes aprovados**, incluindo restrição de destinos, mudança de identidade, artigo explícito, perfis por escopo, integração/autorização, baseline sem reranker e desempate da calibração. A suíte emite aviso de depreciação do TestClient/HTTPX; não houve falha. Compose validado sem imprimir variáveis e `git diff --check` aprovado.
