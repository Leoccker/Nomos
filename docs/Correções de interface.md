# Correções de interface

Revisão do frontend (`Projeto/frontend/src`) feita em 2026-09-30 com as skills de crítica de design, revisão de acessibilidade (WCAG 2.1 AA) e frontend-design.

**Método e limites:** leitura do código de `style.css`, `workspace.css`, `main.tsx` e `workspace.tsx`, com razões de contraste calculadas. O app não foi renderizado no navegador e não houve teste com leitor de tela. Nenhuma alteração foi feita no código; este documento é a lista de problemas e sugestões para decisão.

Legenda de severidade: 🔴 crítica · 🟡 moderada · 🟢 menor.

---

## 1. Acessibilidade (WCAG 2.1 AA)

| # | Problema | Critério | Sev. |
|---|---|---|---|
| A1 | O campo de busca da legislação não mostra foco. `.search-field input{outline:0}` (`style.css:383`) tem a mesma especificidade da regra global de foco e vem depois dela. | 2.4.7 | 🔴 |
| A2 | Painéis fora da tela (copiloto abaixo de 1280px, menu lateral, índice de artigos) usam só `transform`. Continuam focáveis por Tab, sem `inert` ou `visibility`. | 2.4.3 | 🔴 |
| A3 | `aria-live="polite"` envolve o artigo inteiro (`.reader-content`) e a lista de mensagens inteira. O leitor de tela tende a reler o texto do artigo e o histórico do chat a cada mudança. | 4.1.3 | 🔴 |
| A4 | O diálogo de auditoria tem `aria-modal`, mas não prende o foco nem devolve o foco ao abrir/fechar. Copiloto e leitor de fonte também não devolvem o foco. | 2.4.3 | 🟡 |
| A5 | Bordas de campos (busca, login, textarea, select, nome do caso) têm 1,5:1 e a borda tracejada do upload 1,4:1. O mínimo é 3:1. | 1.4.11 | 🟡 |
| A6 | 26 ocorrências de fonte de 9–11px em `workspace.css` (status da resposta, rodapé, feedback, citações). O projeto já fixou ≥12px (I7); o copiloto regrediu. | 1.4.4 / regra I7 | 🟡 |
| A7 | Marcadores `[1]` de citação são botões inline sem área de toque (cerca de 20×18px). Botões de feedback e "Histórico" também são pequenos. | 2.5.5 | 🟡 |
| A8 | `role="tablist"` com `<span role="tab">` não focável e sem tabpanel (`main.tsx:199`). No caso, as "abas" são navegação e ações, com `aria-current` fixo em "Documentos". | 4.1.2 | 🟡 |
| A9 | Item ativo da sidebar (biblioteca e casos) só muda de cor, sem `aria-current`. Ícones ⌂ § ⌁ ⇧ ⚖ ⌕ ℹ ◇ sem `aria-hidden` são lidos em voz alta. | 1.3.1 | 🟡 |
| A10 | Anel de foco `--gold-text` sobre a sidebar azul-escura dá cerca de 3,0:1, no limite. `.logout-link` não tem CSS e aparece com estilo padrão do navegador (`main.tsx:178`). | 2.4.7 | 🟢 |
| A11 | Sem `prefers-reduced-motion` para `transition`, `pulse` e `scrollTo smooth`. `<title>` estático nas três telas e sem link "pular para o conteúdo". | 2.3.3 / 2.4.1 / 2.4.2 | 🟢 |

### Contraste de texto (calculado)

Todos os pares de texto testados passam em 4,5:1. O mais apertado é `--green` sobre `--green-bg` (4,51:1), então não convém escurecer esse fundo.

| Par | Razão |
|---|---|
| `--muted` sobre `--bg` | 5,22:1 |
| `--muted` sobre `#eeece8` (fundo do workspace) | 4,90:1 |
| `--muted` sobre `#e8e7e4` (seletor de modo) | 4,68:1 |
| `--gold-text` sobre `--bg` | 5,37:1 |
| `--gold-text` sobre `--gold-soft` | 4,93:1 |
| `--green` sobre `--green-bg` | 4,51:1 |
| `--red` sobre `--red-bg` | 4,86:1 |
| `#a3aebd` sobre `--navy-dark` | 8,01:1 |

Não conformes (não texto, critério 1.4.11 de 3:1): `--border` sobre branco 1,51:1; `--border` sobre `#faf9f7` 1,43:1. O separador `/` do breadcrumb (2,57:1) é decorativo.

---

## 2. Crítica de design

### Usabilidade

| Problema | Sev. | Sugestão |
|---|---|---|
| **Numeração de citações ambígua.** Cada afirmação reinicia em `[1]` (`workspace.tsx:283`); o `[1]` da afirmação 2 é outra fonte que o `[1]` da afirmação 1. Num produto jurídico isso é grave. | 🔴 | Numerar por mensagem, na ordem da lista de fontes, com o mesmo número em todo lugar. |
| **Validação tratada como falha de carga.** Digitar 1 caractere mostra "Não foi possível carregar a consulta", e "Tentar novamente" recarrega a página inteira (`main.tsx:120`, `main.tsx:218`). | 🔴 | Erro inline no campo (`aria-describedby`). O botão de repetir refaz só a requisição. |
| **Sair para "Lei aplicável" ou "Constituição e ADCT" desmonta o Workspace.** Caso selecionado, chat e fonte aberta se perdem e volta o primeiro caso. | 🔴 | Guardar o `caseId` no estado do `App`. Sem React Router, `location.hash` já dá voltar e compartilhar. |
| **Resultado da busca aparece em outra coluna.** Digita-se no centro e os resultados surgem no índice à esquerda. No mobile o índice está escondido e não há aviso de que existem resultados. | 🟡 | Mostrar os resultados abaixo do campo, ou abrir o índice com "N resultados". |
| **Abstenção pouco distinguível.** `answered`, `evidence_only` e `insufficient_basis` se diferenciam só por tom de balão e rótulo de 10px. | 🟡 | Estrutura própria por estado: ícone + título + regra lateral. "Base insuficiente" não deve parecer erro nem resposta. |
| Modo confidencial aparece como linha de 10px abaixo do seletor, embora o plano (I6) exija escopo visível. | 🟡 | Faixa persistente acima do campo de pergunta: "Confidencial · só evidências locais". |
| Botão "Histórico" só rola ao topo. Faltam anterior/próximo artigo e URL por artigo; Voltar do navegador sai do app. | 🟡 | Renomear ou remover o botão. Adicionar ‹ Art. N-1 / Art. N+1 › no leitor. |
| "Texto consolidado" aparece 5 vezes (pílula, painel, aviso, nota temporal, detalhes mobile). O painel de fonte repete o card "Corpus disponível". | 🟢 | Um único aviso de vigência; hashes dentro de um `<details>`. |

### Hierarquia visual

A resposta com fontes, a razão de existir do produto, é o texto menor da tela (12–13px num painel de 392px), enquanto o centro é dominado pela lista de documentos. O texto legal em serif 15px/1,85 está bem resolvido, mas a resposta do sistema não recebe o mesmo cuidado. O balão de chat com cantos assimétricos não combina com um parecer jurídico.

### Consistência

| Elemento | Problema | Sugestão |
|---|---|---|
| CSS | Duas sidebars e dois shells. `.source-caution` e `.error-card` definidos nos dois arquivos, globais, e se sobrepõem. O CLAUDE.md prevê CSS Modules. | Extrair um `Sidebar` e escopar os estilos. |
| Tokens | Cerca de 14 hex fixos só em `workspace.css`; raios de 6 a 20px; tamanhos como 12.5, 13.5 e 15.5 sem escala; `Inter` citada em `.claim-kind` nunca é carregada. | Escala de 6 tamanhos, 3 raios e todas as cores como variáveis. |
| Texto | O mesmo estado aparece como "Caso normal" na sidebar e "Em andamento" no cabeçalho. "Útil?" repete "Útil / Não útil". | Um nome por conceito. |
| Privacidade | Fontes via `@import` do Google Fonts: envia o IP de cada usuário a terceiro num produto de sigilo profissional e bloqueia a renderização. | Hospedar as fontes localmente. |

### O que funciona bem

- Paleta azul-marinho institucional e serif para texto legal.
- Skeletons, `AbortController`, `role="alert"` e `role="status"` com progresso.
- Rótulos `visually-hidden` e `aria-label` nos botões de citação.
- Atalho de Enter que respeita IME (`chat-keyboard.ts`).
- Alvos de 44px na navegação.
- Resposta só aparece após a verificação.
- Aviso honesto sobre vigência.

---

## 3. Proposta visual

**Ponto de partida.** A paleta atual (fundo creme, serif e dourado) está perto do padrão genérico de sites gerados. O que identifica o assunto, num produto jurídico brasileiro, é a prática de **grifar** ("grifo nosso") e de anotar na margem.

**Ideia marcante.** Ao clicar em `[n]`, a fonte abre ao lado e o trecho que sustenta a afirmação aparece **grifado** sobre o texto do artigo, como marca-texto amarelo. O restante fica discreto.

| Token | Valor |
|---|---|
| Tinta | `#14202e` |
| Azul-toga (estrutura, botões) | `#152640` (mantém) |
| Papel (fundo) | `#f3f4f1`, neutro e mais frio que o creme atual |
| Grifo (só para trecho citado) | `#f2d45c` a 55% |
| Carimbo (revogado, superada) | `#9b3a2a` |
| Verificado (resposta fundamentada) | `#1f6b47` |

O dourado deixa de ser cor de marca (hoje está em botões, abas, pílulas e ícones e perde significado). O grifo passa a ser o único amarelo da interface.

**Tipografia**
- **Literata** para texto legal e respostas (desenhada para leitura longa; 15–16px, linha de 65–70 caracteres).
- **IBM Plex Sans** continua na interface.
- **IBM Plex Mono** só para URN e hash.
- Escala fixa: 12 / 14 / 16 / 20 / 28px, sem tamanhos de 9 a 11px.
- Incisos e parágrafos com recuo pendente (hoje o texto é `pre-wrap` corrido).

**Layout do copiloto** (desktop: copiloto mais largo, resposta como parecer)

```
┌ casos ┬ Documentos / fonte aberta (grifo) ┬ Copiloto 480px ────────────┐
│       │                                  │ ▍Fundamentada ✓             │
│       │  Art. 5º … [trecho grifado]      │  texto serif 15px com ¹ ²   │
│       │                                  │  ─ Fontes: ¹ CF art. 5º …   │
│       │                                  │ ▍Base insuficiente (âmbar)  │
│       │                                  │ [Confidencial · só locais]  │
└───────┴──────────────────────────────────┴─────────────────────────────┘
```

Resposta alinhada à esquerda, sem balões; só a pergunta do usuário fica num bloco recuado.

**Movimento.** Apenas o que responde a uma ação (painel que abre, grifo que aparece ao abrir a fonte), respeitando `prefers-reduced-motion`.

**Revisão do plano.** O primeiro rascunho era papel creme, serif e terracota, o padrão a evitar. O creme foi trocado por um neutro frio, o acento terroso foi removido e o destaque passou a vir do grifo. Ícones novos e gradientes foram cortados por serem decorativos.

---

## 4. Plano de aplicação

Em ordem de custo-benefício; cada bloco é independente.

1. **Correções de acessibilidade** (A1–A3, A5, A7, A10, A11): quase só CSS, mais `inert` nos painéis e uma região viva pequena.
2. **Bugs de UX**: numeração das citações, erro de validação inline, manter o caso ao trocar de tela.
3. **Sistema visual**: tokens, escala tipográfica, Literata, fontes locais, estados de resposta e grifo.
4. **Faixa de escopo confidencial**, navegação anterior/próximo e URL por artigo.

**Fora do escopo por ora:** UI kit, React Router e migração completa para CSS Modules. O CLAUDE.md prevê os dois últimos, mas `location.hash` e escopar os estilos duplicados resolvem o problema atual.

**Status (2026-09-30): os quatro blocos foram aplicados.** Detalhes em `plano-correcoes-interface.md`.

| Bloco | Itens | Situação |
|---|---|---|
| 1. Acessibilidade | A1–A11 | Aplicado. A8 (`aria-current` no caso) já estava correto. |
| 2. Bugs de UX | Numeração das citações, validação inline e "Tentar novamente", caso mantido por `location.hash`, contagem de resultados | Aplicado. |
| 3. Sistema visual | Fontes locais (@fontsource), tokens, escala 12/14/16/20/28, dourado removido, CSS deduplicado, resposta como parecer, grifo, recuo pendente, textos unificados | Aplicado. Contrastes recalculados: texto ≥ 4,5:1 (menor: `--muted` sobre `--track`, 4,66) e bordas de controle ≥ 3:1. |
| 4. Escopo e navegação | Faixa confidencial, anterior/próximo, "Histórico" removido, aviso de vigência único e `<details>` único; painel "Fonte consultada" removido | Aplicado. |

**Ainda não verificado:** navegação só por teclado, leitor de tela real, 1024px e fluxo completo com `docker compose`. A verificação no navegador usou `fetch` simulado, e as transições de `visibility` não foram observadas (aba oculta).
