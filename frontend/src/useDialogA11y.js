import { useEffect, useRef } from 'react'

const FOCUSABLE = 'button:not(:disabled), [href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'

/**
 * Manages modal open/close state, Escape dismissal, Tab focus trapping,
 * and restoring focus to the triggering element on close.
 */
export function useDialogA11y(open, onClose) {
  const ref = useRef(null)
  const openerRef = useRef(null)

  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return undefined

    if (open) {
      openerRef.current = document.activeElement
      if (!dialog.open) {
        if (typeof dialog.showModal === 'function') {
          dialog.showModal()
        } else {
          dialog.setAttribute('open', '')
        }
      }
      const focusables = dialog.querySelectorAll(FOCUSABLE)
      if (focusables.length > 0) focusables[0].focus()
    } else if (dialog.open || dialog.hasAttribute('open')) {
      if (typeof dialog.close === 'function') {
        dialog.close()
      } else {
        dialog.removeAttribute('open')
      }
      openerRef.current?.focus?.()
    }

    if (!open) return undefined

    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        onClose()
        return
      }
      if (e.key !== 'Tab') return
      const items = Array.from(dialog.querySelectorAll(FOCUSABLE))
      if (items.length === 0) return
      const first = items[0]
      const last = items[items.length - 1]
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault()
        last.focus()
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault()
        first.focus()
      }
    }

    dialog.addEventListener('keydown', onKeyDown)
    return () => dialog.removeEventListener('keydown', onKeyDown)
  }, [open, onClose])

  return ref
}
