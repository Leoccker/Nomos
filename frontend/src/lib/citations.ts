// Numbers are per message: the position of each citation in that message's source list.
export function citationNumbers(citations: { id: string }[]): Map<string, number> {
  const numbers = new Map<string, number>()
  for (const { id } of citations) if (!numbers.has(id)) numbers.set(id, numbers.size + 1)
  return numbers
}

type CitedBy = { citation_id?: string; supports?: { citation_id: string }[] }

// Sources an answer relies on come first, in the order its claims cite them; the rest were only consulted.
export function splitCitations<T extends { id: string }>(citations: T[], claims: CitedBy[]): { cited: T[]; consulted: T[] } {
  const used = new Set(claims.flatMap(claim => claim.supports?.length
    ? claim.supports.map(support => support.citation_id)
    : claim.citation_id ? [claim.citation_id] : []))
  const byId = new Map(citations.map(citation => [citation.id, citation]))
  return {
    cited: [...used].flatMap(id => byId.get(id) ?? []),
    consulted: citations.filter(citation => !used.has(citation.id)),
  }
}

export const lawKey = (item: { norm: string | null; article_ref: string | null }) => `${item.norm}:${item.article_ref}`
