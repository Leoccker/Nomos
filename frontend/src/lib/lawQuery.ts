import type { Norm } from './types'

// "súmula 7 do STJ", "súmula nº 7/STJ", "STJ, súmula 7"; sem o tribunal, pode ser a de qualquer um deles.
const stjSumula = /^((?:stj|superior tribunal de justica)\W+)?sumulas?\s+(?:n[º°o.]*\s*)?0*(\d+)(\W+(?:do\s+)?(?:stj|superior tribunal de justica))?\W*$/
const head = /^(art(?:igo|\.)?\s*)?(\d+)(?:[º°]|o(?![a-z]))?((?:-[a-z](?![a-z])){1,2})?/

// Sem acentos nem ponto de milhar: "1.338" e "1338" são o mesmo artigo; "8.078" e "8078", a mesma lei.
const normalize = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/(\d)\.(?=\d{3}(?!\d))/g, '$1')
const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&')

export function parseLawQuery(input: string, norms: Norm[]): { ref: string | null; norm: string | null } {
  const query = normalize(input.trim())
  const sumula = stjSumula.exec(query)
  if (sumula) return { ref: sumula[2], norm: sumula[1] || sumula[3] ? 'stj' : null }
  // O apelido mais longo vem antes, para "código penal militar" não casar como "código penal".
  const aliases = norms.flatMap(({ key, aliases }) => aliases.map(alias => ({ key, alias: normalize(alias) })))
    .sort((a, b) => b.alias.length - a.alias.length)
  // Leva junto o "lei nº" antes e o ano depois: "Lei nº 8.078/1990", "Constituição de 1988".
  const normWord = new RegExp(String.raw`\b(?:(?:decreto-)?lei\s+(?:n[º°o]?\.?\s*)?)?(${aliases.map(({ alias }) => escape(alias)).join('|') || '(?!)'})(?:(?:\/|\s+de\s+)\d{2,4})?\b`, 'g')
  const word = normWord.exec(query)?.[1]
  const norm = aliases.find(({ alias }) => alias === word)?.key ?? null
  // "ADCT art. 2" e "art. 2 do ADCT" valem o mesmo: a norma sai antes de procurar o artigo.
  const bare = query.replace(normWord, '').replace(/\bstf\b/, '').replace(/^\W+|\b(da|do|de)\s*$/g, '').trim().replace(/^n[º°o.]*\s*(?=\d)/, '')
  const found = head.exec(bare)
  if (!found) return { ref: null, norm }
  const rest = bare.slice(found[0].length).trim()
  // Número solto só é artigo se o resto for vazio ou inciso/parágrafo; "direitos 2024" não chega aqui.
  const isRef = found[1] || !rest || /^(,\s*([ivxlc]+\b|inc)|inciso|§|paragrafo)/.test(rest)
  return { ref: isRef ? found[2].replace(/^0+(?=\d)/, '') + (found[3] ?? '').toUpperCase() : null, norm }
}
