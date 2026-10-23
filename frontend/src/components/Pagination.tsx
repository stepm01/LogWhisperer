import { useId, useState } from 'react'

interface PaginationProps {
  page: number
  pageCount: number
  onChange: (page: number) => void
  disabled?: boolean
}

/** First / previous / "Page [n] of N" / next / last. */
function Pagination({ page, pageCount, onChange, disabled = false }: PaginationProps) {
  const inputId = useId()
  // What's typed in the page box; null means "show the current page".
  const [draft, setDraft] = useState<string | null>(null)

  function go(target: number) {
    setDraft(null)
    const clamped = Math.min(Math.max(1, Math.round(target)), pageCount)
    if (clamped !== page) onChange(clamped)
  }

  function commitDraft() {
    if (draft === null) return
    const target = Number(draft)
    if (draft.trim() === '' || !Number.isFinite(target)) setDraft(null)
    else go(target)
  }

  const atStart = page <= 1
  const atEnd = page >= pageCount

  return (
    <nav className="pagination" aria-label="Pages">
      <button type="button" onClick={() => go(1)} disabled={disabled || atStart} aria-label="First page">
        «
      </button>
      <button type="button" onClick={() => go(page - 1)} disabled={disabled || atStart}>
        ‹ Previous
      </button>
      <span className="page-of">
        <label htmlFor={inputId}>Page</label>
        <input
          id={inputId}
          type="number"
          inputMode="numeric"
          min={1}
          max={pageCount}
          value={draft ?? String(page)}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={commitDraft}
          onKeyDown={(event) => {
            if (event.key === 'Enter') commitDraft()
            if (event.key === 'Escape') setDraft(null)
          }}
          disabled={disabled || pageCount <= 1}
        />
        <span>of {pageCount.toLocaleString()}</span>
      </span>
      <button type="button" onClick={() => go(page + 1)} disabled={disabled || atEnd}>
        Next ›
      </button>
      <button type="button" onClick={() => go(pageCount)} disabled={disabled || atEnd} aria-label="Last page">
        »
      </button>
    </nav>
  )
}

export default Pagination
