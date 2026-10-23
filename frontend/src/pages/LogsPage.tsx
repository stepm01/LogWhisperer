import { useCallback, useEffect, useRef, useState } from 'react'
import { getLogs, type LogsResponse, type UploadResponse } from '../api'
import FilterBar from '../components/FilterBar'
import LogTable from '../components/LogTable'
import Pagination from '../components/Pagination'
import { PAGE_SIZES, readParams, toLogsQuery, toSearchParams, type Filters, type LogParams } from '../logParams'
import { navigate, replaceSearch, useSearch } from '../router'

/** Reads the upload result the upload page passed along, if this visit came from there. */
function uploadFromHistory(fileId: string): UploadResponse | null {
  const state: unknown = window.history.state
  if (state && typeof state === 'object' && 'upload' in state) {
    const upload = state.upload as UploadResponse
    if (upload.file_id === fileId) return upload
  }
  return null
}

/** Updates part of the page's URL state, starting from what the URL says now. */
function updateParams(change: Partial<LogParams>) {
  replaceSearch(toSearchParams({ ...readParams(window.location.search), ...change }))
}

/** The latest finished request. `data` stays the last good page even if a later request failed. */
interface Result {
  key: string
  data: LogsResponse | null
  error: string | null
}

/** Browse one uploaded file's lines, a page at a time, with filters. */
function LogsPage({ fileId }: { fileId: string }) {
  const upload = uploadFromHistory(fileId)
  const search = useSearch()
  const params = readParams(search)
  const { page, pageSize, filters } = params
  const [result, setResult] = useState<Result | null>(null)
  const [attempt, setAttempt] = useState(0)
  const toolbarRef = useRef<HTMLDivElement>(null)

  const key = `${search}#${attempt}`

  useEffect(() => {
    const controller = new AbortController()
    const current = readParams(search)
    getLogs(toLogsQuery(fileId, current), controller.signal)
      .then((data) => {
        const lastPage = Math.max(1, Math.ceil(data.total / current.pageSize))
        // A page past the end (old link, fewer matches): go to the last page instead.
        if (data.items.length === 0 && current.page > lastPage) updateParams({ page: lastPage })
        else setResult({ key, data, error: null })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        const message = error instanceof Error ? error.message : 'Could not load lines.'
        setResult((previous) => ({ key, data: previous?.data ?? null, error: message }))
      })
    return () => controller.abort()
  }, [fileId, search, key])

  const loading = result?.key !== key
  // Keep showing the last good page while the next one loads.
  const shown = result?.data ?? null
  const error = loading ? null : (result?.error ?? null)

  const pageCount = shown ? Math.max(1, Math.ceil(shown.total / pageSize)) : 1

  const changeFilters = useCallback((next: Filters) => updateParams({ filters: next, page: 1 }), [])

  function changePage(next: number, scroll = false) {
    updateParams({ page: next })
    if (scroll) toolbarRef.current?.scrollIntoView({ block: 'start' })
  }

  function changePageSize(nextSize: number) {
    // Keep the first visible line on screen.
    const firstLine = (page - 1) * pageSize
    updateParams({ page: Math.floor(firstLine / nextSize) + 1, pageSize: nextSize })
  }

  const number = (n: number) => n.toLocaleString()

  return (
    <>
      <p className="back">
        <a
          href="/"
          onClick={(event) => {
            event.preventDefault()
            navigate('/')
          }}
        >
          ← Upload another file
        </a>
      </p>

      <h1>{upload ? upload.filename : 'Logs'}</h1>

      {upload ? (
        <dl className="summary" aria-label="Upload summary">
          <div>
            <dt>Lines</dt>
            <dd>{number(upload.lines_total)}</dd>
          </div>
          <div>
            <dt>Parsed</dt>
            <dd>{number(upload.lines_parsed)}</dd>
          </div>
          <div>
            <dt>Not parsed</dt>
            <dd>{number(upload.lines_unparsed)}</dd>
          </div>
        </dl>
      ) : (
        <p className="lead">
          File <code>{fileId}</code>
        </p>
      )}

      <FilterBar filters={filters} onChange={changeFilters} />

      {error && (
        <div className="alert alert-box" role="alert">
          <span>{error}</span>
          <button type="button" onClick={() => setAttempt((n) => n + 1)}>
            Try again
          </button>
        </div>
      )}

      {!shown && !error && <div className="placeholder">Loading lines…</div>}

      {shown && (
        <>
          <div ref={toolbarRef} className="toolbar">
            <label className="page-size">
              Rows per page
              <select value={pageSize} onChange={(event) => changePageSize(Number(event.target.value))}>
                {PAGE_SIZES.map((size) => (
                  <option key={size} value={size}>
                    {size}
                  </option>
                ))}
              </select>
            </label>
            <Pagination page={Math.min(page, pageCount)} pageCount={pageCount} onChange={changePage} />
          </div>

          <div className={`table-wrap${loading ? ' table-loading' : ''}`} aria-busy={loading}>
            <LogTable items={shown.items} />
          </div>

          {shown.items.length > 0 && (
            <div className="toolbar toolbar-bottom">
              <Pagination
                page={Math.min(page, pageCount)}
                pageCount={pageCount}
                onChange={(next) => changePage(next, true)}
              />
            </div>
          )}
        </>
      )}
    </>
  )
}

export default LogsPage
