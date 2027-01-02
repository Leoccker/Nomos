import type { Article, Message, Period } from './types'

export const answerLabel: Record<Message['status'], string> = { answered: 'Fundamentada', evidence_only: 'Somente evidências', insufficient_basis: 'Base insuficiente' }
// Algum parágrafo escrito pelo modelo não passou na conferência: a resposta não pode parecer completa.
export const messageLabel = (message: Pick<Message, 'status' | 'retrieval'>) => message.status === 'answered' && message.retrieval?.incomplete ? 'Fundamentada em parte' : answerLabel[message.status]
export const statusLabel: Record<string, string> = { queued: 'Na fila', processing: 'Processando', ready: 'Pronto', partial: 'Parcial', failed: 'Falhou', cancelled: 'Cancelado' }
export const scopeLabel: Record<string, string> = { all: 'todas as fontes', public: 'legislação', case: 'documentos do caso' }
export const claimKindLabel = { fact: 'O que aconteceu', law: 'Base jurídica', analysis: 'Análise inicial', quote: 'Trecho da fonte' }

export function sectionName(article: Article): string {
  // Os códigos repetem "TÍTULO I" em cada livro. Norma sem divisões (ADCT): o caminho é só o nome dela.
  return article.heading_path.split(' › ').filter(part => /^(LIVRO|(SUB)?TÍTULO|CAPÍTULO)\b/i.test(part)).join(' · ') || article.heading_path
}

// O Planalto marca com "(Vigência)" a redação que começa a valer em data própria ou por etapas.
export const hasEffectiveDate = (text: string) => /Vigência\s*\)/.test(text)
export const effectiveDateNotice = 'Há trechos marcados com “(Vigência)”: a redação pode valer só a partir de certa data ou por etapas. Confira a norma que fez a alteração.'

const brDate = (iso: string) => iso.split('-').reverse().join('/')
const dayBefore = (iso: string) => new Date(Date.parse(iso) - 86_400_000).toISOString().slice(0, 10)

// "05/10/1988 a 25/05/2000"; vazio quando a lei não tem histórico verificado.
export const periodLabel = ({ valid_from, valid_to }: Partial<Period>) =>
  !valid_from ? '' : valid_to ? `${brDate(valid_from)} a ${brDate(dayBefore(valid_to))}` : `${brDate(valid_from)} até hoje`
export const sourceLabel = ({ valid_from, fonte_alteracao }: Partial<Period>) =>
  !valid_from ? '' : fonte_alteracao ? `redação da ${fonte_alteracao}` : 'redação original'

// Linhas não vazias do artigo; o índice é o mesmo que o backend usa para o trecho.
export const articleLines = (text: string) => text.split('\n').filter(line => line.trim())

// Incisos, parágrafos e alíneas ganham recuo pendente.
export const hangs = (line: string) => /^(§|Parágrafo único|[IVXLC]+\s*[-–—]|[a-z]\))/.test(line)

type Item = Pick<Article, 'unit' | 'article_ref'>
export const itemName = (item: Item) => `${item.unit} ${item.article_ref}`
// De onde vem o texto: a sigla das súmulas é a do tribunal.
export const sourceName = (item: Pick<Article, 'unit'> & { norm_label: string }) => item.unit === 'Art.' ? 'Planalto' : item.norm_label
// O texto da súmula que não vale mais começa pelo título com a situação: "Súmula 357 (revogada)".
export const revokedLabel = (item: Pick<Article, 'unit' | 'excerpt'>) => item.unit === 'Art.' ? 'Revogado' : /^Súmula.*\(revogada\)/.test(item.excerpt) ? 'Revogada' : 'Cancelada'

// O mesmo corte que o backend faz na lista de chats.
export const chatTitle = (question: string) => question.length > 120 ? `${question.slice(0, 119)}…` : question
