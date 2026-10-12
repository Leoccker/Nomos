import type { Norm } from './types'

const head = /^(art(?:igo|\.)?\s*)?(\d+)(?:[º°]|o(?![a-zà-ú]))?(?:-([a-z])(?![a-zà-ú]))?/i
const normWord = /\badct\b|\bcf\b|constitui[cç][aã]o/gi

export function parseLawQuery(input: string): { ref: string | null; norm: Norm | null } {
  const query = input.trim()
  const words = query.toLowerCase().match(normWord) ?? []
  const norm: Norm | null = words.some(word => word === 'adct') ? 'adct' : words.length ? 'cf' : null
  // "ADCT art. 2" e "art. 2 do ADCT" valem o mesmo: a norma sai antes de procurar o artigo.
  const bare = query.replace(normWord, '').replace(/^\W+|\b(da|do|de)\s*$/gi, '').trim()
  const found = head.exec(bare)
  if (!found) return { ref: null, norm }
  const rest = bare.slice(found[0].length).trim()
  // Número solto só é artigo se o resto for vazio ou inciso/parágrafo; "direitos 2024" não chega aqui.
  const isRef = found[1] || !rest || /^(,\s*([ivxlc]+\b|inc)|inciso|§|par[aá]grafo)/i.test(rest)
  return { ref: isRef ? found[2] + (found[3] ? `-${found[3].toUpperCase()}` : '') : null, norm }
}
