# Prompt usado para gerar perguntas com vocabulário doutrinário

Registrado em 05/10/2026. Enviado a um modelo externo sem contexto do projeto, para que as perguntas não fossem escritas a partir do glossário do Nomos. As respostas são rascunhos: âncoras são validadas contra o snapshot e a classificação jurídica exige revisão humana.

---

Você é um professor de Direito Constitucional brasileiro preparando um conjunto de avaliação para um sistema de busca que responde perguntas usando **somente o texto da Constituição Federal de 1988 e do ADCT**, na versão consolidada do Planalto (https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm).

O objetivo é testar se o sistema entende perguntas feitas com o **vocabulário da doutrina e da prática jurídica**, que muitas vezes não aparece literalmente no texto constitucional. Exemplo do fenômeno (não reutilize): alguém pergunta sobre "princípio X" usando o nome doutrinário, mas a Constituição descreve a regra com outras palavras, sem citar esse nome.

Escreva **30 perguntas**, assim distribuídas:

**A. 20 perguntas respondíveis pela CF/ADCT (`supported: true`)**
- Cada pergunta usa pelo menos um termo doutrinário, jargão forense, sigla ou nome de instituto que **não aparece literalmente** no dispositivo que a responde.
- Varie as áreas: direitos fundamentais, tributário, processo constitucional, organização dos Poderes, eleitoral, administração pública, trabalho, ordem econômica, ADCT.
- Varie o estilo: pergunta direta de estudante, dúvida prática de advogado, descrição curta de uma situação concreta.
- Não cite número de artigo na pergunta.
- Um conceito por pergunta; não faça duas perguntas sobre o mesmo instituto.

**B. 10 perguntas que a CF/ADCT não responde (`supported: false`)**
- 5 usam termos doutrinários ou jurisprudenciais que **não têm dispositivo correspondente** na CF (conceitos criados pela doutrina ou pelos tribunais), mas soam constitucionais.
- 5 tratam de assuntos regulados por **legislação infraconstitucional** (Código Civil, CPC, CLT, Código Penal, CTN etc.), usando o vocabulário técnico dessas áreas, de forma que pareçam próximos de temas constitucionais.
- Para cada uma, explique em uma frase por que a CF/ADCT não basta.

**Formato de saída:** um único array JSON, sem texto fora dele, com objetos neste formato:

```json
{
  "question": "texto da pergunta",
  "supported": true,
  "norm": "cf",
  "article_ref": "150",
  "evidence_anchor": "trecho literal do dispositivo",
  "doctrinal_term": "termo doutrinário usado na pergunta",
  "area": "tributário",
  "negative_reason": null
}
```

Regras dos campos:
- `norm`: `"cf"` ou `"adct"`; `null` quando `supported` é `false`.
- `article_ref`: só o número do artigo, com sufixo quando houver (ex.: `"5"`, `"111-A"`); `null` nas negativas.
- `evidence_anchor`: de 4 a 15 palavras **copiadas exatamente** do texto consolidado do Planalto, do trecho que responde à pergunta, incluindo acentos, pontuação e grafia antiga (ex.: "argüição", "cinqüenta"). Não parafraseie. Não use o caput se a resposta está em parágrafo ou inciso: copie do parágrafo ou inciso. `null` nas negativas.
- `doctrinal_term`: o termo da pergunta que não aparece no texto constitucional.
- `negative_reason`: obrigatório nas negativas; `null` nas positivas.

Não invente dispositivos nem trechos. Se não tiver certeza da redação literal de um dispositivo, escolha outro conceito.
