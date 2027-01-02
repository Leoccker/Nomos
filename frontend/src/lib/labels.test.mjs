import assert from 'node:assert/strict'
import test from 'node:test'
import { messageLabel, periodLabel, sourceLabel } from './labels.ts'

test('the period ends on the last day the wording applied', () => {
  const old = { valid_from: '1988-10-05', valid_to: '2000-03-01', fonte_alteracao: null }
  assert.equal(periodLabel(old), '05/10/1988 a 29/02/2000')
  assert.equal(sourceLabel(old), 'redação original')
})

test('the current wording has no end, and a citation saved without a period shows none', () => {
  const current = { valid_from: '2000-05-26', valid_to: null, fonte_alteracao: 'EC 28/2000' }
  assert.equal(periodLabel(current), '26/05/2000 até hoje')
  assert.equal(sourceLabel(current), 'redação da EC 28/2000')
  assert.equal(periodLabel({}), '')
  assert.equal(sourceLabel({}), '')
})

test('an answer that lost a paragraph does not look complete', () => {
  assert.equal(messageLabel({ status: 'answered', retrieval: { incomplete: true } }), 'Fundamentada em parte')
  assert.equal(messageLabel({ status: 'answered', retrieval: {} }), 'Fundamentada')
  assert.equal(messageLabel({ status: 'insufficient_basis', retrieval: { incomplete: false } }), 'Base insuficiente')
})
