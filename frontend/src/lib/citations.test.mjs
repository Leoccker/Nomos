import assert from 'node:assert/strict'
import test from 'node:test'
import { citationNumbers, splitCitations } from './citations.ts'

test('numbers follow the source list, so the same source gets the same number in every claim', () => {
  const numbers = citationNumbers([{ id: 'b' }, { id: 'a' }, { id: 'c' }])
  assert.deepEqual([...numbers], [['b', 1], ['a', 2], ['c', 3]])
})

test('duplicated ids keep the first number and do not leave gaps', () => {
  const numbers = citationNumbers([{ id: 'a' }, { id: 'a' }, { id: 'b' }])
  assert.deepEqual([...numbers], [['a', 1], ['b', 2]])
})

test('cited sources come first in citation order; unused ones are only consulted', () => {
  const citations = [{ id: 'a' }, { id: 'b' }, { id: 'c' }, { id: 'd' }]
  const claims = [{ supports: [{ citation_id: 'c' }] }, { supports: [{ citation_id: 'a' }, { citation_id: 'c' }] }]
  const { cited, consulted } = splitCitations(citations, claims)
  assert.deepEqual(cited.map(item => item.id), ['c', 'a'])
  assert.deepEqual(consulted.map(item => item.id), ['b', 'd'])
})

test('legacy claims with only citation_id still count as cited; no claims means nothing is cited', () => {
  assert.deepEqual(splitCitations([{ id: 'a' }, { id: 'b' }], [{ citation_id: 'b', supports: [] }]).cited.map(item => item.id), ['b'])
  assert.deepEqual(splitCitations([{ id: 'a' }], []).consulted.map(item => item.id), ['a'])
})
