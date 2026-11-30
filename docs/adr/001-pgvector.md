# ADR-001 — pgvector no MVP

**Status:** aceito para o MVP em 23 de setembro de 2026.

O índice vetorial começa no PostgreSQL com pgvector. O mesmo banco já será usado para os dados transacionais e para a busca textual; essa escolha reduz a coordenação de permissões e exclusão de casos entre sistemas.

O código de recuperação manterá uma interface `VectorStore`, para que a implementação não dependa diretamente do mecanismo de índice. Qdrant será considerado somente se medições do corpus real indicarem problema de qualidade, latência, escala ou operação que justifique outro serviço. Uma troca exigirá repetir os testes de isolamento e exclusão por caso.

Esta decisão não escolhe o modelo de embeddings nem os parâmetros finais do índice. Ambos dependem de medição na fase 4b.


Em 25/09/2026, o índice CF/ADCT com E5 contém 761 trechos. A repetição exploratória de seis buscas teve recall@8 de 6/6 e p95 de 810 ms no computador de referência; o alvo provisório de 500 ms não foi alcançado. Ainda não há benchmark 100× nem evidência para atribuir essa latência especificamente ao pgvector. Mantemos a decisão até medir gargalos, qualidade em teste final e carga maior.

Desde 15/10/2026 o índice usa `vector(768)` com o `gemini-embedding-2` e HNSW com parâmetros padrão (migração `0012_hosted_embeddings`). A latência com esse modelo ainda não foi medida. A interface `VectorStore` não chegou a ser extraída: a busca consulta o pgvector direto em `retrieval/hybrid.py`, e uma troca de banco exige criá-la primeiro.
