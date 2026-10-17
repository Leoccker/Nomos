import assert from 'node:assert/strict'
import test from 'node:test'
import { matchCases } from './caseSearch.ts'

const cases = [
  { id: 'a', number: 120, title: 'Despejo comercial', client_name: 'Maria Conceição', is_confidential: true, is_owner: true },
  { id: 'b', number: 12, title: 'Ação de alimentos', client_name: '', is_confidential: true, is_owner: true },
  { id: 'c', number: 3, title: 'Inventário', is_confidential: false, is_owner: false },
]
const ids = query => matchCases(cases, query).map(item => item.id)

test('number with or without # or nº, exact number first', () => {
  assert.deepEqual(ids('12'), ['b', 'a'])
  assert.deepEqual(ids('#3'), ['c'])
  assert.deepEqual(ids('nº 120'), ['a'])
})

test('title and client name ignore accents and case', () => {
  assert.deepEqual(ids('acao'), ['b'])
  assert.deepEqual(ids('conceicao'), ['a'])
  assert.deepEqual(ids('MARIA despejo'), ['a'])
  assert.deepEqual(ids('maria alimentos'), [])
})

test('empty query keeps every case', () => {
  assert.equal(ids('  ').length, 3)
})
