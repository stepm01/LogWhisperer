import { useEffect, useRef, useState } from 'react'
import { getLogs, type LogsResponse, type UploadResponse } from '../api'
import LogTable from '../components/LogTable'
import Pagination from '../components/Pagination'
import { navigate, replaceSearch, useSearch } from '../router'

const PAGE_SIZES = [50, 100, 200]
const DEFAULT_PAGE_SIZE = 50

/** Reads the upload result the upload page passed along, if this visit came from there. */
function uploadFromHistory(fileId: string): UploadResponse | null {
  const state: unknown = window.history.state
  if (state && typeof state === 'object' && 'upload' in state) {
    const upload = state.upload as UploadResponse
    if (upload.file_id === fileId) return upload
  }
  return null
}

/** Reads `page` and `size` from the query string, falling back to defaults. */
function readParams(search: string) {
  const params = new URLSearchParams(search)
  const page = Number(params.get('page'))
  const size = Number(params.get('size'))
  return {
    page: Number.isInteger(page) && page >= 1 ? page : 1,
    pageSize: PAGE_SIZES.includes(size) ? size : DEFAULT_PAGE_SIZE,
  }
}

function writeParams(page: number, pageSize: number) {
  const params = new URLSearchParams()
  if (page !== 1) params.set('page', String(page))
  if (pageSize !== DEFAULT_PAGE_SIZE) params.set('size', String(pageSize))
  replaceSearch(params)
}

/** The latest finished request. `data` stays the last good page even if a later request failed. */
interface Result {
  key: string
  data: LogsResponse | null
  error: string | null
}

/** Browse one uploaded file's lines, a page at a time. */
function LogsPage({ fileId }: { fileId: string }) {
  const upload = uploadFromHistory(fileId)
  const { page, pageSize } = readParams(useSearch())
  const [result, setResult] = useState<Result | null>(null)
  const [attempt, setAttempt] = useState(0)
  const toolbarRef = useRef<HTMLDivElement>(null)

  const key = `${page}:${pageSize}:${attempt}`

  useEffect(() => {
    const controller = new AbortController()
    getLogs({ file_id: fileId, page, page_size: pageSize }, controller.signal)
      .then((data) => {
        const lastPage = Math.max(1, Math.ceil(data.total / pageSize))
        // A page past the end (old link, smaller file): go to the last page instead.
        if (data.items.length === 0 && page > lastPage) writeParams(lastPage, pageSize)
        else setResult({ key, data, error: null })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        const message = error instanceof Error ? error.message : 'Could not load lines.'
        setResult((previous) => ({ key, data: previous?.data ?? null, error: message }))
      })
    return () => controller.abort()
  }, [fileId, page, pageSize, key])

  const loading = result?.key !== key
  // Keep showing the last good page while the next one loads.
  const shown = result?.data ?? null
  const error = loading ? null : (result?.error ?? null)

  const pageCount = shown ? Math.max(1, Math.ceil(shown.total / pageSize)) : 1

  function changePage(next: number, scroll = false) {
    writeParams(next, pageSize)
    if (scroll) toolbarRef.current?.scrollIntoView({ block: 'start' })
  }

  function changePageSize(nextSize: number) {
    // Keep the first visible line on screen.
    const firstLine = (page - 1) * pageSize
    writeParams(Math.floor(firstLine / nextSize) + 1, nextSize)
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

          <div
            className={`table-wrap${loading ? ' table-loading' : ''}`}
            aria-busy={loading}
          >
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
