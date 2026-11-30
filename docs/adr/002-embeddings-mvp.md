# ADR-002 — embeddings do MVP

**Status:** em vigor a revisão de 15/10/2026 (`gemini-embedding-2` para todos os casos). As seções anteriores registram o histórico: E5 local de 24/09/2026 e a política de 02/10/2026, ambos substituídos. Reavaliar no conjunto revisado antes do teste final.

O índice CF/ADCT usa `intfloat/multilingual-e5-small` local, em CPU, com vetores de 384 dimensões. Consultas recebem o prefixo `query:` e trechos recebem `passage:`. A identidade do índice inclui modelo, revisão do snapshot e versão do chunker. O índice novo é ativado somente após todos os trechos serem gravados.

O BGE-M3 foi iniciado no mesmo computador, mas a indexação em CPU avançou apenas 32 de 574 trechos na experiência inicial após vários minutos. Por isso, o E5 pequeno foi usado para viabilizar a primeira medição completa. Essa observação não é uma comparação controlada de qualidade entre modelos. O índice E5 concluído tem **761 trechos de 411 artigos consolidados** da CF/ADCT; os artigos revogados continuam navegáveis, mas não entram na recuperação padrão.

No Intel Core i5-1135G7, 8 CPUs lógicas e 15 GiB de RAM, o conjunto exploratório de **6 consultas de desenvolvimento** obteve recall@8 de **6/6** após acrescentar busca lexical conjunta à fusão RRF. Latência da busca pública: mediana **557 ms**, p95 observado **761 ms**. O alvo provisório do plano é p95 menor que 500 ms, portanto ainda não foi atingido. Antes do ajuste, eram 5/6, mediana 140 ms e p95 228 ms. A partição separada de **6 exemplos de calibração** obteve 6/6 de classificação com limiar de cobertura lexical 0,60; o limiar 0,25 classificou 3/6. O valor 0,60 é um ponto inicial conservador, não uma estimativa estatisticamente robusta.

Os 12 exemplos são pequenos e contêm frases próximas às fontes. Não foi aberto nem criado um conjunto de teste final nesta etapa. A avaliação do projeto completo exige perguntas anotadas por pessoa, variantes parafraseadas, documentos de caso, negativas difíceis, concorrência, memória e tempo de indexação. O E5 grande e o BGE-M3 continuam candidatos para uma comparação controlada quando houver orçamento de CPU/tempo; não há motivo medido para trocar pgvector agora.

Em 25/09/2026, repetimos as seis buscas com E5 e índice aquecido: recall@8 **6/6**, mediana **384 ms**, p95 **810 ms**. Na mesma execução, a calibração classificou 6/6 com limiares 0,60 e 0,80. Em 15 solicitações por nível, a resposta local validada teve p95 **648 ms** com um cliente e **1250 ms** com cinco clientes; o primeiro evento SSE teve p95 19/33 ms, respectivamente. Todas as 30 respostas foram `evidence_only`; não há custo ou latência de gerador hospedado nesta medição. As perguntas repetidas e a amostra pequena não sustentam metas de produção. Detalhes: `docs/avaliacao-mvp.md`.

## Revisão de 02/10/2026 — embeddings hospedados fora do modo confidencial

**Decisão de política:** embeddings passam a seguir a mesma regra de envio externo da geração (ADR-003). O corpus público (CF/ADCT) pode usar um modelo hospedado. Casos normais também podem, com plano pago e aviso na interface. Casos confidenciais continuam exclusivamente locais. A escolha do modelo segue em aberto: o E5 pequeno continua ativo até que uma comparação no conjunto de desenvolvimento justifique a troca.

**Justificativa.** A regra anterior, "vetores de documentos de caso nunca saem da máquina", é mais rígida que a prática do mercado jurídico. Escritórios já armazenam peças, inclusive de processos em segredo de justiça, em serviços como Google Drive e Microsoft 365 sob contrato corporativo. O segredo de justiça (CF, art. 5º, LX; CPC, art. 189) restringe quem acessa o processo, não onde os arquivos ficam. O sigilo profissional é um dever de resultado do advogado, e a proteção de dados sensíveis (LGPD, art. 11) exige contrato e segurança adequados. Por isso, o sistema dá ao advogado o controle sobre o envio: o modo confidencial atende clientes, contratos ou políticas de escritório que proíbem processamento externo. A diferença em relação à geração é o volume. A geração envia até 30 trechos por pergunta; embeddings hospedados enviariam todos os trechos dos documentos do caso na indexação, além de cada pergunta. Dados reais exigem o plano pago, porque o plano gratuito da Gemini API pode usar as entradas para melhorar produtos do Google. O plano gratuito fica restrito a testes com o corpus público e documentos fictícios.

**Consequências técnicas, ainda não implementadas.** A coluna `vector(384)` (migração 0008) e a checagem de 384 dimensões em `embedding_client.py` impedem outro modelo no mesmo índice. Um caso confidencial que consulta "todas as fontes" precisa buscar a CF no espaço vetorial local. Logo, o corpus público exigirá dois índices ativos, um hospedado e um local, e a busca escolherá o índice conforme a confidencialidade do caso. `retrieval_index` e `private_vector` já registram modelo e revisão.

**Comparação exploratória.** Usamos 18 perguntas em linguagem jurídica, escritas para este diagnóstico, cada uma com o dispositivo esperado. O `gemini-embedding-001` (768 dimensões, tarefas `RETRIEVAL_DOCUMENT`/`RETRIEVAL_QUERY`) substituiu apenas a lista vetorial; FTS, RRF e limiar de cobertura ficaram iguais. A indexação dos 761 trechos usou o plano gratuito e encontrou limites por minuto (HTTP 429) resolvidos com espera. Script: `scripts/comparar_embeddings.py`.

| Medida (18 perguntas) | E5 pequeno | Gemini |
|---|---|---|
| Dispositivo esperado em 1º na busca vetorial | 9 | **12** |
| Dispositivo esperado no top 5 da busca vetorial | 12 | **15** |
| Top 5 após RRF, com o trecho no menu do gerador | 11 | **13** |
| Evidência chega ao gerador (limiar de cobertura 0,60) | 9 | 9 |

O Gemini recuperou termos doutrinários ausentes do texto constitucional que o E5 não encontrou: "cláusulas pétreas" (2º), "imunidade recíproca" (1º), "direito processual" (1º contra 10º). O resultado final não mudou porque o gargalo passou a estar depois da busca vetorial. Primeiro, o RRF rebaixa acertos que só a lista vetorial encontrou: imunidade recíproca caiu de 1º para 6º. Segundo, o limiar de cobertura lexical bloqueia evidência correta quando a pergunta usa palavras ausentes do texto, e ainda oscila conforme os três primeiros resultados mudam. Com o Gemini, duas perguntas passaram a ser bloqueadas e duas deixaram de ser. "Anterioridade nonagesimal" falhou com os dois modelos. Amostra pequena, perguntas e alvos definidos pelo próprio projeto: diagnóstico, não estimativa de qualidade.

**Próximos passos:** antes de trocar o modelo, revisar a fusão (peso da lista vetorial, remoção da FTS conjuntiva, que retornou resultados em 1 de 18 perguntas) e o portão de suficiência (considerar a proximidade vetorial calibrada, não só a sobreposição lexical). Em seguida, repetir a comparação no conjunto de desenvolvimento ampliado, junto com um modelo local maior (BGE-M3 ou E5 grande).

## Revisão de 15/10/2026 — somente `gemini-embedding-2`

**Decisão:** o E5 local foi removido. Toda busca vetorial usa o `gemini-embedding-2` (768 dimensões, tarefas `RETRIEVAL_DOCUMENT`/`RETRIEVAL_QUERY`, vetores normalizados), **inclusive nos casos confidenciais**. A geração continua bloqueada no modo confidencial pela `EgressPolicy` (ADR-003): esses casos recebem só trechos (`evidence_only`) ou abstenção. A decisão foi do autor do projeto, com plano pago da Gemini API, para simplificar a operação (sem serviço de embeddings em CPU) e usar o modelo com melhor recuperação medida.

**Isso substitui a regra de 02/10** de que casos confidenciais seriam exclusivamente locais. Agora, perguntas e trechos de documentos de **todos** os casos são enviados ao Google para gerar vetores, e a implantação precisa de `GEMINI_API_KEY` e `NOMOS_HOSTED_EGRESS_APPROVED=true` para indexar ou buscar. A interface avisa isso na criação do caso. Clientes, contratos ou políticas que proíbam qualquer processamento externo deixam de ser atendidos pelo modo confidencial.

**Medição de 15/10/2026** com `scripts/comparar_embeddings.py` (as mesmas 18 perguntas exploratórias, mesma FTS, RRF e portão):

| Medida (18 perguntas) | E5 pequeno | `gemini-embedding-001` | `gemini-embedding-2` |
|---|---|---|---|
| Dispositivo esperado em 1º na busca vetorial | 9 | 12 | **15** |
| Dispositivo esperado no top 5 da busca vetorial | 12 | 15 | **17** |
| Top 5 após RRF, com o trecho no menu do gerador | 13 | **15** | 14 |
| Evidência chega ao gerador (portão atual) | 12 | **14** | 13 |

O `gemini-embedding-2` é o melhor na busca vetorial; na etapa final as diferenças entre os modelos hospedados são de uma pergunta, dentro do ruído de uma amostra tão pequena. Os limiares do portão por reranker não dependem do modelo de embedding, mas foram calibrados com candidatos do E5; recalibrar com o conjunto ampliado continua pendente.

**Consequências técnicas.** A migração `0012_hosted_embeddings` fixa as colunas em `vector(768)` e apaga os vetores E5 (as citações guardam o texto citado e a versão da fonte, e continuam legíveis). Rode `index-public` depois de migrar. Os vetores dos documentos de caso são gerados na primeira busca do caso. Sem modelo local de reserva, uma falha do Google (HTTP 429/5xx após duas novas tentativas) faz a busca falhar com HTTP 503. Os testes de integração e a CI usam o adaptador determinístico de `docker-compose.test-embeddings.yml`, apontado por `NOMOS_EMBEDDING_URL`, e não chamam o Google.
