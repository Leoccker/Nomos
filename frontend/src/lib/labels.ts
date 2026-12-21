import type { Article, Message, Norm } from './types'

export const normLabel: Record<Norm, string> = { cf: 'Constituição Federal', adct: 'ADCT' }
export const normShort: Record<Norm, string> = { cf: 'CF/1988', adct: 'ADCT' }
export const answerLabel: Record<Message['status'], string> = { answered: 'Fundamentada', evidence_only: 'Somente evidências', insufficient_basis: 'Base insuficiente' }
export const statusLabel: Record<string, string> = { queued: 'Na fila', processing: 'Processando', ready: 'Pronto', partial: 'Parcial', failed: 'Falhou', cancelled: 'Cancelado' }
export const scopeLabel: Record<string, string> = { all: 'todas as fontes', public: 'Constituição e ADCT', case: 'documentos do caso' }
export const claimKindLabel = { fact: 'O que aconteceu', law: 'Constituição', analysis: 'Análise inicial', quote: 'Trecho da fonte' }

export function sectionName(article: Article): string {
  const parts = article.heading_path.split(' › ')
  const title = parts.filter(part => /^TÍTULO\b/i.test(part)).at(-1)
  const chapter = parts.filter(part => /^CAPÍTULO\b/i.test(part)).at(-1)
  return [title, chapter].filter(Boolean).join(' · ')
    || (article.norm === 'adct' ? 'Disposições transitórias' : 'Disposições gerais')
}

// O Planalto marca com "(Vigência)" a redação que começa a valer em data própria ou por etapas.
export const hasEffectiveDate = (text: string) => /Vigência\s*\)/.test(text)
export const effectiveDateNotice = 'Há trechos marcados com “(Vigência)”: a redação pode valer só a partir de certa data ou por etapas. Confira a norma que fez a alteração.'

// Linhas não vazias do artigo; o índice é o mesmo que o backend usa para o trecho.
export const articleLines = (text: string) => text.split('\n').filter(line => line.trim())

// Incisos, parágrafos e alíneas ganham recuo pendente.
export const hangs = (line: string) => /^(§|Parágrafo único|[IVXLC]+\s*[-–—]|[a-z]\))/.test(line)
