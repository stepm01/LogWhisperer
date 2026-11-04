import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchFlaggedBlocks } from '../anomalies'
import { getLogs, type AnomalyBlock, type LogsResponse, type UploadResponse } from '../api'
import AnomalyPanel from '../components/AnomalyPanel'
import FilterBar from '../components/FilterBar'
import LogTable from '../components/LogTable'
import Pagination from '../components/Pagination'
import {
  hasFilters,
  NO_FILTERS,
  PAGE_SIZES,
  readParams,
  toLogsQuery,
  toSearchParams,
  type Filters,
  type LogParams,
} from '../logParams'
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

interface ResultCountProps {
  total: number
  page: number
  pageSize: number
  filtered: boolean
}

/** "Showing 51–100 of 1,234 matching lines", using `total` from the API. */
function ResultCount({ total, page, pageSize, filtered }: ResultCountProps) {
  const noun = `${filtered ? 'matching ' : ''}${total === 1 ? 'line' : 'lines'}`
  if (total === 0) return <>0 {noun}</>
  const first = (page - 1) * pageSize + 1
  const last = Math.min(page * pageSize, total)
  return (
    <>
      Showing {first.toLocaleString()}–{last.toLocaleString()} of <strong>{total.toLocaleString()}</strong> {noun}
    </>
  )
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
  const { page, pageSize, filters, block } = params
  const [result, setResult] = useState<Result | null>(null)
  const [flagged, setFlagged] = useState<Map<string, number> | undefined>(undefined)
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

  // Flagged blocks mark lines on every page; the panel reports any error itself.
  useEffect(() => {
    const controller = new AbortController()
    fetchFlaggedBlocks(fileId, controller.signal)
      .then(setFlagged)
      .catch(() => {})
    return () => controller.abort()
  }, [fileId])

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

  /** Shows the block's first line: filters off, so line numbers map straight to pages. */
  function selectBlock(chosen: AnomalyBlock) {
    updateParams({
      filters: NO_FILTERS,
      page: Math.max(1, Math.ceil(chosen.first_line / pageSize)),
      block: chosen.block_id,
    })
  }

  function changePageSize(nextSize: number) {
    // Keep the first visible line on screen.
    const firstLine = (page - 1) * pageSize
    updateParams({ page: Math.floor(firstLine / nextSize) + 1, pageSize: nextSize })
  }

  const number = (n: number) => n.toLocaleString()
  const filtered = hasFilters(filters)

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

      <AnomalyPanel
        fileId={fileId}
        selectedBlock={block}
        onSelect={selectBlock}
        onClearSelection={() => updateParams({ block: null })}
      />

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
            <p className="count" aria-live="polite">
              <ResultCount
                total={shown.total}
                page={Math.min(page, pageCount)}
                pageSize={pageSize}
                filtered={filtered}
              />
            </p>
            {shown.total > 0 && (
              <div className="toolbar-controls">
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
            )}
          </div>

          {shown.total > 0 ? (
            <div className={`table-wrap${loading ? ' table-loading' : ''}`} aria-busy={loading}>
              <LogTable items={shown.items} flagged={flagged} selectedBlock={block} />
            </div>
          ) : (
            <div className={`empty${loading ? ' table-loading' : ''}`} aria-busy={loading}>
              {filtered ? (
                <>
                  <p className="empty-title">No lines match these filters.</p>
                  <p>Try other words, more levels, or a wider time range.</p>
                  <button type="button" onClick={() => changeFilters(NO_FILTERS)}>
                    Clear filters
                  </button>
                </>
              ) : (
                <>
                  <p className="empty-title">No lines found for this file.</p>
                  <p>It may have been empty, or the link may be out of date.</p>
                  <button type="button" onClick={() => navigate('/')}>
                    Upload a file
                  </button>
                </>
              )}
            </div>
          )}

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
