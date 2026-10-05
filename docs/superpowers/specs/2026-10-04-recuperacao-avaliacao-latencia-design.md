# Melhoria da recuperação, avaliação e latência do chat

Data: 04/10/2026. Base inspecionada: `4a7826d`, branch `experimento/reranker-por-trecho`.
Estado em 05/10/2026: implementação autorizada e parcialmente executada na branch `melhoria/recuperacao-avaliacao-latencia`, criada a partir de `45a1ecb` da `main`. Existem mudanças locais commitadas no código; nenhuma ativação operacional ou promoção foi feita.

## Progresso da implementação em 05/10/2026

O [plano com checkboxes e pendências](../plans/2026-10-04-recuperacao-avaliacao-latencia.md) é o registro detalhado de retomada. As quatro primeiras etapas têm implementação parcial commitada; não estão todas com aceite completo.

- `8e09477`: normalização dos exemplos, distinção artigo/passagem, grupos entre partições e fila de 120 rascunhos. As âncoras positivas foram verificadas no snapshot; revisão humana e acabamento da integração/métricas continuam pendentes.
- `f833a42`: coletor público compartilhado e trilha de perdas/tempos. Falta demonstrar paridade completa em banco descartável e classificar as falhas reais.
- `04a3af6`: menus e scores por opção literal, portão experimental e filtragem de opções nos helpers de geração. Falta integrar o resultado do portão ao chat real, vincular os perfis à política e completar testes de casos adversos.
- `2d35848`: comparação independente de ranking/portão, calibração por variante e escrita de relatórios imutáveis. Falta execução completa do CLI com serviços, matriz de testes completa e artefatos persistentes reais/sintéticos.
- Etapa 5: orçamento `reranker_candidate_limit` (10/20/30) implementado; suíte completa com 111 testes aprovada em Python 3.12. Falta comparação real 10/20/30 e diagnóstico das seis falhas.
- Etapas 6 e 7: ainda não implementadas; deadline/fila/readiness, benchmarks, seleção por escopo e revisão final permanecem pendentes.

Última suíte completa executada: **106 testes aprovados** em Python 3.12, antes de adicionar o teste pendente da etapa 5. A árvore atual inclui esse teste em falha esperada; não deve ser apresentada como totalmente verde. Nenhuma medição real desta branch comprova ganho de qualidade ou latência. Nenhum push/merge da branch, ativação do reranker ou acesso ao teste final foi realizado.

Para retomar, começar pelo teste de orçamento da etapa 5, executar as etapas 6–7 e fechar também as verificações pendentes das etapas 1–4. Os critérios e restrições deste desenho continuam válidos.

## Objetivo e escopo

Melhorar a entrega de evidências pertinentes ao chat, reduzir liberações sem base e tornar o custo de CPU previsível. O usuário confirmou o foco em recuperação, avaliação e latência. Interface geral, ampliação do corpus e novas funcionalidades do MVP ficam fora desta proposta.

O resultado esperado é uma decisão reproduzível sobre manter ou substituir a política atual, acompanhada de diagnóstico por pergunta, métricas de qualidade e tempos completos. Um experimento que não supera o padrão continua desligado; a infraestrutura de avaliação e as correções operacionais ainda são entregas úteis.

## Diagnóstico da base e retificações

O diagnóstico abaixo descreve a base inspecionada em 04/10; os itens 1–6 já receberam alterações parciais nos commits acima. Não confundir limitações da base com o estado final das mudanças ainda em andamento.

1. `hybrid.retrieve` reúne FTS conjuntiva/disjuntiva, vetores e artigos explícitos; aplica fusão, reranker opcional e corte. O retorno não expõe a trajetória dos candidatos por etapa. Não permite distinguir diretamente ausência inicial, corte da fusão, reordenação, menu e portão.
2. `scripts/comparar_reranker.py` usa SQL e conversores de `comparar_embeddings.py`, enquanto o runtime possui suas próprias consultas em `hybrid.py`. Isso cria risco de divergência; não é evidência de que os números atuais estejam errados.
3. A fixture de seis perguntas de desenvolvimento não possui âncoras. O comparador usa `snippet=""`, que coincide com qualquer trecho não vazio do artigo. O `5/6` dessa fixture precisa ser rotulado como medida por artigo.
4. `reranker.rerank` pontua até 30 candidatos × seis trechos, mas conserva apenas o maior score por candidato. `sufficiency` aprova se algum candidato elegível passa; não identifica a opção literal responsável pela decisão.
5. `literal_options` considera os primeiros 3.000 caracteres, ignora fragmentos menores que 45 caracteres e limita cada opção a 700 caracteres. São pontos de possível perda de evidência, ainda não demonstrados como causa das cinco falhas de top 5/menu.
6. O comparador altera ranking e portão juntos. A melhora documentada de 10/18 para 12/18 não isola a contribuição de cada componente. O `0/9` pertence ao conjunto usado para escolher o limiar.
7. `score_passages` envia lotes sequenciais de 16 com timeout de 900 segundos por chamada. O serviço tem um `Lock`, carregamento inicial sob demanda e apenas liveness. É necessário medir inferência, espera e custo dos lotes separadamente antes de atribuir a latência à rede ou ao modelo.
8. **Retificação em 05/10:** `_ask` já converte `RuntimeError`, `httpx.HTTPError` e `ValueError` em 503. A inspeção inicial havia omitido o segundo `except` por truncamento da saída. Ainda é necessário testar o contrato e normalizar payloads malformados, incluindo campos ausentes/tipos inesperados, além de controlar deadline e fila.
9. Perguntas contextuais usam outro caminho em `_ask`, que decide suporte com `case_context_intent` e `legal_case_overlap`. Uma avaliação de consultas públicas diretas não valida esse fluxo.
10. Existem bons pontos de partida: revisão/modelo fixados, identidade de configuração, desempate SQL, RLS, validação de citações, testes e CI com ensaios de integração. Devem ser preservados.

## Alternativas

| Alternativa | Benefício | Limitação | Decisão proposta |
|---|---|---|---|
| Ajustar pesos RRF e limiares imediatamente | Pouca implementação | Pequena amostra, causalidade incerta e risco de ajustar às 18 perguntas | Não priorizar |
| Instrumentar, separar experimentos e otimizar o reranker existente | Permite localizar perdas e comparar qualidade/custo | Requer organizar avaliação e contratos | Recomendada |
| Trocar modelo, embeddings ou chunking de início | Pode aumentar a qualidade | Reindexação ou maior CPU; mistura causas | Considerar somente após diagnóstico |

## Desenho proposto

### Avaliação antes de ativação

Preservar a fixture histórica e as 18 perguntas como regressão exploratória. Aproveitar `review_queue.json` e `freeze_eval.py` para preparar dados revisados. Alvo inicial de trabalho: 60 exemplos de desenvolvimento e 60 de calibração, cada partição com 30 positivos e 30 negativos, distribuídos por vocabulário e dificuldade. Esses números são orçamento de avaliação, não garantia estatística.

Variantes do mesmo tema/dispositivo permanecem na mesma partição. Positivos novos precisam de âncora literal, norma e artigo; negativos precisam de justificativa revisável da ausência de suporte no corpus. Não declarar revisão humana com base em validação automática. O teste final privado permanece fora do trabalho de ajuste.

Relatar separadamente acerto por artigo, âncora no conjunto inicial, âncora no orçamento do reranker, top 5, menu, evidência aprovada e resposta gerada. Métrica por passagem sem âncora deve ser `null` e excluída do denominador, nunca contada como sucesso.

### Fluxo compartilhado e diagnóstico

Extrair apenas as consultas públicas compartilháveis, mantendo autorização, contexto transacional e busca privada no runtime. Avaliadores públicos usam essas mesmas consultas em transação somente-leitura. Não transferir um caminho administrativo sem RLS para a aplicação.

Adicionar uma trilha opcional de diagnóstico para testes e avaliação autorizada. A trilha detalhada não será devolvida pelo chat: registrar IDs, posições, hashes, decisões e tempos; conteúdo público pode compor artefatos, conteúdo privado apenas em ensaio sintético isolado.

### Evidência literal rastreável

Materializar o menu uma vez por candidato. Guardar a nota de cada opção e a opção que aprovou o portão. Geração e resolução de citações consomem o mesmo menu ordenado e imutável. No experimento de portão por reranker, só opções aprovadas contam como evidência aprovada; uma opção correta apenas presente não deve ganhar crédito porque outra abriu o portão.

Isso mede relevância e elegibilidade da evidência. Não substitui a revisão de implicação jurídica nem a validação posterior das afirmações.

### Experimentos controlados

Comparar quatro combinações sobre os mesmos candidatos: fusão + portão lexical; reranking + portão lexical; fusão + portão por trecho; reranking + portão por trecho. Na terceira, calcular scores sem reordenar e decidir apenas sobre as cinco evidências efetivamente selecionadas. Cada combinação que muda distribuição de scores deve ter calibração própria.

Manter E5, corpus e fusão padrão fixos na primeira rodada. Depois medir orçamentos de 10, 20 e 30 candidatos, sem truncar arbitrariamente as opções citáveis. Só ampliar busca ou mudar menu/chunking se a trilha localizar perda naquela etapa.

### Latência e falhas

Remover pontuações duplicadas dentro da mesma pergunta, preservando mapeamento para todas as opções. Medir lote e inferência antes de escolher maior lote. Introduzir deadline total de reranking, fila limitada e readiness do modelo. Não criar cache global de conteúdo privado.

Parâmetros iniciais propostos para ensaio: deadline total de 30 segundos por pergunta, espera máxima de fila de dois segundos, uma inferência ativa e até quatro requisições aguardando por processo. Ao exceder o limite, retornar indisponibilidade controlada sem liberar evidências por um fallback lexical.

### Glossário doutrinário

Acrescentado em 05/10 após a comparação de orçamento: quatro das oito falhas exploratórias ocorrem na coleta inicial, por diferença entre o termo doutrinário da pergunta e a redação da CF. Um glossário curado, versionado e com fonte por entrada liga termos a dispositivos do manifesto e entra na fusão como lista RRF própria, desligado por padrão. É determinístico e funciona no modo confidencial. Detalhes na tarefa 5B do plano.

### Integração gradual

As ablações ficam no avaliador até a seleção. No runtime, habilitar a política nova explicitamente por escopo, começando por `public`. `case` e `all` mantêm a política atual quando não selecionados; escopo selecionado sem perfil válido se abstém. Falha de serviço em escopo selecionado gera erro controlado.

Não habilitar o novo comportamento no caminho contextual com base no placar público. Esse caminho recebe metadados e testes próprios antes de qualquer alteração na decisão de suporte.

## Restrições globais

- Python 3.12; manter FastAPI, PostgreSQL/pgvector, unittest e Docker Compose existentes.
- Corpus público limitado a CF/ADCT; nenhuma reindexação do banco ativo nesta fase.
- Manter E5 e reranker nas revisões fixadas durante comparações.
- Preservar RLS, autorização antes de inferência, versões correntes, modo confidencial e zero egresso nesse modo.
- Manter até cinco evidências e seis opções por evidência no menu de geração inicial.
- Reranker desligado por padrão; não editar `.env` para ativá-lo durante implementação.
- Não abrir teste final privado, fabricar aprovação humana ou usar calibração como resultado independente.
- Não registrar perguntas/documentos privados, tokens ou segredos em logs ou artefatos públicos.
- Mudança de menu, orçamento, modelo ou política exige nova identidade e recalibração do perfil afetado.

## Critérios de decisão

Correção técnica: menu consistente, erros previsíveis, testes de autorização/citação aprovados, avaliação reproduzível e comparação sem contaminação por configuração do ambiente.

Qualidade: publicar ganhos e perdas pareados, falsas liberações/abstenções com denominadores e estratos. Meta de seleção no desenvolvimento: mais passagens aprovadas corretamente, sem aumentar negativas liberadas; se houver troca entre os dois, registrar e submeter a decisão antes de promover. O antigo 12/18 é referência histórica, não meta de otimização.

Latência: medir p50/p95 de busca, reranking e resposta local, frio/aquecido, com um e cinco clientes. Meta inicial proposta: reduzir em pelo menos 50% o tempo médio de reranking em relação à reprodução local do baseline de 30 candidatos/seis opções, sem perder qualidade no conjunto revisado. O valor histórico de 10,6 segundos é referência, não comparação suficiente entre máquinas/execuções. Registrar taxa de indisponibilidade e throughput para não confundir rejeição rápida com melhoria.

Aceite final de qualidade: revisão humana e avaliação independente após congelar escolhas. Automação e avaliação local podem ser implementadas antes dessa revisão; a promoção fica pendente se faltar evidência.
