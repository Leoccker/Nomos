# Plano — Correções de interface (`docs/Correções de interface.md`)

## Contexto

A revisão de 2026-09-30 listou problemas de acessibilidade (A1–A11), bugs de UX, inconsistências visuais e uma proposta de sistema visual para o frontend (`Projeto/frontend/src`). O usuário pediu cobertura de **todos os blocos**, organizada em **etapas independentes**, na ordem de custo-benefício do próprio documento. Fontes locais via **@fontsource**.

O frontend é pequeno: `main.tsx` (App, Login, Corpus), `workspace.tsx` (Workspace), `style.css` (945 linhas, tokens em `:root`), `workspace.css` (70 linhas densas), `chat-keyboard.ts` + teste Node. Sem router, sem UI kit — e continua assim (fora do escopo, conforme o documento).

Regra geral: cada etapa termina com `npm run build` limpo, `npm test` passando e checagem no navegador (preview do Vite) em 1440px, 1024px e 375px.

---

## Etapa 1 — Acessibilidade (A1–A11)

Quase tudo CSS + atributos; nenhuma dependência nova.

| # | Correção | Onde |
|---|---|---|
| A1 | Remover `outline:0` de `.search-field input` e pôr o anel no contêiner: `.search-field:focus-within{outline:3px solid var(--gold-text)}` | `style.css:383` |
| A2 | Painéis fora da tela saem da ordem de Tab via CSS: estado fechado ganha `visibility:hidden` com `transition:transform .2s, visibility 0s .2s`; aberto `visibility:visible; transition-delay:0s`. Aplica a `.copilot-panel` (<1280px), `.workspace-sidebar` (<700px), `.sidebar` e `.law-outline` (mobile em `style.css` ~784/859) | `workspace.css:47,53`, `style.css` |
| A3 | Tirar `aria-live` de `.reader-content` (`main.tsx`) e de `.message-list` (`workspace.tsx:275`). Adicionar um `<p className="visually-hidden" role="status">` curto por tela: "Art. N carregado" / "Resposta recebida: {estado}" | ambos `.tsx` |
| A4 | Auditoria vira `<dialog>` nativo com `showModal()` (foco preso, Esc e fundo inerte de graça). Guardar `document.activeElement` ao abrir auditoria, copiloto e leitor de fonte; devolver o foco ao fechar (um `useRef<HTMLElement>` + restauração no cleanup dos `useEffect` já existentes em `workspace.tsx:84-105`) | `workspace.tsx` |
| A5 | Novo token `--border-strong` (≥3:1 sobre branco e `#faf9f7`, p.ex. `#8a8272`) usado só em bordas de controles: busca, login, textarea, select, nome do caso, borda tracejada do upload. `--border` continua para divisórias | `style.css :root`, `workspace.css` |
| A6 | Todos os `font-size` 9–11px de `workspace.css` sobem para 12px (regra I7) | `workspace.css` |
| A7 | Marcadores `[n]`, botões de feedback e "Histórico": `min-height:24px;min-width:24px` + padding (2.5.8 AA) — 44px só onde já existe | `workspace.css:38-39,65` |
| A8 | Corpus: remover o `role="tablist"`/`role="tab"` falso (`main.tsx:199`) — vira texto simples ou some. Workspace: `aria-current` só no item realmente ativo (Documentos ou "Leis aplicáveis", que abre a lista de leis salvas do caso); "Copiloto" é ação sem `aria-current` | `main.tsx`, `workspace.tsx:251` |
| A9 | `aria-current="page"` no `.side-link.active` e `.case-nav-item.active`; `aria-hidden="true"` em todos os ícones-glifo (⌂ § ⌁ ⇧ ⚖ ⌕ ℹ ◇ 🔒 ☰) | ambos `.tsx` |
| A10 | Foco na sidebar escura usa anel branco/`--gold` (contraste >3:1 sobre navy): `.sidebar :focus-visible, .workspace-sidebar :focus-visible{outline-color:#fff}`. Dar estilo a `.logout-link` (texto claro, sem fundo) | `style.css` |
| A11 | Bloco único `@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}`; `scrollTo` usa `behavior: matchMedia(...).matches ? 'auto' : 'smooth'`. Link "Pular para o conteúdo" no topo de cada shell → `#main`. `document.title` por tela ("Entrar · Nomos", "Art. 5º · CF · Nomos", "{caso} · Nomos") | `style.css`, `.tsx` |

Verificação: navegar só por teclado nas três telas e larguras; Tab nunca cai em painel escondido; auditoria prende e devolve foco; contraste das bordas conferido no DevTools.

---

## Etapa 2 — Bugs de UX

1. **Numeração de citações por mensagem.** Novo `src/citations.ts` com função pura `citationNumbers(citations): Map<id, n>` (ordem da lista de fontes da mensagem). `workspace.tsx:283` usa o número do mapa em vez de `sourceIndex + 1`; a lista `.citation-list` exibe o mesmo `n` antes do rótulo. Teste Node em `src/citations.test.mjs` no padrão de `chat-keyboard.test.mjs`; script `test` passa a rodar os dois arquivos.
2. **Validação inline na busca da legislação.** Em `Corpus`, separar `validation` de `error`. Menos de 2 caracteres → mensagem abaixo do campo com `aria-invalid` + `aria-describedby`, sem `error-card`. "Tentar novamente" deixa de chamar `window.location.reload()` (`main.tsx:218`): um contador `retry` entra nas dependências dos `useEffect` de carga e é incrementado pelo botão.
3. **Manter o caso ao trocar de tela.** Roteamento mínimo por `location.hash` em `App`: `#/casos/<id>` e `#/lei/<norm>/<artigo>`. Um `useHash()` de ~8 linhas (estado + listener `hashchange`) em `main.tsx`. `Workspace` recebe `caseId` e `onSelectCase` do App (remove o `useState` de `workspace.tsx:58` e o fallback `items[0]` só vale sem hash). `Corpus` lê `norm`/`selectedRef` do hash. Resultado: Voltar do navegador funciona e o link é compartilhável.
4. **Resultados de busca visíveis.** Abaixo do campo, linha de status "N resultados" (`role="status"`); em mobile é um botão que abre o índice (`setOutlineOpen(true)`).

Verificação: `npm test`; duas afirmações citando a mesma fonte mostram o mesmo número; ir para "Lei aplicável" e voltar mantém caso, chat e fonte; recarregar a página em `#/lei/cf/5` abre o Art. 5º.

---

## Etapa 3 — Sistema visual

1. **Fontes locais.** `npm i @fontsource-variable/literata @fontsource/ibm-plex-sans @fontsource/ibm-plex-mono`; importar em `main.tsx` só os pesos usados (400/600/700 da Plex Sans, 400 da Mono); apagar o `@import` do Google Fonts (`style.css:1`). Trocar `Source Serif 4` por `Literata` e remover a referência a `Inter` (`.claim-kind`).
2. **Tokens.** Em `:root`: paleta da proposta (`--ink:#14202e`, `--paper:#f3f4f1` substitui `--bg`/`#eeece8`, `--navy` mantém, `--highlight:#f2d45c8c`, `--stamp:#9b3a2a`, `--verified:#1f6b47`), escala `--fs-12/14/16/20/28`, raios `--r-sm/md/lg` (4/8/12). Substituir os ~14 hex fixos de `workspace.css` e os tamanhos fracionários (12.5, 13.5, 15.5). Dourado deixa de ser cor de marca: botões/abas/pílulas passam a navy; `--gold*` sai. Recalcular os pares de contraste da tabela do documento (principalmente `--verified` sobre seu fundo).
3. **Deduplicar CSS.** `.error-card` e `.source-caution` ficam definidos uma vez só (em `style.css`); remover as versões de `workspace.css:27,34`. Sem migração para CSS Modules nem extração de `Sidebar` (fora do escopo; ganho não justifica agora).
4. **Resposta como parecer.** Sem balões: `.chat-answer` alinhada à esquerda, Literata 15px, largura do copiloto 392→480px (`workspace.css:7`). Pergunta do usuário num bloco recuado. Cada estado com estrutura própria: régua lateral + ícone + título — "Fundamentada ✓" (verde), "Somente evidências" (navy), "Base insuficiente" (âmbar, sem cara de erro).
5. **Grifo.** No `.source-reader`, localizar `reader.excerpt` em `reader.text` (`indexOf`) e renderizar o trecho em `<mark>` com `--highlight`, rolando até ele (`scrollIntoView({block:'center'})`). Se não achar, mantém o `blockquote` atual como fallback. O grifo é o único amarelo da UI.
6. **Texto legal.** Incisos/parágrafos com recuo pendente: quebrar `detail.text` por linha e aplicar `padding-left` + `text-indent` negativo às linhas que começam com `§`, romano + `–`, ou alínea.
7. **Textos.** Um nome por conceito: "Confidencial" / "Normal" na sidebar e no cabeçalho; feedback só com "Útil" / "Não útil".

Verificação: build; nenhuma requisição a `fonts.googleapis.com` na aba Network; comparação visual nas três larguras; `grep -n '#[0-9a-f]\{3,6\}' src/workspace.css` só retorna tokens.

---

## Etapa 4 — Escopo confidencial e navegação

1. **Faixa confidencial** fixa acima do `ask-form` quando `selected.is_confidential`: "Confidencial · só evidências locais" (substitui o `<small>` de 10px em `workspace.tsx:274`).
2. **Anterior/próximo artigo** no leitor da legislação: calcular vizinhos a partir de `articles` já carregado (índice de `selectedRef`), botões ‹ Art. N-1 / Art. N+1 › que atualizam o hash da Etapa 2. Sem mudança no backend.
3. **Botão "Histórico"**: remover (só rolava ao topo).
4. **"Texto consolidado" uma vez só**: manter a pílula de status e um único aviso de vigência; remover o card "Corpus disponível" e a `temporal-note` duplicada; URN e hashes num `<details>` único (desktop e mobile), no lugar da duplicação entre `.source-details` e `.mobile-source-details`.

Verificação: navegar CF Art. 1 → 2 → 1 pelos botões e pelo Voltar do navegador; caso confidencial mostra a faixa em todas as larguras.

---

## Arquivos críticos

- `frontend/src/main.tsx` — App (hash), Corpus (A1, A3, A8, validação, busca, anterior/próximo, dedupe), Login
- `frontend/src/workspace.tsx` — citações, estados de resposta, grifo, `<dialog>`, foco, faixa confidencial
- `frontend/src/style.css` — tokens, fontes, foco, reduced-motion, painéis
- `frontend/src/workspace.css` — tamanhos, bordas, layout do copiloto
- novo `frontend/src/citations.ts` + `citations.test.mjs`; `package.json` (fontsource, script de teste)

## Verificação ponta a ponta

```bash
cd Projeto/frontend && npm test && npm run build
```
Depois `docker compose up -d --build` em `Projeto/` e percorrer login → caso → pergunta → abrir `[n]` (grifo) → Lei aplicável → Voltar, por mouse e só por teclado, em 1440/1024/375px. Registrar o resultado das Etapas 1 e 3 em `docs/Correções de interface.md` (status por item).
