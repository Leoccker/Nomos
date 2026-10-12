import assert from 'node:assert/strict'
import test from 'node:test'
import { parseLawQuery } from './lawQuery.ts'

test('article references in the usual spellings', () => {
  for (const [input, ref] of [['art. 5º', '5'], ['Art 5º, XI', '5'], ['art. 5, inciso XI', '5'], ['artigo 121-a', '121-A'], ['5', '5'], ['5º', '5'], ['art. 121-A', '121-A']])
    assert.equal(parseLawQuery(input).ref, ref, input)
})

test('a bare number only counts when the whole query is the reference', () => {
  assert.equal(parseLawQuery('direitos 2024').ref, null)
  assert.equal(parseLawQuery('5 direitos fundamentais').ref, null)
  assert.equal(parseLawQuery('habeas corpus').ref, null)
})

test('norm hint comes from adct, cf or constituição', () => {
  assert.deepEqual(parseLawQuery('art. 5 adct'), { ref: '5', norm: 'adct' })
  assert.equal(parseLawQuery('5 CF').norm, 'cf')
  assert.equal(parseLawQuery('Constituição habeas corpus').norm, 'cf')
  assert.equal(parseLawQuery('art. 5').norm, null)
  assert.deepEqual(parseLawQuery('ADCT art. 2'), { ref: '2', norm: 'adct' })
  assert.deepEqual(parseLawQuery('art. 5º, XI da CF'), { ref: '5', norm: 'cf' })
  assert.deepEqual(parseLawQuery('art. 10 do ADCT'), { ref: '10', norm: 'adct' })
})
