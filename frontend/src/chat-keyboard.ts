import type { KeyboardEvent } from 'react'

export function handleChatKeyDown(event: KeyboardEvent<HTMLTextAreaElement>, isSubmitting: boolean): void {
  if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return

  event.preventDefault()
  if (!isSubmitting) event.currentTarget.form?.requestSubmit()
}
