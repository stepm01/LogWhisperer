import { useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'

/** Keep unfinished pointer/keyboard selections local; only confirmation calls the parent. */
export function useTimelineSelection(count: number, width: number, onCommit?: (anchor: number, cursor: number) => void) {
  const drag = useRef<{ id: number; anchor: number } | null>(null)
  const anchor = useRef<number | null>(null)
  const [preview, setPreview] = useState<[number, number] | null>(null)
  const [cursor, setCursor] = useState(0)
  const [keyboardFocus, setKeyboardFocus] = useState(false)
  const clamp = (index: number) => Math.max(0, Math.min(count - 1, index))

  function cancel() {
    drag.current = null
    anchor.current = null
    setPreview(null)
  }

  function position(event: PointerEvent<SVGSVGElement>) {
    const bounds = event.currentTarget.getBoundingClientRect()
    const x = (event.clientX - bounds.left) * width / bounds.width
    const y = (event.clientY - bounds.top) * 260 / bounds.height
    return { index: clamp(Math.round((x - 52) / (width - 24 - 52) * (count - 1))), x, y }
  }

  function onPointerDown(event: PointerEvent<SVGSVGElement>) {
    if (!onCommit || !count || !event.isPrimary || event.button !== 0 || drag.current) return
    const { index, x, y } = position(event)
    if (x < 52 || x > width - 24 || y < 48 || y > 216) return
    event.currentTarget.focus({ preventScroll: true })
    event.currentTarget.setPointerCapture?.(event.pointerId)
    drag.current = { id: event.pointerId, anchor: index }
    anchor.current = null
    setCursor(index)
    setPreview([index, index])
  }

  function onPointerMove(event: PointerEvent<SVGSVGElement>) {
    if (!drag.current || drag.current.id !== event.pointerId) return
    const { index } = position(event)
    setCursor(index)
    setPreview([drag.current.anchor, index])
  }

  function onPointerUp(event: PointerEvent<SVGSVGElement>) {
    if (!drag.current || drag.current.id !== event.pointerId) return
    const from = drag.current.anchor
    const { index } = position(event)
    cancel()
    if (event.currentTarget.hasPointerCapture?.(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId)
    onCommit?.(from, index)
  }

  function onKeyDown(event: KeyboardEvent<SVGSVGElement>) {
    if (event.key === 'Escape') {
      event.preventDefault()
      cancel()
      return
    }
    if (!onCommit || !count || event.target !== event.currentTarget || drag.current) return
    const moves: Record<string, number> = { ArrowLeft: cursor - 1, ArrowRight: cursor + 1, Home: 0, End: count - 1 }
    if (event.key in moves) {
      event.preventDefault()
      const next = clamp(moves[event.key])
      setCursor(next)
      if (anchor.current !== null) setPreview([anchor.current, next])
    } else if ((event.key === 'Enter' || event.key === ' ') && !event.repeat) {
      event.preventDefault()
      if (anchor.current === null) {
        anchor.current = cursor
        setPreview([cursor, cursor])
      } else {
        const from = anchor.current
        cancel()
        onCommit(from, cursor)
      }
    }
  }

  return {
    preview, cursor: keyboardFocus ? clamp(cursor) : null,
    handlers: {
      onPointerDown, onPointerMove, onPointerUp, onKeyDown,
      onPointerCancel: (event: PointerEvent<SVGSVGElement>) => { if (drag.current?.id === event.pointerId) cancel() },
      onLostPointerCapture: (event: PointerEvent<SVGSVGElement>) => { if (drag.current?.id === event.pointerId) cancel() },
      onFocus: () => setKeyboardFocus(true),
      onBlur: () => { setKeyboardFocus(false); anchor.current = null; if (!drag.current) setPreview(null) },
    },
  }
}
