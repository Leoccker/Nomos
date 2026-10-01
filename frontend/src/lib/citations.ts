// Numbers are per message: the position of each citation in that message's source list.
export function citationNumbers(citations: { id: string }[]): Map<string, number> {
  const numbers = new Map<string, number>()
  for (const { id } of citations) if (!numbers.has(id)) numbers.set(id, numbers.size + 1)
  return numbers
}
