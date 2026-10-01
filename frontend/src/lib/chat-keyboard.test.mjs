import assert from 'node:assert/strict'
import test from 'node:test'
import { handleChatKeyDown } from './chat-keyboard.ts'

function keyEvent(key, { shiftKey = false, isComposing = false } = {}) {
  let prevented = false
  let submissions = 0
  const event = {
    key,
    shiftKey,
    nativeEvent: { isComposing },
    preventDefault() { prevented = true },
    currentTarget: { form: { requestSubmit() { submissions += 1 } } },
  }
  return { event, result: () => ({ prevented, submissions }) }
}

test('Enter submits the chat form', () => {
  const { event, result } = keyEvent('Enter')
  handleChatKeyDown(event, false)
  assert.deepEqual(result(), { prevented: true, submissions: 1 })
})

test('Shift+Enter keeps the native newline behavior', () => {
  const { event, result } = keyEvent('Enter', { shiftKey: true })
  handleChatKeyDown(event, false)
  assert.deepEqual(result(), { prevented: false, submissions: 0 })
})

test('Enter during text composition does not submit', () => {
  const { event, result } = keyEvent('Enter', { isComposing: true })
  handleChatKeyDown(event, false)
  assert.deepEqual(result(), { prevented: false, submissions: 0 })
})

test('Enter while a response is pending does not submit twice', () => {
  const { event, result } = keyEvent('Enter')
  handleChatKeyDown(event, true)
  assert.deepEqual(result(), { prevented: true, submissions: 0 })
})
