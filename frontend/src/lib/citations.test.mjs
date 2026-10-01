import assert from 'node:assert/strict'
import test from 'node:test'
import { citationNumbers } from './citations.ts'

test('numbers follow the source list, so the same source gets the same number in every claim', () => {
  const numbers = citationNumbers([{ id: 'b' }, { id: 'a' }, { id: 'c' }])
  assert.deepEqual([...numbers], [['b', 1], ['a', 2], ['c', 3]])
})

test('duplicated ids keep the first number and do not leave gaps', () => {
  const numbers = citationNumbers([{ id: 'a' }, { id: 'a' }, { id: 'b' }])
  assert.deepEqual([...numbers], [['a', 1], ['b', 2]])
})
