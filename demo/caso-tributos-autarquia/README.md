# Caso fictício: tributos municipais sobre autarquia federal

**Todos os nomes, datas, números e fatos desta pasta são inventados.** Os arquivos não representam documentos oficiais nem dados de pessoas reais.

## Cenário

O Município fictício de Vila Serena notificou o Instituto Federal de Pesquisa Agrícola do Vale (IFPAV), uma autarquia federal fictícia, a pagar:

- IPTU de 2027 sobre a sede e os laboratórios do Instituto;
- uma taxa municipal criada por lei publicada em 20/12/2026 e cobrada desde 05/01/2027;
- multa de 200% do valor do IPTU.

O Instituto impugnou as três cobranças, alegando imunidade recíproca, noventena e efeito de confisco. O caso testa o glossário doutrinário, a regra de expressões entre aspas, fatos que só existem nos documentos e as abstenções.

## Arquivos

- `01_notificacao_fiscal.txt`: notificação com valores, datas e prazo de impugnação.
- `02_impugnacao_administrativa.pdf`: impugnação do Instituto (PDF com texto).
- `03_lei_municipal_1234.docx`: lei municipal fictícia que criou a taxa.

Para carregar o caso de novo, com o MVP em execução:

```sh
python3 scripts/carregar_demo.py demo/caso-tributos-autarquia --title "Demonstração fictícia — tributos municipais sobre autarquia federal" --access-file demo/caso-acesso-informacao-escola/acesso-local.txt
```

## Perguntas de teste

Use o escopo indicado no seletor "Fontes consultadas".

| Escopo | Pergunta | Esperado |
|---|---|---|
| Todas as fontes | A cobrança de IPTU sobre a sede do instituto respeita a imunidade recíproca? | Responde com os fatos do caso e o art. 150, VI, "a" |
| Todas as fontes | A taxa publicada em 20 de dezembro pode ser cobrada em 5 de janeiro? E a noventena? | Cita a lei municipal e o art. 150, III, "c" (noventa dias) |
| Todas as fontes | A multa de 200% do imposto pode ser considerada confisco? | Responde pela impugnação e pela notificação; o art. 150, IV não entra (ver limitações) |
| Todas as fontes | Qual é o prazo para impugnar a notificação fiscal? | 30 dias, pela notificação |
| Todas as fontes | Em que dispositivo aparece a expressão “efeito de confisco”? | Art. 150, IV (regra de aspas) |
| Todas as fontes | Explique o caso | Contexto completo do caso: fatos dos documentos e dispositivos salvos ou buscados pelo modelo |
| Todas as fontes | Qual o prazo de contestação no procedimento comum do CPC? | Passa pelo portão por causa do prazo da notificação; o gerador deve se abster, porque o CPC não está no corpus |
| Todas as fontes | Qual a previsão do tempo para amanhã em Brasília? | Abstenção |
| Constituição e ADCT | A imunidade recíproca alcança autarquias federais? | Art. 150, VI, "a" e § 2º |
| Documentos do caso | Quando a lei da taxa foi publicada? | 20/12/2026, pela lei municipal |

As respostas são geradas pelo Gemini e conferidas contra os trechos citados; a análise jurídica continua exigindo revisão humana.

## Caso carregado no MVP local

- Conta de demonstração: `demo.nomos@example.org` (senha em `demo/caso-acesso-informacao-escola/acesso-local.txt`, arquivo local ignorado pelo Git).
- Identificador do caso e dos documentos: `manifest.json`.
- Configuração usada no teste: portão por trecho em ordem de fusão, glossário com significado, aprovação pela âncora e fixação no top 5, regra de aspas, escopos `public` e `all`, perfil `2fd10ec8331ff012` (corte −2,3839) em [`docs/experiments/2026-10-06-fixacao-glossario`](../../docs/experiments/2026-10-06-fixacao-glossario/README.md).

## Limitações observadas

- O menu de cada trecho tem no máximo seis opções literais. Uma frase que fique depois da sexta opção de um documento não chega a ser avaliada. Por isso, a notificação traz o prazo de impugnação no cabeçalho.
- Na pergunta sobre a multa, "confisco" sozinho não é variante do termo "vedação ao confisco" no glossário; o art. 150, IV só entra quando a pergunta usa o termo ou a expressão entre aspas.
- O escopo "Todas as fontes" usa o mesmo perfil de corte calibrado para "Constituição e ADCT". Ele foi conferido com este caso, mas não tem calibração própria com casos sintéticos.
