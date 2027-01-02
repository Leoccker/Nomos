# Matriz de aceite — Nomos

Esta matriz traduz os requisitos definidos no TCC (documento que não está neste repositório) em evidências observáveis. O escopo do produto está em [caminho para produto](docs/caminho-para-produto.md); o [plano](plano-implementacao.md) detalha a implementação e os ensaios A–L. Uma linha só fica concluída com demonstração e registro do resultado, não pela existência de uma tela. RF16 e RF19 continuam fora do escopo.

A coluna **Estado** vale para 30/11/2026, com o recorte CF/ADCT:
- **Implementado:** existe e passa no ensaio automático indicado, mas ainda depende da avaliação final e humana.
- **Parcial:** parte da demonstração mínima falta.
- **Não iniciado:** nada foi implementado.

| Requisito | Demonstração mínima | Fase / ensaio | Estado |
|---|---|---|---|
| RF01 | Pergunta em português retorna `answered` com claims e fontes, ou abstenção justificada. | 4 / C,D | Implementado (`smoke_stage45.py`); qualidade jurídica não avaliada |
| RF02 | Descrição de fatos usa modo `situacao` e apresenta dispositivos aplicáveis com o mesmo portão de evidência. | 4 / C,D | Implementado (`smoke_stage45.py`) |
| RF03 | Toda claim apresentada abre a passagem, versão e trecho exatos das três classes de fonte. | 4 / C,E | Parcial: legislação e documento do caso; jurisprudência ausente |
| RF04 | Criar, renomear e listar caso; excluir com confirmação e zero dado privado ativo, inclusive após retentativa/restauração. | 1,7 / F | Implementado (`smoke_stage23.py`, `smoke_stage6.py`) |
| RF05 | PDF/DOCX/TXT mostram estados, método/qualidade de extração e falha sem indexação silenciosa. | 1 / J | Implementado (`smoke_stage23.py`) |
| RF06 | Dois casos do mesmo usuário e casos de usuários diferentes não cruzam memória, busca, cache ou jobs. | 1,4 / F | Implementado (`smoke_stage23.py`, `smoke_stage45.py`) |
| RF07 | Corpus fixo e contexto do caso aparecem com escopo explícito; sem documento de outro caso. | 2–4 / A,F | Implementado com CF/ADCT; demais normas pendentes |
| RF08 | Conversa reabre no caso correto com status e citações preservadas. | 4 / F | Implementado (`smoke_stage45.py`) |
| RF09 | Login, logout e recuperação de acesso funcionam; só o dono do caso opera nele e outro usuário é negado e auditado. | 1 / F | Implementado (`smoke_stage23.py`); compartilhamento entre usuários retirado em 17/10/2026 |
| RF10 | Exportação preserva status, versão e citações; resumo gerado passa pelo portão C e modo confidencial não chama LLM externa. | 6 / C,K | Não iniciado |
| RF11 | Pergunta sem cobertura vira `insufficient_basis`, inclusive no caso confidencial; com cobertura confidencial vira `evidence_only` sem geração externa. | 4 / D,K | Implementado (`smoke_stage45.py`); limiar pendente de recalibração |
| RF12 | Navegar texto integral por hierarquia e pesquisar sem iniciar chat. | 3 / A,I | Implementado para CF/ADCT |
| RF13 | Clique repetido em fonte abre versão exata e destaca trecho legal, jurisprudencial ou documental. | 4 / C,E,I | Parcial: legislação e documento; jurisprudência ausente |
| RF14 | Consulta atual/histórica distingue última redação, eficácia e status; ausência histórica é informada. | 2,3 / E | Parcial: `as_of` no chat, na busca e na leitura de artigos, com redações por período para CF e ADCT; as outras leis só têm o texto atual e informam a falta de histórico |
| RF15 | Consultar entradas STF/STJ/súmulas com identificação/fonte/status; `superada` não fundamenta resposta atual. | 2–4 / E | Não iniciado |
| RF17 | Contestação cível em rota própria, editável e exportável, com claims/fonte; indisponível em caso confidencial. | 5 / C,K | Não iniciado (depende do CPC) |
| RF18 | Referência ABNT usa metadados da versão citada e assinala lacunas sem fabricar campos. | 6 / C | Não iniciado |
| RF20 | Seleção arbitrária de texto cria grifo/anotação na versão; restaurar versão não move grifos de outra. | 5 / J,I | Não iniciado |
| RF21 | Criar/remover tags e filtrar casos sem alterar escopo de acesso. | 1 / F | Não iniciado |
| RF22 | Criar/editar/remover evento com data, descrição e responsável; UI avisa que prazo é manual. | 6 / I | Não iniciado |
| RF23 | Enviar v2 preserva v1; restaurar v1 troca ponteiro atual sem alterar citações/grifos históricos. | 1,5 / J | Parcial: API e ensaio (`smoke_stage23.py`); sem envio de versão nem restauração na interface |
| RF24 | Feedback é salvo nos quatro status e separado por status no relatório; não contamina holdout. | 4,8 / D | Parcial: três estados de negócio; mensagem `error` sem voto; relatório pendente |

| Requisito | Evidência mínima | Ensaio | Estado |
|---|---|---|---|
| RNF01 | p95 de busca, primeiro progresso e resposta validada sob carga/hardware documentados; falhas reportadas. | G | Parcial: medido só com o E5 (busca p95 810 ms, meta 500 ms não atingida); refazer com Gemini |
| RNF02 | Claims sem suporte ou com ID fabricado não chegam ao cliente; prompt hostil não burla o portão. | C,L | Implementado estruturalmente (`test_answer.py`, `smoke_stage6.py`); revisão humana pendente |
| RNF03 | Inventário/retenção documentados; exclusão e restauração sem ressurgimento; egresso minimizado. | F,K,L | Parcial: exclusão e restauração ensaiadas; o caso inteiro vai ao gerador em casos normais e os embeddings são hospedados para todos |
| RNF04 | RLS/pool, criptografia, gestão de chaves, temporários e backup ensaiados. | F,K | Parcial: RLS, AES-GCM, backup cifrado e rotação de chave ensaiados; volumes cifrados pendentes |
| RNF05 | Rotas sem violações críticas, fluxo de teclado e tarefas humanas com sucesso/tempo registrados. | H,I | Parcial: contraste e teclado revisados; sem `axe-core` nem participantes |
| RNF06 | Benchmark com corpus real e sintético 100× registra qualidade, p95, memória e deleção por caso. | B,G / ADR-001 | Não iniciado |
| RNF07 | Reinício de API/worker e falha do provedor preservam dados confirmados, exibem erro e permitem retentativa. | G,J | Parcial: falha do gerador cai no caminho local com aviso; retentativa de extração; reinício não ensaiado |
| RNF08 | Fluxos principais utilizáveis em 375/768/1024/1440/1920 px, inclusive leitor e citação. | I | Parcial: inspecionado em 375/1024/1366 px |
| RNF09 | Acesso/alteração/exportação/exclusão constam do log, sem texto pessoal integral; papel runtime não altera log. | F | Implementado (`smoke_stage23.py`); exportação ainda não existe |
| RN01 | Sentinelas de casos nunca cruzam busca, histórico, caches, jobs ou exportações. | F | Implementado (`smoke_stage23.py`, `smoke_stage45.py`) |
| RN02 | Seis normas e jurisprudência compartilhadas são somente leitura para usuário comum; corpus do caso é privado. | A,F | Parcial: só CF/ADCT |
| RN03 | Cada claim jurídica tem evidência recuperada e suporte validado; sem suporte, abstenção. | C,D,L | Implementado na guarda de serviço; gatilho no banco pendente |

**Regra de encerramento:** registrar versão do corpus e do dataset, configuração de índice/modelo, data, hardware, resultado e falhas de cada ensaio. Metas não atingidas são relatadas; não se muda o teste final depois de vê-lo.

## Funções além dos requisitos

Estas funções foram implementadas para apoiar o fluxo do caso. Não correspondem a um RF próprio e ficam registradas aqui para não ficarem sem evidência:

| Função | Evidência |
|---|---|
| Leis aplicáveis por caso, com nota e trecho, adicionadas pelo chat ou pelo “+” do corpus; o texto entra no contexto do chat | `smoke_stage45.py`, `test_case_law_fragment.py` |
| Perfil do caso (cliente, parte contrária, área, processo, observações) | rotas `/cases/{id}/perfil` |
| Número sequencial curto por caso | migração `0014_case_number` |

## Estado do recorte MVP em 30/11/2026

O MVP usa apenas CF/ADCT. Esta tabela registra a evidência do recorte e não encerra os requisitos do projeto completo.

| Área | Evidência no MVP | Estado |
|---|---|---|
| Corpus, contas, documentos e isolamento | `smoke.sh`, `smoke_stage23.py` e `smoke_stage45.py`, na CI; testes unitários de parser | Implementado e verificado na CI |
| Citações e abstenção | Validação literal de trechos; claims falsas e instrução hostil rejeitadas nos testes; `gemini-embedding-2` com 15/18 no 1º lugar da busca vetorial em amostra exploratória (ADR-002) | Funcional; validade jurídica e generalização pendentes |
| Exclusão e recuperação | `smoke_stage6.py`: job em andamento, `pg_dump`, blobs, backup cifrado e ledger de exclusão reaplicado | Verificado em Compose descartável; procedimento em `docs/operacao-segura.md`, a ativar no servidor |
| Desempenho | Medido com o E5 antes de 15/10/2026: busca p95 810 ms; resposta local p95 648 ms (1 cliente) e 1250 ms (5 clientes) | Meta de busca p95 < 500 ms não atingida; repetir com Gemini |
| Geração hospedada e custos | Gemini integrado em casos normais desde 27/09/2026; `gemini-4-helium` padrão desde 18/12/2026 (mediana de 4 s e cerca de US$ 0,007 por pergunta na [comparação com o hydrogen](docs/experiments/2026-12-18-helium-vs-hydrogen/README.md); antes, `gemini-4-hydrogen`, desde 30/11/2026); zero chamadas no caso confidencial com gerador espião | Custo e latência medidos só em amostra exploratória; repetir no conjunto revisado |
| Avaliação final e usabilidade | 150 perguntas em rascunho; ferramenta de congelamento testada sinteticamente; interface inspecionada em 375/1024/1366 px | Revisão humana, holdout final e tarefas com usuários pendentes |

Consulte [`docs/avaliacao-mvp.md`](docs/avaliacao-mvp.md) para método, limites e roteiro da revisão.
