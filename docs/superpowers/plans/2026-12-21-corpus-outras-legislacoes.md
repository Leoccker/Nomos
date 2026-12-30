# Outras legislações no corpus, com atualização automática — plano

**Estado:** as cinco etapas foram implementadas e medidas em 21/12/2026.

**Objetivo:** incluir CDC, CP, CPC, CC e CLT, de modo que adicionar uma lei seja criar um arquivo e que todas se atualizem sozinhas.

**Decisão central:** cada norma é um manifesto em `backend/data/manifests/`. O manifesto e o HTML versionados no git são a verdade. O banco e o índice são construídos a partir deles, e voltar atrás é um `git revert` seguido de nova publicação.

## O que foi medido em 21/12/2026

As seis páginas do Planalto foram baixadas e passadas pelo parser atual, com ajustes de protótipo fora do repositório.

**1. O corpus atual já está desatualizado** (coleta de 23/09/2026).

| Norma | Artigos novos | Artigos alterados |
|---|---|---|
| CF | 7 (144-A, 144-B, 164-B, 164-C, 165-A, 165-B, 175-A) | 21 |
| ADCT | 3 (126-A, 139, 140) | 3 |
| CDC (fora do produto) | 0 | 1 (art. 57, MP 1.393/2026) |

**2. Texto consolidado não é o mesmo que regra em vigor hoje.** O art. 7º, XIII da CF já mostra 40 horas semanais. Pelo art. 6º da EC 141 (DOU de 16/10/2026), o limite é de 42 horas a partir de 16/12/2026 e só cai para 40 um ano depois. Essa transição não está no texto da CF.

**3. Detectar mudança é barato.** O servidor envia `ETag` e respondeu 304 à requisição condicional (testado no CDC). O SHA-256 bruto muda a cada download, por causa de um token do anti-robô F5 num `<script id="f5_cspm">` no fim da página. Os parágrafos extraídos foram idênticos.

**4. Um parser genérico basta.** O de CF/ADCT, com poucos ajustes, leu as outras cinco normas:

| Norma | Artigos lidos | Trechos para o índice | O que falta tratar |
|---|---|---|---|
| CDC | 130 | 152 | nada |
| CPC | 1.074 | 1.200 | milhar (`Art. 1.072`) |
| CP | 420 | 486 | `A rt. 107`, `Art 187`, rubricas |
| CC | 2.082 | 2.124 | milhar, `Art. 759.(Revogado`, faixa `1.620. a 1.629` |
| CLT | 1.023 | 1.177 | `Art. . 154`, corpo depois do decreto, faltam 12 e 528 |

O índice passaria de 761 para cerca de 5.900 trechos, contando a CF atualizada.

## APIs avaliadas em 21/12/2026

Existem APIs públicas e sem chave, mas nenhuma pode substituir o Planalto sozinha hoje.

| Fonte | O que entrega | Problema encontrado |
|---|---|---|
| **normas.leg.br** (Congresso), `/api/public/normas?urn=...&tipo_documento=maior-detalhe` | CF, ADCT, CC, CPC e EC 141 em JSON, por artigo e inciso, com as redações anteriores e suas datas | No CC, 46 artigos de seguro (757 a 802) aparecem vigentes, mas foram revogados pela Lei 15.040/2024. No CPC faltam as mudanças da Lei 15.484/2026. |
| **normas.leg.br**, `/api/public/binario/{id}/texto` | CDC, CP, CLT e Lei 7.716 só em HTML compilado pela Câmara | Continua exigindo parser. |
| **Senado**, `legis.senado.leg.br/dadosabertos/legislacao/{tipo}/{número}/{ano}.json` | Lista de normas e decisões que alteraram a lei, com o artigo afetado. Trouxe a MP 1.393 no CDC, a Lei 15.040 no CC e as ADPFs sobre os arts. 181 e 182 do CP | Não traz o texto. No CPC não lista nenhuma alteração de 2026. A CF não foi encontrada pelo caminho testado. |

Não foi encontrada documentação oficial da rota `/api/public`, então ela pode mudar sem aviso.

**Decisão:** o texto continua vindo do Planalto, a fonte mais completa nesta comparação. O Senado serve de conferência independente. O normas.leg.br fornece as emendas com regra de transição e, no futuro, o histórico por data.

## Como vai funcionar

**Adicionar uma lei:** criar `data/manifests/<chave>.json` com chave, rótulo, nome, apelidos (`cdc`, `código de defesa do consumidor`), URN, URL e, se preciso, o marcador de início do corpo. Depois, rodar o comando de atualização e recriar os serviços.

**Atualizar:**

1. O serviço `atualizador` consulta o Planalto todo dia com o `ETag` guardado e ignora o que não mudou.
2. Se mudou, corta o script do F5 (e não em `</html>`, que na CF e no CC aparece no meio do texto), grava o HTML, roda o parser e reescreve a parte fixada do manifesto (hash, data, `ETag`, lista de artigos).
3. Mostra um relatório: artigos novos, alterados, revogados e **sumidos**, com o diff do texto. Destaca trechos alterados com "(Vigência)".
4. Compara com a lista de alterações do Senado e avisa quando uma mudança recente de redação não aparece no texto do Planalto. É aviso, não bloqueio, porque a lista do Senado tem lacunas.
5. O próprio serviço importa e indexa, sem revisão prévia. A versão nova só entra no ar quando o índice estiver completo. O relatório fica no log.
6. Uma versão recusada só entra depois que uma pessoa a aceita no repositório.

**O comando para com erro, sem gravar nada, se:** a página não tiver os marcadores esperados, houver artigo duplicado, um artigo sumir sem confirmação explícita ou uma linha parecer artigo e não for reconhecida. A última regra teria apontado todas as falhas da tabela acima.

O manifesto passa a ser gerado pelo parser, então deixa de ser uma conferência independente dele. As travas acima, a lista do Senado e a revisão do diff ocupam esse lugar. Na primeira importação de cada lei, a lista de artigos precisa ser conferida à mão.

## Etapas (um PR cada)

### 1. Comando de atualização e CF em dia (implementada em 21/12/2026)

- `nomos.ingestion.planalto`, só com a biblioteca padrão, baixa, confere e fixa a versão nova. Por enquanto atende CF/ADCT.
- Serviço `atualizador` no compose: confere o Planalto ao subir e a cada 24 horas e publica sozinho. Página quebrada ou dispositivo que some sem revogação é recusado e fica no log; o resto entra no ar sem revisão.
- O hash da fonte nos arquivos de avaliação acompanha a atualização, exceto se uma âncora quebrar ou já houver pergunta aprovada.
- Correção no parser de CF/ADCT: `<p>` sem fechamento fazia o texto seguinte apagar o anterior. Faltavam na base trechos dos arts. 17, 149-C, 155 e 195 da CF e do art. 119 do ADCT.
- Parágrafo ou inciso que some de um artigo sem aviso de revogação bloqueia a atualização. Já pegou um caso: a página do Planalto de 21/12/2026 não traz os §§ 17 e 18 do art. 195, que a EC 143 não revoga e o normas.leg.br mostra em vigor.
- Atualizar CF/ADCT, a âncora "jornada de trabalho" do glossário (a única que quebra) e as contagens em `scripts/smoke.sh` e no README.
- Tirar o nome do arquivo HTML fixo do `docker-compose.yml`.
- Mostrar um aviso nos artigos com "(Vigência)". A EC 141 fica para depois da etapa 3 (ver "Decisões em aberto").

**Aceite:** rodar duas vezes seguidas não gera diff; uma página de desafio simulada é recusada; as 80 âncoras da fila de avaliação continuam no texto (já conferido).

### 2. Publicação sem buraco na busca (implementada em 21/12/2026)

- O `atualizador` publica textos e índice na mesma transação; se a indexação falhar, a versão anterior continua no ar.
- O índice é identificado pelo conjunto de fontes (URN, SHA e versão do parser), já preparado para várias leis.
- Só os trechos que mudaram geram embeddings novos. Num teste com um artigo alterado, foi 1 de 803.
- O índice anterior é apagado na troca. Voltar a um texto antigo também só gera embeddings do que difere. As versões dos artigos ficam no banco, e as citações antigas continuam abrindo.
- HNSW: não perde resultados, porque nunca é usado. O desempate por `id` na ordenação faz o PostgreSQL 16 percorrer todos os trechos, então a busca é exata. Com 8 mil vetores sintéticos, levou cerca de 27 ms. Reavaliar ao mudar a versão do PostgreSQL ou se o corpus crescer muito além disso.

### 3. Fim da suposição "só CF e ADCT", com o CDC como primeira lei nova (implementada em 21/12/2026)

- `ingestion/norms.py` lê chave, rótulo, título, nome, URN e apelidos dos manifestos, e todo o backend usa essa lista. A migração `0015` ficou de fora: copiar esses dados para o banco criaria uma segunda verdade.
- Um parser só, em `ingestion/parser.py`. O texto da CF, do ADCT e do CDC saiu idêntico ao dos parsers antigos, artigo por artigo. Um manifesto é uma página e pode ter mais de uma norma (`starts_after` marca onde começa a segunda).
- `GET /corpus/norms` lista as leis publicadas. Menu, rótulos e busca do frontend vêm dela, então uma lei nova não exige mudança na tela.
- "art. 57 da Lei nº 8.078/90" é reconhecido pelos apelidos, e a conferência de números aceita o número e a data oficiais da norma citada. Ano ou número errado continua derrubando o parágrafo.
- O `atualizador` percorre todos os manifestos. A recusa de uma lei não segura as outras.
- `ingestion/senado.py` avisa no log quando o Senado lista uma alteração que o Planalto não mostra. Só olha mudanças de redação do último ano (180 dias para medida provisória): sem esse filtro seriam 471 avisos nas cinco leis; com ele, nenhum hoje. No CDC de setembro, acusou a MP 1.393. Decisões judiciais ficam de fora, e a CF não tem essa conferência.
- Texto que continua na página, mas riscado, não conta como sumido: é revogação ou medida provisória que caducou.

**Aceite (conferido com gerador simulado e embeddings de teste):** pergunta sobre o art. 57 do CDC cita "CDC, Art. 57"; os testes de CF e ADCT continuam passando. A qualidade da busca com o modelo real fica para a etapa 5.

### 4. As quatro leis restantes (implementada em 21/12/2026)

| Norma | Artigos | Revogados |
|---|---|---|
| CP | 434 | 27 |
| CPC | 1.074 | 1 |
| CC | 2.092 | 75 |
| CLT | 1.027 | 182 |

- Com a EC 141, o corpus tem 5.201 artigos e o índice, 5.790 trechos. Num banco vazio, com embeddings de teste, importar e indexar levou 36 s.
- Nenhum número de artigo falta em nenhuma lei. O texto da CF, do ADCT e do CDC não mudou; só ganharam o nome dos títulos no caminho, o que gera os embeddings deles de novo uma vez.
- O texto foi comparado com o normas.leg.br e com a compilação da Câmara. As diferenças lidas eram redação mais nova no Planalto, trecho riscado por inconstitucionalidade ou atraso da outra fonte. **Não foi uma revisão artigo por artigo.**
- Omissões da página do Planalto, que o Nomos herda: CLT, art. 467, parágrafo único (MP 2.180-35) e um trecho do art. 540; CF, art. 195, §§ 17 e 18. O art. 171-A do CP não tem rubrica lá.
- O índice lateral carrega os 2.092 artigos do CC de uma vez (656 KB, menos de 0,1 s local), agrupa por livro, título e capítulo e rola até o artigo aberto.
- A primeira indexação com o Gemini envia milhares de trechos. Se a cota por minuto acabar, o `atualizador` espera um minuto e continua, até cinco vezes por lote.

### 5. Avaliação e aviso automático (implementada em 21/12/2026)

- **Aviso:** quando uma lei não puder ser conferida ou publicada, a tela dela mostra desde quando o texto pode estar desatualizado (`norm.unchecked_since`, migração `0015`). Some na primeira conferência que der certo.
- **Perguntas novas:** `backend/data/eval/retrieval_codes.json` tem 10 por lei (CDC, CP, CPC, CC e CLT) e 10 negativas para calibrar. São rascunhos, sem revisão jurídica. As âncoras são conferidas a cada atualização.
- **Mais leis competem pelas mesmas vagas.** Primeira medição, só da parte textual, sem os vetores, sobre as 86 perguntas de CF/ADCT com gabarito:

| Artigo certo entre os 5 primeiros de alguma lista textual | CF/ADCT sozinhos | Todas as leis |
|---|---|---|
| Antes dos ajustes | 67 de 86 | 50 de 86 |
| Depois dos ajustes | 81 de 86 | 78 de 86 |

- Ajustes: a pergunta que cita uma lei só busca nela ("Como a Constituição protege a família?"); trecho entre aspas é buscado como frase; o chat manda até 10 trechos da busca ao modelo, em vez de 5; a lista que aceita qualquer termo passou a ordenar por `ts_rank`, porque `ts_rank_cd` punha na frente artigos longos que repetem uma palavra só. Este último foi o de maior efeito.
- Nas 50 perguntas das leis novas, a parte textual acha 42 (31 antes do `ts_rank`). As perdidas são perguntas coloquiais, que dependem dos vetores. "Qual a pena para feminicídio?" encontra o art. 121-A.
- Os ajustes foram feitos olhando para essas mesmas 86 perguntas, então os números tendem a ser otimistas.

**Medição com o `gemini-embedding-2` (21/12/2026).** Busca completa, com os 5.790 trechos reais. Indexar tudo levou 5 min 17 s.

| Artigo certo entre os primeiros | 1º | 5 primeiros | 10 primeiros |
|---|---|---|---|
| CF/ADCT sozinhos (86 perguntas) | 78 | 84 | 86 |
| CF/ADCT com todas as leis (86) | 73 | 83 | 86 |
| Leis novas (50) | 32 | 49 | 50 |

- Com vetores reais, os ajustes na parte textual rendem pouco: sem eles, o 1º lugar seria 65 de 86 e 28 de 50, e os 5 primeiros, 82 e 47.
- **O portão do caminho local (casos confidenciais e falha do gerador) passou a usar similaridade nas leis.** Ele media palavras em comum, e com milhares de artigos quase tudo tem alguma:

| Regra | Aceita respondíveis (136) | Aceita não respondíveis (73) |
|---|---|---|
| Antiga: cobertura ≥ 0,60 | 101 (74%) | 26 (36%) |
| Nova: similaridade ≥ 0,70 | 125 (92%) | 7 (10%) |

- Calibrando em metade das perguntas e testando na outra (200 sorteios), a similaridade aceita 90% das respondíveis e 11% das demais, com limiar entre 0,68 e 0,71. Só foi medida a busca na legislação, não em documentos do caso.
- A regra é por fonte. Documento do caso continua na cobertura, e a resposta só mostra a fonte que passou. Pergunta que cita um artigo mantém a regra antiga, porque nenhuma das medidas citava artigo. O limiar vale só para o `gemini-embedding-2`; outro modelo volta à cobertura até ser medido (`LAW_SIMILARITY` em `retrieval/ranking.py`).
- Entre as 11 respondíveis recusadas estão perguntas curtas, como "O que é teletrabalho?" (0,69) e "Qual o prazo geral de prescrição?" (0,69).
- Dez perguntas marcadas como sem resposta em `review_queue.json` passaram a ter resposta com as leis novas (por exemplo, usucapião no Código Civil). Ficaram fora desta conta e precisam de novo gabarito antes do teste final.

Para repetir, com o índice pronto:

```bash
docker compose run --rm -e NOMOS_EVAL_DATASET=/app/data/eval/retrieval_codes.json --entrypoint python api -m nomos.retrieval.evaluate --user-id <id> --case-id <id>
```

Sem a variável, o mesmo comando repete a avaliação de CF/ADCT.

### 6. Primeiro lote de leis avulsas (30/12/2026)

| Lei | Artigos | Destes, revogados |
|---|---|---|
| LGPD (13.709/2018) | 80 | 1 |
| Lei 8.213/1991 | 181 | 25 |
| LOAS (8.742/1993) | 71 | 3 |
| DL 911/1969 | 16 | 1 |
| Lei 9.514/1997 | 53 | 10 |
| CPP (DL 3.689/1941) | 851 | 42 |
| Lei 9.099/1995 | 99 | 0 |
| Lei 8.245/1991 | 91 | 0 |

- O corpus passa a 6.643 artigos e o índice, a 7.427 trechos. Indexar só os 1.637 novos levou 1 min 36 s.
- O leitor passou a aceitar mais grafias de "Art.", faixas de artigos revogados e nomes de título divididos em dois parágrafos (`wrapped_headings`). A saída das leis que já existiam ficou idêntica.
- As listas de artigos foram comparadas com a Câmara, e as alterações, com o Senado. **Não foi uma revisão jurídica artigo por artigo.**
- A Lei 8.213 usa a página completa (`l8213cons.htm`), porque a compilada trazia no art. 115, VI, a redação de uma medida provisória encerrada e não trazia o art. 124-G.
- Omissões da página do Planalto, que o Nomos herda: Lei 8.213, art. 106, I, aparece riscado, e o art. 11, § 8º, VI, mostra a redação antiga junto da nova; os arts. 194 e 611 do CPP, revogados, não aparecem (`omitted_articles` no manifesto).
- A Lei 15.371/2026 muda artigos da 8.213 a partir de 1º/01/2027. O `atualizador` deve trazer a mudança quando o Planalto publicar.

Busca completa com o `gemini-embedding-2`, na mesma configuração:

| Artigo certo entre os primeiros | 1º | 5 primeiros | 10 primeiros |
|---|---|---|---|
| CF/ADCT antes (86 perguntas) | 76 | 83 | 85 |
| CF/ADCT depois (86) | 74 | 83 | 85 |
| Códigos antes (50) | 30 | 47 | 50 |
| Códigos depois (50) | 33 | 47 | 49 |
| Leis do lote (37, rascunhos sem revisão jurídica) | 19 | 33 | 36 |

- Entre os 5 primeiros, uma pergunta saiu (usucapião extraordinária, do 4º para o 7º) e outra entrou (justa causa, do 6º para o 4º).
- O portão aceita 78 de 86, 46 de 50 e 32 de 37 respondíveis, como antes nas duas primeiras.
- Em `review_queue.json`, cinco perguntas marcadas como sem resposta passaram pelo portão: quatro agora têm resposta no corpus (carência na 8.213, transação penal, relatório de impacto da LGPD e prazo do inquérito) e precisam de novo gabarito antes do teste final. A quinta é um erro: pede o índice do mês para reajustar aluguel, que nenhuma lei informa.

## Decisões tomadas

1. **Regras de transição:** a EC 141 é uma norma própria. O campo `transition` do manifesto liga o art. 7º da CF ao art. 6º da emenda até 16/12/2027. Até lá, a tela avisa e o chat recebe a regra junto, com a data de hoje. Outra emenda com transição custa um manifesto.
2. **Leis avulsas** ficaram de fora até o primeiro lote (seção 6); outras, como a 7.716/1989, continuam fora. Cada uma custa um manifesto e a conferência da lista de artigos.

## Fora deste plano

Consulta histórica por data (`as_of`), que o normas.leg.br facilita para CF, CC e CPC, jurisprudência, remissões entre artigos, leis estaduais e municipais, publicação sem revisão humana e tela de administração.
