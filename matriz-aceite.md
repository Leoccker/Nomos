# Matriz de aceite — Nomos

Esta matriz traduz [`requisitos.md`](../requisitos.md) em evidências observáveis. O requisito continua sendo a fonte de verdade de escopo; o [plano](plano-implementacao.md) detalha implementação e ensaios A–L. Uma linha só é concluída com demonstração e registro do resultado, não pela existência de uma tela. RF16 e RF19 permanecem fora do escopo.

| Requisito | Demonstração mínima | Fase / ensaio |
|---|---|---|
| RF01 | Pergunta em português retorna `answered` com claims e fontes, ou abstenção justificada. | 4 / C,D |
| RF02 | Descrição de fatos usa modo `situacao` e apresenta dispositivos aplicáveis com o mesmo portão de evidência. | 4 / C,D |
| RF03 | Toda claim apresentada abre a passagem, versão e trecho exatos das três classes de fonte. | 4 / C,E |
| RF04 | Criar, renomear e listar caso; excluir com confirmação e zero dado privado ativo, inclusive após retentativa/restauração. | 1,7 / F |
| RF05 | PDF/DOCX/TXT mostram estados, método/qualidade de extração e falha sem indexação silenciosa. | 1 / J |
| RF06 | Dois casos do mesmo usuário e casos de usuários diferentes não cruzam memória, busca, cache ou jobs. | 1,4 / F |
| RF07 | Corpus fixo e contexto do caso aparecem com escopo explícito; sem documento de outro caso. | 2–4 / A,F |
| RF08 | Conversa reabre no caso correto com status e citações preservadas. | 4 / F |
| RF09 | Login, logout, recuperação de acesso e papel de membro permitem/negam operação conforme autorização. | 1 / F |
| RF10 | Exportação preserva status, versão e citações; resumo gerado passa pelo portão C e modo confidencial não chama LLM externa. | 6 / C,K |
| RF11 | Pergunta sem cobertura vira `insufficient_basis`, inclusive no caso confidencial; com cobertura confidencial vira `evidence_only` sem geração externa. | 4 / D,K |
| RF12 | Navegar texto integral por hierarquia e pesquisar sem iniciar chat. | 3 / A,I |
| RF13 | Clique repetido em fonte abre versão exata e destaca trecho legal, jurisprudencial ou documental. | 4 / C,E,I |
| RF14 | Consulta atual/histórica distingue última redação, eficácia e status; ausência histórica é informada. | 2,3 / E |
| RF15 | Consultar entradas STF/STJ/súmulas com identificação/fonte/status; `superada` não fundamenta resposta atual. | 2–4 / E |
| RF17 | Contestação cível em rota própria, editável e exportável, com claims/fonte; indisponível em caso confidencial. | 5 / C,K |
| RF18 | Referência ABNT usa metadados da versão citada e assinala lacunas sem fabricar campos. | 6 / C |
| RF20 | Seleção arbitrária de texto cria grifo/anotação na versão; restaurar versão não move grifos de outra. | 5 / J,I |
| RF21 | Criar/remover tags e filtrar casos sem alterar escopo de acesso. | 1 / F |
| RF22 | Criar/editar/remover evento com data, descrição e responsável; UI avisa que prazo é manual. | 6 / I |
| RF23 | Enviar v2 preserva v1; restaurar v1 troca ponteiro atual sem alterar citações/grifos históricos. | 1,5 / J |
| RF24 | Feedback é salvo nos quatro status e separado por status no relatório; não contamina holdout. | 4,8 / D |

| Requisito | Evidência mínima | Ensaio |
|---|---|---|
| RNF01 | p95 de busca, primeiro progresso e resposta validada sob carga/hardware documentados; falhas reportadas. | G |
| RNF02 | Claims sem suporte ou com ID fabricado não chegam ao cliente; prompt hostil não burla o portão. | C,L |
| RNF03 | Inventário/retenção documentados; exclusão e restauração sem ressurgimento; egresso minimizado. | F,K,L |
| RNF04 | RLS/pool, criptografia, gestão de chaves, temporários e backup ensaiados. | F,K |
| RNF05 | Rotas sem violações críticas, fluxo de teclado e tarefas humanas com sucesso/tempo registrados. | H,I |
| RNF06 | Benchmark com corpus real e sintético 100× registra qualidade, p95, memória e deleção por caso. | B,G / ADR-001 |
| RNF07 | Reinício de API/worker e falha do provedor preservam dados confirmados, exibem erro e permitem retentativa. | G,J |
| RNF08 | Fluxos principais utilizáveis em 375/768/1024/1440/1920 px, inclusive leitor e citação. | I |
| RNF09 | Acesso/alteração/exportação/exclusão constam do log, sem texto pessoal integral; papel runtime não altera log. | F |
| RN01 | Sentinelas de casos nunca cruzam busca, histórico, caches, jobs ou exportações. | F |
| RN02 | Seis normas e jurisprudência compartilhadas são somente leitura para usuário comum; corpus do caso é privado. | A,F |
| RN03 | Cada claim jurídica tem evidência recuperada e suporte validado; sem suporte, abstenção. | C,D,L |

**Regra de encerramento:** registrar versão do corpus e do dataset, configuração de índice/modelo, data, hardware, resultado e falhas de cada ensaio. Metas não atingidas são relatadas; não se muda o teste final depois de vê-lo.

## Estado do recorte MVP em 25/09/2026

O MVP usa apenas CF/ADCT; esta tabela registra evidência do recorte e não encerra requisitos do projeto completo. Os itens fora desse recorte continuam abertos.

| Área | Evidência no MVP | Estado |
|---|---|---|
| Corpus, contas, documentos e isolamento | `smoke.sh`, `smoke_stage23.py` e `smoke_stage45.py`; parser e 13 testes unitários | Implementado e verificado localmente |
| Citações e abstenção | Vetores reais E5 com recall@8 6/6 em seis consultas exploratórias; claims falsas e instrução hostil rejeitadas nos testes | Funcional; validade jurídica e generalização pendentes |
| Exclusão e recuperação | `smoke_stage6.py`: job em andamento, `pg_dump`, blobs, backup cifrado e ledger de exclusão reaplicado | Verificado em Compose descartável; procedimento de produção pendente |
| Desempenho | Busca E5 p95 810 ms na repetição de seis consultas; resposta local p95 648 ms (1 cliente) e 1250 ms (5 clientes), 15 amostras cada | Meta provisória de busca p95 < 500 ms não atingida |
| Geração hospedada e custos | Zero chamadas no caso confidencial com gerador espião; sem provedor configurado | Chamada real e custo externos pendentes |
| Avaliação final e usabilidade | 24 perguntas em rascunho; ferramenta de congelamento testada sinteticamente; interface inspecionada em 375/1024/1366 px | Revisão humana, holdout final e tarefas com usuário pendentes |

Consulte [`docs/avaliacao-mvp.md`](docs/avaliacao-mvp.md) para método, limites e roteiro da revisão.
