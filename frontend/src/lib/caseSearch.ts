import type { Case } from './types'

const fold = (value: string) => value.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase('pt-BR')

// Cada palavra precisa aparecer no número, no título ou no cliente, sem diferenciar acentos.
export function matchCases(cases: Case[], query: string): Case[] {
  const words = fold(query).replace(/#|nº/g, ' ').split(/\s+/).filter(Boolean)
  const exact = (item: Case) => words.length === 1 && String(item.number) === words[0] ? 0 : 1
  return cases
    .filter(item => { const text = fold(`${item.number} ${item.title} ${item.client_name ?? ''}`); return words.every(word => text.includes(word)) })
    .sort((a, b) => exact(a) - exact(b))
}
