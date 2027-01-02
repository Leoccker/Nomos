import assert from 'node:assert/strict'
import test from 'node:test'
import { readdirSync, readFileSync } from 'node:fs'
import { parseLawQuery as parse } from './lawQuery.ts'
import { revokedLabel, sourceName } from './labels.ts'

const norms = [
  { key: 'cf', aliases: ['constituição', 'constituição federal', 'cf', 'cf/88', 'cf/1988'] },
  { key: 'adct', aliases: ['adct', 'disposições transitórias'] },
  { key: 'cdc', aliases: ['cdc', 'código de defesa do consumidor', '8.078'] },
  { key: 'cp', aliases: ['código penal'] },
  { key: 'cpm', aliases: ['código penal militar'] },
  { key: 'sv', aliases: ['súmula vinculante', 'súmulas vinculantes', 'sv'] },
]
const parseLawQuery = input => parse(input, norms)

test('article references in the usual spellings', () => {
  for (const [input, ref] of [['art. 5º', '5'], ['Art 5º, XI', '5'], ['art. 5, inciso XI', '5'], ['artigo 121-a', '121-A'], ['5', '5'], ['5º', '5'], ['art. 121-A', '121-A'], ['1.338', '1338'], ['art. 1.338-A', '1338-A']])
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

test('any published norm is recognised by its aliases', () => {
  for (const input of ['art. 57 do CDC', 'CDC 57', 'lei 8.078 art. 57', 'Lei nº 8078/90, art. 57', 'art. 57 da Lei 8.078/1990', '57 do codigo de defesa do consumidor'])
    assert.deepEqual(parseLawQuery(input), { ref: '57', norm: 'cdc' }, input)
  assert.deepEqual(parseLawQuery('Constituição Federal de 1988, art. 5º'), { ref: '5', norm: 'cf' })
})

test('the longest alias wins and only whole words count', () => {
  assert.deepEqual(parseLawQuery('art. 9 do Código Penal Militar'), { ref: '9', norm: 'cpm' })
  assert.deepEqual(parseLawQuery('art. 9 do código penal'), { ref: '9', norm: 'cp' })
  assert.equal(parseLawQuery('cfem').norm, null)
})

test('double suffix, as in CP art. 359-M-A', () => {
  assert.equal(parseLawQuery('art. 359-M-A').ref, '359-M-A')
  assert.equal(parseLawQuery('359-m, i').ref, '359-M')
})

test('without a norms list the reference still works', () => {
  assert.deepEqual(parse('art. 5º', []), { ref: '5', norm: null })
  // The number of an unknown law is not an article.
  assert.deepEqual(parse('lei 8078', []), { ref: null, norm: null })
})

test('real aliases of laws whose names look alike', () => {
  const manifests = new URL('../../../backend/data/manifests/', import.meta.url)
  const published = readdirSync(manifests).flatMap(file => Object.entries(JSON.parse(readFileSync(new URL(file, manifests), 'utf8')).norms)
    .map(([key, { aliases }]) => ({ key, aliases })))
  for (const [input, ref, norm] of [['art. 312 do CPP', '312', 'cpp'], ['art. 300 do CPC', '300', 'cpc'], ['art. 121 do código penal', '121', 'cp'],
    ['art. 28-A do código de processo penal', '28-A', 'cpp'], ['Decreto-Lei nº 911/1969, art. 3º', '3', 'dl911'], ['DL 911/69 art. 2', '2', 'dl911'],
    ['art. 16 da Lei 8.213/91', '16', 'l8213'], ['Lei nº 9.099/1995, art. 61', '61', 'l9099'],
    ['art. 174 do código tributário nacional', '174', 'ctn'], ['art. 112 da LEP', '112', 'lep'], ['LEF art. 40', '40', 'l6830'],
    ['art. 40 da lei de execução fiscal', '40', 'l6830'], ['art. 112 da lei de execução penal', '112', 'lep'],
    ['ECA art. 121', '121', 'eca'], ['Lei Maria da Penha, art. 22', '22', 'l11340'], ['estatuto do idoso art. 15', '15', 'l10741']])
    assert.deepEqual(parse(input, published), { ref, norm }, input)
})

test('súmula vinculante pelo número', () => {
  for (const input of ['súmula vinculante 11', 'Sumula Vinculante nº 11', 'SV 11', 'súmula vinculante 11 do STF', 'STF súmula vinculante 11']) assert.deepEqual(parseLawQuery(input), { ref: '11', norm: 'sv' }, input)
})

test('súmula do STJ pelo número', () => {
  for (const input of ['súmula 7 do STJ', 'Súmula nº 7/STJ', 'STJ, súmula 7', 'sumula 7 do Superior Tribunal de Justiça', 'súmula 07 do STJ', 'Súmula 7 (STJ)', 'Superior Tribunal de Justiça, Súmula 7']) assert.deepEqual(parseLawQuery(input), { ref: '7', norm: 'stj' }, input)
  assert.deepEqual(parseLawQuery('súmula 7'), { ref: '7', norm: null })
  assert.deepEqual(parseLawQuery('súmula 279 do STF'), { ref: null, norm: null })
  assert.deepEqual(parseLawQuery('SV 09'), { ref: '9', norm: 'sv' })
})

test('fonte e situação de cada texto', () => {
  const sumula = { unit: 'Súmula', norm_label: 'STJ', article_ref: '357', excerpt: 'Súmula 357 (revogada)\nA pedido do assinante (ou não)' }
  assert.deepEqual([sourceName(sumula), revokedLabel(sumula)], ['STJ', 'Revogada'])
  assert.equal(revokedLabel({ ...sumula, excerpt: 'Súmula 603 (cancelada)\nÉ vedado' }), 'Cancelada')
  const article = { unit: 'Art.', norm_label: 'CC', article_ref: '1', excerpt: '(Revogado)' }
  assert.deepEqual([sourceName(article), revokedLabel(article)], ['Planalto', 'Revogado'])
})
