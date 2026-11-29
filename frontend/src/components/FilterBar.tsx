import { useEffect, useId, useState } from 'react'
import { hasFilters, LEVELS, NO_FILTERS, rangeProblem, sameFilters, type Filters } from '../logParams'

/** How long to wait after the last keystroke before searching. */
const SEARCH_DELAY_MS = 300

interface FilterBarProps {
  filters: Filters
  onChange: (filters: Filters) => void
  /** The levels this file has (#146). Defaults to the HDFS levels. */
  levels?: string[]
}

/**
 * Search box, level checkboxes for the levels this file has, and a UTC time
 * range. Edits apply on their own:
 * typing after a short pause, everything else right away. An impossible time
 * range is flagged and not applied.
 */
function FilterBar({ filters, onChange, levels: offered }: FilterBarProps) {
  const levels = offered?.length ? offered : LEVELS
  const id = useId()
  const [draft, setDraft] = useState(filters)

  // When filters change from outside (Clear filters, back button), show them.
  const [applied, setApplied] = useState(filters)
  if (!sameFilters(filters, applied)) {
    setApplied(filters)
    setDraft(filters)
  }

  const problem = rangeProblem(draft)

  useEffect(() => {
    if (problem || sameFilters(draft, filters)) return
    const delay = draft.q !== filters.q ? SEARCH_DELAY_MS : 0
    const timer = setTimeout(() => onChange(draft), delay)
    return () => clearTimeout(timer)
  }, [draft, filters, onChange, problem])

  function toggleLevel(level: string) {
    // Keep the offered order, and never drop a level the file didn't report.
    const order = [...levels, ...draft.levels.filter((l) => !levels.includes(l))]
    const next = draft.levels.includes(level)
      ? draft.levels.filter((l) => l !== level)
      : order.filter((l) => l === level || draft.levels.includes(l))
    setDraft({ ...draft, levels: next })
  }

  return (
    <form
      className="filters"
      role="search"
      aria-label="Filter lines"
      onSubmit={(event) => {
        event.preventDefault()
        if (!problem) onChange(draft)
      }}
    >
      <div className="field field-search">
        <label htmlFor={`${id}-q`}>Search</label>
        <input
          id={`${id}-q`}
          type="search"
          placeholder="Words in the message, e.g. exception"
          value={draft.q}
          onChange={(event) => setDraft({ ...draft, q: event.target.value })}
        />
      </div>

      <fieldset className="field">
        <legend>Level</legend>
        <div className="checks">
          {levels.map((level) => (
            <label key={level} className="check">
              <input type="checkbox" checked={draft.levels.includes(level)} onChange={() => toggleLevel(level)} />
              {level}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="field">
        <label htmlFor={`${id}-start`}>From (UTC)</label>
        <input
          id={`${id}-start`}
          type="datetime-local"
          value={draft.start}
          max={draft.end || undefined}
          aria-invalid={problem ? true : undefined}
          aria-describedby={problem ? `${id}-problem` : undefined}
          onChange={(event) => setDraft({ ...draft, start: event.target.value })}
        />
      </div>

      <div className="field">
        <label htmlFor={`${id}-end`}>To (UTC)</label>
        <input
          id={`${id}-end`}
          type="datetime-local"
          value={draft.end}
          min={draft.start || undefined}
          aria-invalid={problem ? true : undefined}
          aria-describedby={problem ? `${id}-problem` : undefined}
          onChange={(event) => setDraft({ ...draft, end: event.target.value })}
        />
      </div>

      <div className="field field-actions">
        <button
          type="button"
          onClick={() => {
            setDraft(NO_FILTERS)
            onChange(NO_FILTERS)
          }}
          disabled={!hasFilters(draft)}
        >
          Clear filters
        </button>
      </div>

      {problem && (
        <p id={`${id}-problem`} className="field-error" role="alert">
          {problem}
        </p>
      )}
    </form>
  )
}

export default FilterBar
