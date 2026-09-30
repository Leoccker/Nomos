# Caso fictício para demonstrar o Nomos

**Todos os nomes, datas, números e fatos desta pasta são inventados.** Os arquivos não representam documentos oficiais nem contêm dados de pessoas reais.

## Cenário

A Associação Comunitária Caminhos Abertos pediu a uma secretaria municipal fictícia o relatório de acessibilidade de uma escola pública. A resposta negou a cópia integral por chamar o relatório de “material de uso interno”, sem indicar fundamento legal específico de sigilo. O pedido também registra uma denúncia fictícia de possível recusa de matrícula por motivo racial; a secretaria informa que ela ainda será apurada. O caso permite testar o direito à informação e a previsão constitucional de reclusão para racismo, sem tratar a denúncia como crime comprovado.

## Arquivos

- `01_requerimento_de_informacao.txt`: pedido inicial e denúncia fictícia, versão 2.
- `02_resposta_da_secretaria.pdf`: resposta administrativa e registro de apuração, versão 2.
- `03_cronologia_do_pedido.docx`: cronologia do pedido de informação original, versão 1.

## Pergunta sugerida

> Qual a pena neste caso?

A pergunta acima usa o contexto do caso e encontra o art. 5º, XLII, da Constituição. O dispositivo prevê **reclusão** para a prática do racismo, mas não informa sua duração em anos. A Lei nº 7.716/1989, que contém faixas de pena, permanece fora do corpus deste MVP. A aplicação não deve afirmar que a denúncia fictícia já foi comprovada.

Este caso está em modo normal para testar o Gemini com dados integralmente fictícios. O resultado do assistente deve ser conferido nas citações; a resposta não é parecer jurídico.

## Caso carregado no MVP local

- Endereço: http://localhost:5173
- Conta de demonstração: `demo.nomos@example.org` (senha em `acesso-local.txt`, arquivo local ignorado pelo Git).
- Identificador do caso: `6f6617fa-8ffc-46e0-925f-53549d0feaac`.
- O requerimento e a resposta administrativa foram carregados como versões 2 e processados com estado `ready`. A cronologia permanece na versão 1.
- Os trechos atuais dos três documentos entram na busca do caso; versões anteriores continuam disponíveis no histórico de cada documento.

## Resultado atual da demonstração

- `Qual a pena neste caso?`, com **Todas as fontes**, retornou `answered`: o Gemini descreveu a denúncia como não apurada e apontou **reclusão**, citando o art. 5º, XLII. A resposta teve um fato, uma afirmação constitucional e uma análise inicial apoiada em documento do caso e Constituição. Registro: `resultado_teste_pena.json`. A primeira tentativa excedeu 30 segundos; o limite da chamada foi ampliado para 75 segundos e a consulta seguinte concluiu em cerca de 14 segundos.
- O chat envia com **Enter**; **Shift+Enter** insere quebra de linha.
- Os testes abaixo foram feitos com a versão 1 do cenário e permanecem como registros históricos.
- `explique o caso`, com escopo **Todas as fontes**, agora chama o Gemini uma vez e retorna `answered` com cinco partes escritas com palavras próprias: dois fatos do caso, dois pontos da Constituição e uma análise inicial. Cada parte liga aos trechos usados. Registro atual: `resultado_teste_narrativo.json`; `resultado_teste_resumo.json` registra o comportamento anterior de extração local.
- `o que a constituição fala sobre esse caso?`, com o mesmo escopo, recupera trechos do caso e os arts. 5º e 37 da Constituição. Uma chamada ao Gemini retornou duas afirmações validadas, incluindo o art. 5º e um documento do caso. Registro: `resultado_teste_constituicao.json`.
- `resultado_teste.json` e `resultado_teste_direto.json` registram consultas antigas que se abstiveram quando o gerador não forneceu citações verificáveis.

As respostas são sínteses iniciais do Gemini com fontes conferíveis. A validação automática confere os vínculos com os trechos, mas a análise jurídica continua exigindo revisão humana. Para obter uma nova resposta depois da atualização dos documentos, envie outra pergunta; mensagens antigas preservam as fontes e versões usadas na época.
