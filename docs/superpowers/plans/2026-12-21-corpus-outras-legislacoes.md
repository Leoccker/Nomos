# Outras legislações no corpus, com atualização automática — plano

**Estado:** etapas 1, 2 e 3 implementadas em 21/12/2026. Faltam a 4 e a 5.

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

### 4. As quatro leis restantes

Ordem: **CP, CPC, CC, CLT**, cada uma com seu manifesto e seu teste.

- Tratar milhar, sufixos, erros de digitação e faixas, além de PARTE e LIVRO na hierarquia.
- Rubricas: "Feminicídio" vem no parágrafo anterior ao art. 121-A e hoje cai no fim do art. 121.
- Revogação: marcar como `revogado` o artigo cujo texto é só "(Revogado...)". Sem isso, cerca de 250 artigos entrariam na busca como texto vigente.
- Conferir o índice lateral com os 2.082 artigos do CC, que hoje são carregados de uma vez.

**Aceite:** os casos do [plano geral](../../../plano-implementacao.md) (CC 1.338 e 2.046, CLT 922-O, CP 121-A com rubrica) e "pena para feminicídio" recuperando o 121-A.

### 5. Avaliação e aviso automático

- Repetir a avaliação atual da CF com o corpus ampliado. Mais leis competem pelas mesmas cinco evidências, e o limiar do portão foi calibrado só com CF/ADCT.
- Escrever perguntas para cada lei nova.
- Aviso visível quando o `atualizador` recusar uma versão; hoje fica só no log.

## Decisões em aberto

1. **Regras de transição, como a EC 141.** Recomendação: importar a emenda como norma própria, para o art. 6º poder ser citado, e avisar no art. 7º que há transição. No JSON do normas.leg.br, os artigos da CF transcritos dentro da emenda já vêm separados dos artigos dela. Como a emenda só pode aparecer no produto depois da etapa 3 (senão seria rotulada como ADCT), até lá o mínimo é mostrar um aviso nos artigos com "(Vigência)".
2. **Leis avulsas**, como a 7.716/1989. Ficam para depois da etapa 4, quando cada uma deve custar só um manifesto.

## Fora deste plano

Consulta histórica por data (`as_of`), que o normas.leg.br facilita para CF, CC e CPC, jurisprudência, remissões entre artigos, leis estaduais e municipais, publicação sem revisão humana e tela de administração.
